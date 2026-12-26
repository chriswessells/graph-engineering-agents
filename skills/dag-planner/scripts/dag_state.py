"""Shared DAG state, approval, and wave readiness helpers."""

import fcntl
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

APPROVED_PHASES = {"approved", "executing"}
WAVE_STATUSES = {"pending", "active", "complete", "blocked", "escalated"}


class StateError(ValueError):
    """The workflow state is missing, malformed, or unsuitable for an operation."""


def dag_path(project_root: Path) -> Path:
    return project_root / ".state" / "dag.json"


def wave_status_path(project_root: Path, wave_number: int) -> Path:
    return project_root / ".state" / "waves" / str(wave_number) / "status.json"


def wave_initiation_path(project_root: Path, wave_number: int) -> Path:
    return wave_status_path(project_root, wave_number).with_name("initiation.md")


def _is_workflow_path(path: Path) -> bool:
    state_files = {"dag.json", "provenance.json", "lessons-learned.md"}
    state_trees = {"waves", "iterations", "escalations"}
    return (path.parent.name == ".state" and path.name in state_files) or any(
        item.parent.name == ".state" and item.name in state_trees
        for item in (path, *path.parents)
    )


def _output_aliases(path: Path):
    """Visit lexical paths along a symlink chain before its resolved endpoint."""
    path = path.absolute()
    seen = set()
    for _ in range(64):
        if path in seen:
            break
        seen.add(path)
        yield Path(os.path.abspath(path))
        for component in reversed((path, *path.parents)):
            if component.is_symlink():
                path = component.parent / component.readlink() / path.relative_to(component)
                break
        else:
            return
    raise StateError("DAG output contains a symlink loop or too many redirects")


def protect_legacy_override(path: Path) -> None:
    """Keep legacy paths and aliases out of named-run state."""
    for alias in _output_aliases(path):
        parts = [part.casefold() for part in alias.parts]
        if any(parent == ".state" and child == "runs" for parent, child in zip(parts, parts[1:])):
            raise StateError(f"Legacy override cannot access named-run state: {alias}")


def dag_output_path(project_root: Path, output: Path) -> tuple[Path, bool]:
    """Resolve the candidate and reserve workflow paths for their owning command."""
    canonical = dag_path(project_root.resolve())
    destination = output.resolve()
    uses_canonical = False
    for path in _output_aliases(output):
        if not _is_workflow_path(path):
            continue
        if (
            path.name != "dag.json" or path.parent.name != ".state"
            or path.parent.parent.resolve() != canonical.parent.parent
        ):
            raise StateError(f"DAG output cannot overwrite reserved workflow state: {path}")
        uses_canonical = True
    if uses_canonical and destination != canonical:
        raise StateError(f"Canonical DAG path cannot redirect output to {destination}")
    return destination, destination == canonical


@contextmanager
def project_lock(project_root: Path):
    """Serialize workflow mutations without creating a lock file."""
    fd = os.open(project_root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def atomic_write(path: Path, content: str) -> None:
    """Publish a complete file or leave the existing file in place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(content)
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise StateError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite(value: str):
    raise StateError(f"invalid JSON number {value!r}")


def read_object(path: Path, label: str, *, allow_missing: bool = False) -> dict | None:
    """Read a JSON object and report errors with the relevant file path."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        if allow_missing and not path.is_symlink():
            return None
        raise StateError(f"{label} not found: {path}") from error
    except (OSError, UnicodeError) as error:
        raise StateError(f"Cannot read {label} {path}: {error}") from error

    try:
        data = json.loads(
            text, object_pairs_hook=_unique_object, parse_constant=_reject_nonfinite
        )
    except (ValueError, RecursionError) as error:
        raise StateError(f"Invalid JSON in {label} {path}: {error}") from error
    if not isinstance(data, dict):
        raise StateError(f"Invalid {label} {path}: must contain a JSON object")
    return data


def dag_shape_errors(dag: dict, state_directory: str = ".state") -> list[str]:
    """Check the structure needed by the validator and the readiness gate."""
    waves = dag.get("waves")
    if not isinstance(waves, list):
        return ["DAG 'waves' field must be an array"]
    if not waves:
        return ["DAG has no waves defined"]

    errors = []
    for number, wave in enumerate(waves, start=1):
        expected_id = f"wave-{number}"
        if not isinstance(wave, dict) or wave.get("id") != expected_id:
            errors.append(f"DAG wave at position {number} must have ID '{expected_id}'")
            continue
        for key in ("designs", "depends_on"):
            values = wave.get(key)
            if not isinstance(values, list) or not all(
                isinstance(value, str) and value for value in values
            ):
                errors.append(f"Wave '{expected_id}' requires a '{key}' array of strings")
        if "initiation_file" in wave and (
            wave["initiation_file"] != f"{state_directory}/waves/{number}/initiation.md"
        ):
            errors.append(f"Wave '{expected_id}' has an incorrect initiation_file")
    return errors


def dag_digest(dag: dict) -> str:
    """Fingerprint the reviewed plan independently of execution metadata."""
    metadata = {"status", "approved_at", "approval_digest"}
    if "run_id" in dag and "approval_protocol" in dag:
        metadata.add("approval_review")
    definition = {key: value for key, value in dag.items() if key not in metadata}
    definition["waves"] = [
        {key: value for key, value in wave.items() if key != "status"}
        for wave in dag["waves"]
    ]
    try:
        canonical = json.dumps(definition, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (ValueError, RecursionError) as error:
        raise StateError(f"Cannot fingerprint DAG: {error}") from error
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def has_approval(dag: dict, digest: str, *, allow_complete: bool = False) -> bool:
    """Check that the recorded approval still applies to this plan."""
    phase = dag.get("status")
    timestamp = dag.get("approved_at")
    if (
        not isinstance(phase, str)
        or (phase not in APPROVED_PHASES and not (allow_complete and phase == "complete"))
        or dag.get("approval_digest") != digest or not isinstance(timestamp, str)
    ):
        return False
    try:
        return datetime.fromisoformat(timestamp).utcoffset() is not None
    except ValueError:
        return False


def read_wave_status(
    path: Path, wave_number: int, *, allow_missing: bool = False
) -> dict | None:
    data = read_object(path, "wave status", allow_missing=allow_missing)
    if data is None:
        return None
    status = data.get("status")
    if (
        type(data.get("wave")) is not int or data["wave"] != wave_number
        or not isinstance(status, str) or status not in WAVE_STATUSES
    ):
        raise StateError(f"Invalid wave status for wave-{wave_number}: {path}")
    return data


def progressed_waves(project_root: Path) -> list[dict]:
    """Get authoritative status records for waves that have already started."""
    waves_dir = project_root / ".state" / "waves"
    try:
        directories = list(waves_dir.iterdir())
    except FileNotFoundError:
        return []
    records = []
    for directory in sorted(directories):
        path = directory / "status.json"
        if not path.exists() and not path.is_symlink():
            continue
        if not re.fullmatch(r"[1-9][0-9]*", directory.name):
            raise StateError(f"Invalid wave status path: {path}")
        record = read_wave_status(path, int(directory.name))
        if record["status"] != "pending":
            records.append(record)
    return records


def require_wave_ready(project_root: Path, wave_number: int) -> tuple[dict, str]:
    """Return the frozen wave definition and digest after verifying readiness."""
    path = dag_path(project_root)
    protect_legacy_override(path)
    dag = read_object(path, "DAG")
    if "run_id" in dag:
        raise StateError("Named DAG must be executed with --run")
    errors = dag_shape_errors(dag)
    if errors:
        raise StateError("; ".join(errors))
    digest = dag_digest(dag)
    if not has_approval(dag, digest):
        raise StateError("DAG has no matching approval for its current definition")
    waves = dag["waves"]
    if not 1 <= wave_number <= len(waves):
        raise StateError(f"wave-{wave_number} not found in DAG")

    wave = waves[wave_number - 1]
    wave_ids = {item["id"]: number for number, item in enumerate(waves, start=1)}
    for predecessor in wave["depends_on"]:
        number = wave_ids.get(predecessor)
        if number is None or number >= wave_number:
            raise StateError(f"Invalid prerequisite {predecessor!r} for {wave['id']}")
        path = wave_status_path(project_root, number)
        protect_legacy_override(path)
        state = read_wave_status(path, number, allow_missing=True)
        if state is None:
            raise StateError(f"Prerequisite {predecessor} has no status file: {path}")
        if state["status"] != "complete":
            raise StateError(f"Prerequisite {predecessor} is {state['status']}, expected complete")
        if "run_id" in state:
            raise StateError(f"Prerequisite {predecessor} belongs to a named run")
        if state.get("dag_digest") != digest:
            raise StateError(f"Prerequisite {predecessor} has no matching DAG digest: {path}")
    return wave, digest


def require_current_initiation(project_root: Path, wave_number: int, digest: str) -> None:
    """Reject a present handoff unless it belongs to this wave and its approved DAG."""
    path = wave_initiation_path(project_root, wave_number)
    diagnostic = (
        f"Initiation for wave-{wave_number} does not match the approved DAG; "
        "run generate-wave-initiation.py again"
    )
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError as error:
        if path.is_symlink():
            raise StateError(diagnostic) from error
        return
    except (OSError, UnicodeError) as error:
        raise StateError(diagnostic) from error

    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise StateError(diagnostic)

    fields = {"wave": [], "dag_digest": []}
    for line in lines[1:lines.index("---", 1)]:
        key, _, value = line.partition(":")
        key = key.strip()
        if key in fields:
            fields[key].append(value.strip())
    if fields != {"wave": [str(wave_number)], "dag_digest": [digest]}:
        raise StateError(diagnostic)
