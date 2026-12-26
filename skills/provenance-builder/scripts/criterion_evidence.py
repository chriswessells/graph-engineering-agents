"""Independent capture, registration, and lookup of criterion evidence."""

import re
from collections.abc import Callable, Iterable
from pathlib import Path

from named_evidence import (
    DIGEST,
    _artifact_digest,
    _canonical,
    _identity,
    _publish_bytes,
    _read_state_bytes,
    _sha,
    parse_evidence_json,
    resolve_staged_report,
    wave_implementation_paths,
    wave_test_paths,
)
from criterion_requirements import observation_overlap, requirements_for_wave
from publication_evidence import read_publication_observation
from run_context import RunContext, StateError, read_markdown_fields

ATTEMPT_FILE = re.compile(r"([1-9][0-9]*)\.json")


def _selected_item(
    context: RunContext, dag: dict, wave: int, criterion: str, item: str,
) -> dict:
    requirements = requirements_for_wave(context, dag, wave)
    selected = requirements.get(criterion, {}).get(item)
    if selected is None:
        raise StateError(f"Criterion {criterion} item {item} is not declared for wave-{wave}")
    return selected


def _item_dir(context: RunContext, wave: int, criterion: str, item: str) -> Path:
    spec_id, ac_id = criterion.split("/")
    return context.wave_file(wave, "evidence") / "criteria" / spec_id / ac_id / item


def _attempt_path(root: Path, attempt: int) -> Path:
    return root / "registrations" / f"{attempt}.json"


def _latest_attempt(context: RunContext, root: Path) -> int:
    directory = context.check_state_path(root / "registrations", directory=True)
    if not directory.exists():
        return 0
    latest = 0
    for entry in directory.iterdir():
        if match := ATTEMPT_FILE.fullmatch(entry.name):
            context.check_state_path(entry)
            if not entry.is_file():
                raise StateError(f"Item registration is not a regular file: {entry}")
            try:
                latest = max(latest, int(match[1]))
            except ValueError as error:
                raise StateError(f"Invalid item registration attempt: {entry}") from error
    return latest


def _require_digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not DIGEST.fullmatch(value):
        raise StateError(f"Invalid {label}, expected a 64-character SHA-256 digest")
    return value


def _item_identity(
    context: RunContext, digest: str, wave: int, criterion: str, item: str,
    requirement: dict, attempt: int, role: str | None,
) -> dict:
    if type(attempt) is not int or attempt < 1:
        raise StateError("Item evidence requires a positive attempt")
    observation = requirement["type"] == "observation"
    if observation and role not in ("pe", "arch"):
        raise StateError("Observation evidence requires the review role pe or arch")
    if not observation and role is not None:
        raise StateError("Test evidence does not accept a review role")
    identity = {
        **_identity(context, digest, wave),
        "criterion_id": criterion,
        "item_id": item,
        "evidence_type": requirement["type"],
        "artifact_path": requirement["path"],
        "attempt": attempt,
    }
    if observation:
        identity["review_role"] = role
    return identity


def _current_files(
    context: RunContext, dag: dict, digest: str, wave: int, requirement: dict,
    *, base_paths: Iterable[str] | None = None,
) -> tuple[dict[str, str], list[str]]:
    path = requirement["path"]
    paths = {path}
    gaps = []
    if requirement["type"] == "test":
        deliverables, implementations, gaps = wave_implementation_paths(context, dag, digest, wave)
        paths.update(deliverables | implementations)
    else:
        if base_paths is None:
            deliverables, implementations, _ = wave_implementation_paths(context, dag, digest, wave)
            base_paths = deliverables | implementations | set(wave_test_paths(context, digest, wave))
        if overlap := observation_overlap(context, path, base_paths):
            gaps.append(f"observation {path} also serves as base wave evidence at {overlap}; use separate files")

    files = {}
    for relative in sorted(paths):
        try:
            files[relative] = _artifact_digest(context, relative)
        except (StateError, OSError) as error:
            gaps.append(f"invalid evidence artifact {relative}: {error}")
    return files, gaps


def _check_current(
    context: RunContext, dag: dict, digest: str, wave: int, requirement: dict,
    saved: dict[str, str], *, base_paths: Iterable[str] | None = None,
) -> None:
    live, gaps = _current_files(context, dag, digest, wave, requirement, base_paths=base_paths)
    for path in sorted(saved.keys() | live.keys()):
        if saved.get(path) == live.get(path):
            continue
        if path not in saved:
            reason = "added"
        elif path not in live:
            reason = "removed or unavailable"
        else:
            reason = "content changed"
        gaps.append(f"stale evidence artifact {path} ({reason})")
    if gaps:
        raise StateError("; ".join(gaps))


def _snapshot_files(
    context: RunContext, root: Path, snapshot: str, identity: dict,
) -> dict[str, str]:
    _require_digest(snapshot, "snapshot ID")
    path = root / "snapshots" / f"{snapshot}.json"
    raw = _read_state_bytes(context, path)
    if _sha(raw) != snapshot:
        raise StateError(f"Item snapshot failed its content digest: {path}")
    manifest = parse_evidence_json(raw, str(path))
    files = manifest.get("files")
    header = {key: value for key, value in manifest.items() if key != "files"}
    if _canonical(header) != _canonical({"version": 1, **identity}) or not isinstance(files, dict):
        raise StateError(f"Item snapshot identity does not match the report: {path}")
    for value in files.values():
        _require_digest(value, "captured file digest")
    return files


def _report_fields(raw: bytes, label: str, requirement: dict) -> tuple[dict, str]:
    if requirement["type"] == "test":
        return parse_evidence_json(raw, label), ""
    try:
        text = raw.decode("utf-8")
    except UnicodeError as error:
        raise StateError(f"Invalid text in {label}: {error}") from error
    return read_markdown_fields(text, label), text


def _check_report_identity(fields: dict, identity: dict, snapshot: str, label: str) -> None:
    markdown = identity["evidence_type"] == "observation"
    for key, expected in {**identity, "snapshot_id": snapshot}.items():
        value = fields.get(key)
        if markdown:
            matches = value == str(expected)
        else:
            matches = type(value) is type(expected) and value == expected
        if not matches:
            raise StateError(f"Item report field {key!r} does not match the capture: {label}")
    if not markdown:
        if "review_role" in fields:
            raise StateError(f"Test report must omit review_role: {label}")
        if fields.get("result") not in ("pass", "fail"):
            raise StateError(f"Item test report must record a pass or fail: {label}")


def _report_path(root: Path, report_digest: str, requirement: dict) -> Path:
    _require_digest(report_digest, "report digest")
    suffix = "json" if requirement["type"] == "test" else "md"
    return root / "reports" / f"{report_digest}.{suffix}"


def capture_item(
    context: RunContext, dag: dict, digest: str, wave: int, criterion: str, item: str,
    attempt: int, *, role: str | None = None,
) -> dict:
    requirement = _selected_item(context, dag, wave, criterion, item)
    identity = _item_identity(context, digest, wave, criterion, item, requirement, attempt, role)
    root = _item_dir(context, wave, criterion, item)
    if _latest_attempt(context, root) >= attempt:
        raise StateError(f"Criterion {criterion} item {item} needs a new attempt")
    files, gaps = _current_files(context, dag, digest, wave, requirement)
    if gaps:
        raise StateError(f"Criterion {criterion} item {item}: " + "; ".join(gaps))
    raw = _canonical({"version": 1, **identity, "files": files})
    snapshot = _sha(raw)
    _publish_bytes(context, root / "snapshots" / f"{snapshot}.json", raw, immutable=True)
    return {**identity, "snapshot_id": snapshot}


def register_item(
    context: RunContext, dag: dict, digest: str, wave: int, criterion: str, item: str,
    attempt: int, snapshot: str, report_path: str,
) -> dict:
    requirement = _selected_item(context, dag, wave, criterion, item)
    root = _item_dir(context, wave, criterion, item)
    report = resolve_staged_report(context, report_path)
    raw = report.read_bytes()
    fields, _ = _report_fields(raw, report_path, requirement)
    identity = _item_identity(
        context, digest, wave, criterion, item, requirement, attempt, fields.get("review_role"),
    )
    _check_report_identity(fields, identity, snapshot, report_path)
    saved = _snapshot_files(context, root, snapshot, identity)
    _check_current(context, dag, digest, wave, requirement, saved)
    if "publication" in requirement:
        read_publication_observation(context, requirement, saved)

    report_digest = _sha(raw)
    binding = {"version": 1, **identity, "snapshot_id": snapshot, "report_digest": report_digest}
    published = _canonical(binding)
    latest = _latest_attempt(context, root)
    target = _attempt_path(root, attempt)
    if attempt < latest or (attempt == latest and _read_state_bytes(context, target) != published):
        raise StateError(f"Criterion {criterion} item {item} cannot publish attempt {attempt}; latest is {latest}")

    current = context.check_state_path(root / "binding.json")
    if current.exists() and not current.is_file():
        raise StateError(f"Current item binding is not a regular file: {current}")
    _publish_bytes(context, _report_path(root, report_digest, requirement), raw, immutable=True)
    _publish_bytes(context, target, published, immutable=True)
    _publish_bytes(context, current, published)
    return {**identity, "snapshot_id": snapshot, "report_digest": report_digest, "output": str(current)}


def read_item(
    context: RunContext, dag: dict, digest: str, wave_number: int, criterion_id: str,
    item_id: str, requirement: dict, *, base_paths: Iterable[str],
    review_approved: Callable[[str], bool],
) -> tuple[dict, list[str]]:
    result = {"id": item_id, **requirement, "status": "incomplete"}
    root = _item_dir(context, wave_number, criterion_id, item_id)
    try:
        path = root / "binding.json"
        raw = _read_state_bytes(context, path, optional=True)
        if raw is None:
            raise StateError(f"current evidence binding is missing: {path}")
        latest = _latest_attempt(context, root)
        if not latest or raw != _read_state_bytes(context, _attempt_path(root, latest)):
            raise StateError(f"current evidence binding does not match the latest registered attempt: {path}")
        binding = parse_evidence_json(raw, str(path))
        identity = _item_identity(
            context, digest, wave_number, criterion_id, item_id, requirement, latest, binding.get("review_role"),
        )
        snapshot = _require_digest(binding.get("snapshot_id"), "snapshot ID")
        report_digest = _require_digest(binding.get("report_digest"), "report digest")
        if raw != _canonical({
            "version": 1, **identity, "snapshot_id": snapshot, "report_digest": report_digest,
        }):
            raise StateError(f"current evidence binding has a run, criterion, item, or plan mismatch: {path}")

        recorded_path = _report_path(root, report_digest, requirement)
        report = _read_state_bytes(context, recorded_path)
        if _sha(report) != report_digest:
            raise StateError(f"registered item report has changed: {recorded_path}")
        fields, text = _report_fields(report, str(recorded_path), requirement)
        _check_report_identity(fields, identity, snapshot, str(recorded_path))
        saved = _snapshot_files(context, root, snapshot, identity)
        _check_current(context, dag, digest, wave_number, requirement, saved, base_paths=base_paths)
        result.update(snapshot_id=snapshot, report_digest=report_digest)
        if requirement["type"] == "test" and fields["result"] != "pass":
            raise StateError("latest registered required test did not pass")
        if requirement["type"] == "observation" and not review_approved(text):
            raise StateError("latest registered observation review is not approved")
        if "publication" in requirement:
            result["historical_publication"] = read_publication_observation(context, requirement, saved)
    except (StateError, OSError, RuntimeError, ValueError) as error:
        return result, [
            f"criterion {criterion_id} item {item_id} ({requirement['type']} {requirement['path']}): {error}"
        ]
    result["status"] = "satisfied"
    return result, []
