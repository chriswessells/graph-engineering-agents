"""Capture, register, and read content-bound reports for named waves."""

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from dag_state import _reject_nonfinite, _unique_object
from criterion_requirements import observation_overlap, requirements_for_wave
from review_verdict import read_review_verdict
from run_context import RunContext, StateError, read_markdown_fields

DIGEST = re.compile(r"[0-9a-f]{64}")
FILE_CATEGORIES = ("deliverables", "implementation", "tests")
WAVE_REVIEW_ROLES = ("pe", "arch", "prose")


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def parse_evidence_json(report_bytes: bytes, label: str) -> dict:
    """Read the exact UTF-8 JSON bytes used to bind a report."""
    try:
        data = json.loads(
            report_bytes.decode("utf-8"), object_pairs_hook=_unique_object,
            parse_constant=_reject_nonfinite,
        )
    except (ValueError, RecursionError) as error:
        raise StateError(f"Invalid JSON in {label}: {error}") from error
    if not isinstance(data, dict):
        raise StateError(f"{label} must contain a JSON object")
    return data


def _read_state_bytes(context: RunContext, path: Path, *, optional: bool = False) -> bytes | None:
    context.check_state_path(path)
    if not path.exists() and optional:
        return None
    if not path.is_file():
        raise StateError(f"Named evidence is missing or not a regular file: {path}")
    return path.read_bytes()


def _publish_bytes(context: RunContext, path: Path, data: bytes, *, immutable: bool = False) -> None:
    context.check_state_path(path)
    if immutable:
        existing = _read_state_bytes(context, path, optional=True)
        if existing is not None:
            if existing != data:
                raise StateError(f"Immutable evidence already has different bytes: {path}")
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(data)
        if immutable:
            try:
                os.link(temporary_path, path)
            except FileExistsError:
                if _read_state_bytes(context, path) != data:
                    raise StateError(f"Immutable evidence already has different bytes: {path}")
        else:
            temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _archive_and_publish(context: RunContext, path: Path, archive: Path, data: bytes) -> None:
    previous = _read_state_bytes(context, path, optional=True)
    if previous == data:
        return
    if previous is not None:
        _publish_bytes(context, archive / f"{_sha(previous)}.json", previous, immutable=True)
    _publish_bytes(context, path, data)


def archive_and_publish_provenance(context: RunContext, document: str) -> None:
    """Archive the previous canonical provenance before replacing it, under the caller's lock."""
    archive = context.state_dir / "evidence" / "archive" / "provenance"
    _archive_and_publish(context, context.provenance_file, archive, document.encode("utf-8"))


def read_wave_changelist(
    context: RunContext, dag: dict, digest: str, wave_number: int,
) -> tuple[set[str], set[str]]:
    """Return paths listed in the bound changelist and its recognized source paths."""
    context.wave(dag, wave_number)
    path = context.wave_file(wave_number, "changelist.md")
    content = _read_state_bytes(context, path, optional=True)
    if content is None:
        return set(), set()
    try:
        text = content.decode("utf-8")
    except UnicodeError as error:
        raise StateError(f"Invalid text in {path}: {error}") from error
    fields = read_markdown_fields(text, str(path))
    context.require_binding(fields, wave_number, digest, str(path), markdown=True)
    changed = set(re.findall(r"\x60([^\x60\r\n]+)\x60", text))
    source = {relative for relative in changed if relative.startswith(("src/", "infra/"))}
    return changed, source


def _checked_test_paths(paths: list[str]) -> list[str]:
    if not isinstance(paths, list) or not paths or not all(isinstance(path, str) for path in paths):
        raise StateError("Evidence requires a nonempty list of applicable test files")
    if len(set(paths)) != len(paths):
        raise StateError("Evidence test paths must be unique")
    return sorted(paths)


def _artifact_digest(context: RunContext, relative: str) -> str:
    path = context.confined_artifact(relative)
    with path.open("rb") as source:
        first = os.fstat(source.fileno())
        digest = hashlib.file_digest(source, "sha256").hexdigest()
        last = os.fstat(source.fileno())
    current = context.confined_artifact(relative).stat()

    def identity(attributes: os.stat_result) -> tuple:
        return (
            attributes.st_dev, attributes.st_ino, attributes.st_size,
            attributes.st_mtime_ns, attributes.st_ctime_ns,
        )

    if identity(first) != identity(last) or identity(last) != identity(current):
        raise StateError(f"Artifact changed while it was being read: {relative}")
    return digest


def wave_implementation_paths(
    context: RunContext, dag: dict, digest: str, wave_number: int,
) -> tuple[set[str], set[str], list[str]]:
    changed, source = read_wave_changelist(context, dag, digest, wave_number)
    wave = context.wave(dag, wave_number)
    deliverables = {
        path
        for design_id in wave["designs"]
        for path in dag["scope"]["deliverables"].get(design_id, [])
    }
    implementations = source | (deliverables & changed)
    gaps = [
        f"declared deliverable missing from wave changelist: {path}"
        for path in sorted(deliverables - changed)
    ]
    if not implementations:
        gaps.append("no implementation files listed in the wave changelist")
    return deliverables, implementations, gaps


def wave_test_paths(context: RunContext, digest: str, wave_number: int) -> list[str]:
    path = context.wave_file(wave_number, "test-results.json")
    record = context.read_state(path, "test results", allow_missing=True)
    if record is None:
        return []
    context.require_binding(record, wave_number, digest, str(path))
    paths = record.get("test_files", [])
    return _checked_test_paths(paths) if paths else []


def _shared_observation_gaps(
    context: RunContext, dag: dict, wave_number: int, base_paths: set[str],
) -> list[str]:
    requirements = requirements_for_wave(context, dag, wave_number)
    gaps = []
    for criterion, items in requirements.items():
        for item, requirement in items.items():
            if requirement["type"] != "observation":
                continue
            path = requirement["path"]
            if overlap := observation_overlap(context, path, base_paths):
                gaps.append(
                    f"criterion {criterion} item {item}: observation {path} also serves as "
                    f"base wave evidence at {overlap}; use separate files"
                )
    return gaps


def _live_files(
    context: RunContext, dag: dict, digest: str, wave_number: int, test_paths: list[str],
) -> tuple[dict[str, dict[str, str]], list[str]]:
    deliverables, implementation, gaps = wave_implementation_paths(context, dag, digest, wave_number)
    tests = set(_checked_test_paths(test_paths))
    paths = {"deliverables": deliverables, "implementation": implementation, "tests": tests}
    gaps.extend(_shared_observation_gaps(context, dag, wave_number, deliverables | implementation | tests))
    hashes = {}
    for relative in sorted(set().union(*paths.values())):
        try:
            hashes[relative] = _artifact_digest(context, relative)
        except (StateError, OSError) as error:
            gaps.append(f"invalid evidence artifact {relative}: {error}")
    files = {
        category: {path: hashes[path] for path in sorted(relative_paths) if path in hashes}
        for category, relative_paths in paths.items()
    }
    return files, gaps


def _identity(context: RunContext, digest: str, wave_number: int) -> dict:
    return {"run_id": context.run_id, "wave": wave_number, "dag_digest": digest}


def _purpose(role: str | None = None, iteration: int | None = None) -> dict:
    if role is None and iteration is None:
        return {"purpose": "tests"}
    if role not in WAVE_REVIEW_ROLES or type(iteration) is not int or iteration < 1:
        raise StateError("Review capture requires a role (pe, arch, or prose) and a positive iteration")
    return {"purpose": "review", "review_role": role, "review_iteration": iteration}


def _snapshot_path(context: RunContext, wave: int, snapshot: str) -> Path:
    if not isinstance(snapshot, str) or not DIGEST.fullmatch(snapshot):
        raise StateError("Invalid snapshot ID, expected a 64-character SHA-256 digest")
    return context.wave_file(wave, "evidence") / "snapshots" / f"{snapshot}.json"


def _latest_iteration(context: RunContext, wave: int, role: str) -> int:
    directory = context.check_state_path(context.reviews_dir, directory=True)
    pattern = re.compile(rf"wave-{wave}-{role}-([1-9][0-9]*)\.md")
    iterations = []
    for path in directory.glob(f"wave-{wave}-{role}-*.md"):
        if match := pattern.fullmatch(path.name):
            context.check_state_path(path)
            if not path.is_file():
                raise StateError(f"Review is not a regular file: {path}")
            iterations.append(int(match[1]))
    return max(iterations, default=0)


def capture_snapshot(
    context: RunContext, dag: dict, digest: str, wave: int, test_paths: list[str],
    *, role: str | None = None, iteration: int | None = None,
) -> dict:
    purpose = _purpose(role, iteration)
    if role is not None and iteration <= _latest_iteration(context, wave, role):
        raise StateError(f"Review capture needs a new {role} iteration for wave-{wave}")
    files, gaps = _live_files(context, dag, digest, wave, test_paths)
    if gaps:
        raise StateError("; ".join(gaps))
    identity = _identity(context, digest, wave)
    manifest = {"version": 1, **identity, **purpose, "files": files}
    raw = _canonical(manifest)
    snapshot = _sha(raw)
    _publish_bytes(context, _snapshot_path(context, wave, snapshot), raw, immutable=True)
    return {**identity, **purpose, "snapshot_id": snapshot}


def _load_snapshot(
    context: RunContext, digest: str, wave: int, snapshot: str, purpose: dict,
) -> dict:
    path = _snapshot_path(context, wave, snapshot)
    raw = _read_state_bytes(context, path)
    if _sha(raw) != snapshot:
        raise StateError(f"Captured snapshot failed its content check: {path}")
    manifest = parse_evidence_json(raw, str(path))
    context.require_binding(manifest, wave, digest, str(path))
    expected = {"version": 1, **_identity(context, digest, wave), **purpose}
    files = manifest.get("files")
    if (
        {key: value for key, value in manifest.items() if key != "files"} != expected
        or not isinstance(files, dict) or set(files) != set(FILE_CATEGORIES)
        or not all(
            isinstance(paths, dict) and all(
                isinstance(value, str) and DIGEST.fullmatch(value) for value in paths.values()
            )
            for paths in files.values()
        )
    ):
        raise StateError(f"Invalid snapshot or review role/iteration mismatch: {path}")
    return files


def _differences(saved: dict, live: dict) -> list[str]:
    changes = []
    for category in FILE_CATEGORIES:
        before, after = saved[category], live[category]
        for path in sorted(before.keys() | after.keys()):
            if before.get(path) == after.get(path):
                continue
            if path not in before:
                reason = "added"
            elif path not in after:
                reason = "removed or unavailable"
            else:
                reason = "content changed"
            changes.append(f"{category} {path} ({reason})")
    return changes


def _report_fields(
    context: RunContext, digest: str, wave: int, raw: bytes, label: str,
    *, role: str | None, iteration: int | None,
) -> dict:
    if role is None:
        fields = parse_evidence_json(raw, label)
        context.require_binding(fields, wave, digest, label)
        _checked_test_paths(fields.get("test_files"))
        if fields.get("result") not in ("pass", "fail"):
            raise StateError(f"{label} must record a pass or fail result")
        return fields
    try:
        text = raw.decode("utf-8")
    except UnicodeError as error:
        raise StateError(f"Invalid text in {label}: {error}") from error
    fields = read_markdown_fields(text, label)
    context.require_binding(fields, wave, digest, label, markdown=True)
    if fields.get("review_role") != role or fields.get("review_iteration") != str(iteration):
        raise StateError(f"{label} has a review role or iteration mismatch")
    if role == "prose" and read_review_verdict(text, starts_body=True) not in {"APPROVED", "NEEDS_REVISION"}:
        raise StateError(
            f"{label} must begin its body with a structured prose verdict (APPROVED or NEEDS_REVISION)"
        )
    return fields


def _report_target(context: RunContext, wave: int, role: str | None, iteration: int | None) -> Path:
    if role is None:
        return context.wave_file(wave, "test-results.json")
    return context.reviews_dir / f"wave-{wave}-{role}-{iteration}.md"


def _receipt(
    context: RunContext, digest: str, wave: int, target: Path, snapshot: str,
    report_digest: str, purpose: dict,
) -> tuple[Path, bytes]:
    kind = purpose["purpose"]
    path = context.wave_file(wave, "evidence") / "registrations" / f"{kind}-{report_digest}.json"
    record = {
        "version": 1, **_identity(context, digest, wave), **purpose,
        "path": target.relative_to(context.state_dir).as_posix(),
        "snapshot_id": snapshot, "report_digest": report_digest,
    }
    return path, _canonical(record)


def resolve_staged_report(context: RunContext, report_path: str) -> Path:
    """Resolve an operator's staged input and explain the boundary on failure."""
    try:
        return context.confined_artifact(report_path)
    except StateError as error:
        raise StateError(
            f"{error}; stage the report at a checkout-relative path inside the checkout "
            "and outside .state/ and .git/"
        ) from error


def register_report(
    context: RunContext, dag: dict, digest: str, wave: int, snapshot: str, report_path: str,
    *, role: str | None = None, iteration: int | None = None,
) -> dict:
    purpose = _purpose(role, iteration)
    report = resolve_staged_report(context, report_path)
    raw = report.read_bytes()
    fields = _report_fields(context, digest, wave, raw, report_path, role=role, iteration=iteration)
    if fields.get("snapshot_id") != snapshot:
        raise StateError(f"Report snapshot ID does not match the requested capture: {report_path}")
    saved = _load_snapshot(context, digest, wave, snapshot, purpose)
    test_paths = fields["test_files"] if role is None else list(saved["tests"])
    live, gaps = _live_files(context, dag, digest, wave, test_paths)
    changes = _differences(saved, live)
    if changes or gaps:
        raise StateError(
            "Cannot register report for a stale snapshot: " + "; ".join(changes + gaps)
            + "; capture again before rerunning the checks or review"
        )

    report_digest = _sha(raw)
    target = _report_target(context, wave, role, iteration)
    receipt, receipt_bytes = _receipt(context, digest, wave, target, snapshot, report_digest, purpose)
    result = {**_identity(context, digest, wave), **purpose, "snapshot_id": snapshot,
              "report_digest": report_digest, "output": str(target)}
    if role is not None:
        latest = _latest_iteration(context, wave, role)
        if iteration <= latest:
            if (
                iteration == latest
                and _read_state_bytes(context, target, optional=True) == raw
                and _read_state_bytes(context, receipt, optional=True) == receipt_bytes
            ):
                return result
            raise StateError(f"Cannot publish {role} review iteration {iteration}; latest iteration is {latest}")

    context.check_state_path(target)
    _publish_bytes(context, receipt, receipt_bytes, immutable=True)
    if role is None:
        archive = context.wave_file(wave, "evidence") / "archive" / "test-results"
        _archive_and_publish(context, target, archive, raw)
    else:
        _publish_bytes(context, target, raw, immutable=True)
    return result


def read_registered_report(
    context: RunContext, dag: dict, digest: str, wave_number: int, path: Path, report_bytes: bytes,
    *, test_paths: list[str], role: str | None = None, iteration: int | None = None,
) -> tuple[dict | None, list[str]]:
    """Verify one current report and return its recorded content bindings, or diagnostic gaps."""
    purpose = _purpose(role, iteration)
    label = "test report" if role is None else f"{role} review iteration {iteration}"
    # Identify older named reports before asking for fields introduced with registration.
    try:
        if role is None:
            metadata = parse_evidence_json(report_bytes, str(path))
        else:
            metadata = read_markdown_fields(report_bytes.decode("utf-8"), str(path))
        snapshot = metadata.get("snapshot_id")
        if not snapshot:
            raise StateError("content snapshot is missing")

        fields = _report_fields(
            context, digest, wave_number, report_bytes, str(path), role=role, iteration=iteration,
        )
        if role is None and _checked_test_paths(fields["test_files"]) != _checked_test_paths(test_paths):
            raise StateError("applicable test paths do not match the quality report")
        if path != _report_target(context, wave_number, role, iteration):
            raise StateError(f"Report path does not match the canonical {label}: {path}")
        report_digest = _sha(report_bytes)
        receipt, expected = _receipt(context, digest, wave_number, path, snapshot, report_digest, purpose)
        if _read_state_bytes(context, receipt, optional=True) != expected:
            raise StateError("registration receipt for these exact report bytes is missing or invalid")

        saved = _load_snapshot(context, digest, wave_number, snapshot, purpose)
        live, gaps = _live_files(context, dag, digest, wave_number, test_paths)
    except (StateError, OSError, UnicodeError) as error:
        return None, [f"unverified {label} {path}: {error}; capture and register a fresh report"]
    differences = _differences(saved, live)
    if gaps or differences:
        return None, [
            f"stale {label} {path}: " + "; ".join(differences + gaps)
            + "; capture and register a fresh report"
        ]
    return {"snapshot_id": snapshot, "report_digest": report_digest}, []
