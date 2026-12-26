"""Resolve typed criterion evidence from a named run's approved spec files."""

import json
import re
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Iterable
from urllib.parse import urlsplit

from dag_state import StateError, _reject_nonfinite, _unique_object

if TYPE_CHECKING:
    from run_context import RunContext

ITEM_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")


def parse_criterion_requirements(fields: dict, ac_ids: list[str], label: str) -> dict:
    """Validate the optional single-line JSON field against canonical spec criteria."""
    if "evidence_requirements" not in fields:
        return {}
    try:
        requirements = json.loads(
            fields["evidence_requirements"],
            object_pairs_hook=_unique_object,
            parse_constant=_reject_nonfinite,
        )
    except (TypeError, ValueError, RecursionError) as error:
        raise StateError(f"{label} has invalid evidence_requirements JSON: {error}") from error
    if not isinstance(requirements, dict):
        raise StateError(f"{label} evidence_requirements must be a JSON object")

    known_criteria = set(ac_ids)
    for criterion, items in requirements.items():
        if criterion not in known_criteria:
            raise StateError(f"{label} evidence_requirements names unknown criterion {criterion!r}")
        if not isinstance(items, dict) or not items:
            raise StateError(f"{label} {criterion} evidence items must be a nonempty object")
        for item, requirement in items.items():
            item_label = f"{label} {criterion} evidence item {item!r}"
            if not ITEM_ID.fullmatch(item):
                raise StateError(f"{item_label} has an invalid item ID")
            if not isinstance(requirement, dict) or set(requirement) not in (
                {"type", "path"}, {"type", "path", "publication"},
            ):
                raise StateError(f"{item_label} must declare type and path, plus publication only for observations")
            if requirement["type"] not in ("test", "observation"):
                raise StateError(f"{item_label} has unsupported evidence type {requirement['type']!r}")
            _validate_path(requirement["path"], item_label)
            if "publication" in requirement:
                publication = requirement["publication"]
                if (
                    requirement["type"] != "observation"
                    or not isinstance(publication, dict)
                    or set(publication) != {"remote", "url"}
                ):
                    raise StateError(f"{item_label} publication requires an observation with remote and url")
                validate_publication_url(publication["remote"], f"{item_label} publication remote")
                validate_publication_url(publication["url"], f"{item_label} publication url", https_only=True)
    return requirements


def validate_publication_url(value: object, label: str, *, https_only: bool = False) -> None:
    """Validate absolute publication URLs as data without resolving them."""
    schemes = ("https",) if https_only else ("http", "https")
    if isinstance(value, str) and not any(
        char.isspace() or char == "\\" or ord(char) < 32 or 127 <= ord(char) <= 159
        for char in value
    ):
        try:
            parts = urlsplit(value)
            port = parts.port
            if (
                parts.scheme in schemes and parts.hostname and parts.username is None
                and (port is None or port > 0)
            ):
                return
        except ValueError as error:
            raise StateError(f"{label} is not a valid publication URL: {error}") from error
    raise StateError(f"{label} requires an absolute {'HTTPS' if https_only else 'HTTP(S)'} URL without credentials")


def _validate_path(value: object, label: str) -> None:
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        raise StateError(f"{label} has an invalid checkout-relative path: {value!r}")
    path = PurePosixPath(value)
    if (
        path.is_absolute() or not path.parts or path.as_posix() != value or "\\" in value
        or re.match(r"^[A-Za-z]:", value)
        or any(part.casefold() in {"..", ".state", ".git"} for part in path.parts)
    ):
        raise StateError(f"{label} has an invalid checkout-relative path: {value!r}")


def requirements_for_wave(context: "RunContext", dag: dict, wave_number: int) -> dict:
    """Read the selected wave's declarations from the still-matching sealed specs."""
    from run_context import extract_ac_ids

    wave = context.wave(dag, wave_number)
    scope = dag["scope"]
    result = {}
    for design_id in wave["designs"]:
        spec_id = scope["designs"][design_id]["spec"]
        current, fields, content = context.artifact_record("spec", spec_id)
        if current != scope["specs"][spec_id]:
            raise StateError(f"Spec {spec_id!r} no longer matches the reviewed scope")
        requirements = parse_criterion_requirements(fields, extract_ac_ids(content), current["path"])
        result.update({f"{spec_id}/{key}": items for key, items in requirements.items()})
    return result


def observation_overlap(
    context: "RunContext", observation_path: str, base_paths: Iterable[str]
) -> str | None:
    """Find a shared base path referring to the same observation checkout artifact."""
    candidates = sorted(set(base_paths))
    if observation_path in candidates:
        return observation_path
    observation = _target(context, observation_path)
    if observation is None:
        return None
    for relative in candidates:
        base = _target(context, relative)
        if base is None:
            continue
        if base == observation:
            return relative
        try:
            if base.samefile(observation):
                return relative
        except OSError:
            continue
    return None


def _target(context: "RunContext", relative: str) -> Path | None:
    try:
        return context.confined_artifact(relative, must_exist=False)
    except (StateError, OSError):
        return None


def check_declared_observations(context: "RunContext", dag: dict, by_spec: dict) -> None:
    """Reject observations declared as part of the same wave's base deliverables."""
    scope = dag["scope"]
    for wave_number, wave in enumerate(dag["waves"], start=1):
        base_paths = {
            path
            for design in wave["designs"]
            for path in scope["deliverables"].get(design, [])
        }
        for design in wave["designs"]:
            spec_id = scope["designs"][design]["spec"]
            for criterion, items in by_spec.get(spec_id, {}).items():
                for item, requirement in items.items():
                    if requirement["type"] != "observation":
                        continue
                    path = requirement["path"]
                    # Live evidence handles aliases introduced after the plan was approved.
                    conflict = path if path in base_paths else None
                    if conflict is None and dag.get("status") in ("draft", "in-review"):
                        conflict = observation_overlap(context, path, base_paths)
                    if conflict is not None:
                        raise StateError(
                            f"wave-{wave_number} {spec_id}/{criterion} item {item!r} observation "
                            f"{path!r} overlaps base deliverable {conflict!r}"
                        )
