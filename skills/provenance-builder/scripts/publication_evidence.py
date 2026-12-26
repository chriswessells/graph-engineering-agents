"""Validate supplied publication evidence and track its latest offline check."""

import re
from datetime import datetime
from pathlib import Path

from named_evidence import (
    DIGEST,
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
from criterion_requirements import validate_publication_url
from run_context import RunContext, StateError, named_provenance_module

REVISION = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
OBSERVED_AT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _observation_time(value: object) -> datetime:
    if isinstance(value, str) and OBSERVED_AT.fullmatch(value):
        try:
            return datetime.fromisoformat(value)
        except ValueError as error:
            raise StateError(f"Invalid publication observed_at: {value}") from error
    raise StateError("Publication observed_at must be an RFC 3339 timestamp with timezone")


def _require_revision(value: object) -> None:
    if not isinstance(value, str) or not REVISION.fullmatch(value) or set(value) == {"0"}:
        raise StateError("Publication revision must be a full nonzero lowercase Git object ID")


def read_publication_observation(context: RunContext, requirement: dict, captured: dict) -> dict:
    """Read the publication observation only if its bytes match the capture."""
    path = requirement["path"]
    raw = context.confined_artifact(path).read_bytes()
    if captured.get(path) != _sha(raw):
        raise StateError(f"Stale publication observation {path}; capture and review it again")
    observation = parse_evidence_json(raw, path)
    if set(observation) != {"remote", "url", "revision", "result", "observed_at"}:
        raise StateError(f"Publication observation {path} requires remote, url, revision, result, and observed_at")
    target = requirement["publication"]
    if any(observation[key] != target[key] for key in target):
        raise StateError(f"Publication observation {path} does not match the declared remote and URL")
    if observation["result"] != "verified":
        raise StateError(f"Publication observation {path} must record a verified result")
    _require_revision(observation["revision"])
    _observation_time(observation["observed_at"])
    return observation


def _check_fields(check: dict, target_identity: dict) -> datetime:
    for key, expected in target_identity.items():
        value = check.get(key)
        if type(value) is not type(expected) or value != expected:
            raise StateError(f"Publication check {key} does not match the selected target")
    required = set(target_identity) | {"snapshot_id", "report_digest", "observed_at", "result"}
    for key in ("snapshot_id", "report_digest"):
        value = check.get(key)
        if not isinstance(value, str) or not DIGEST.fullmatch(value):
            raise StateError(f"Publication check {key} must be a SHA-256 digest")
    if check.get("result") == "verified" and set(check) == required | {"checked_url", "revision"}:
        validate_publication_url(check["checked_url"], "Publication checked_url")
        _require_revision(check["revision"])
    elif check.get("result") == "unavailable" and set(check) == required | {"reason"}:
        if not isinstance(check["reason"], str) or not check["reason"].strip():
            raise StateError("An unavailable publication check requires a nonblank reason")
    else:
        raise StateError("Publication check requires a verified URL and revision or an unavailable reason")
    return _observation_time(check["observed_at"])


def _latest_check(
    context: RunContext, path: Path, target_identity: dict, baseline: dict, historical: dict,
    refresh_report: str | None,
) -> dict | None:
    historical_time = _observation_time(historical["observed_at"])
    previous = None
    previous_time = historical_time
    saved = _read_state_bytes(context, path, optional=True)
    if saved is not None:
        check = parse_evidence_json(saved, str(path))
        observed = _check_fields(check, target_identity)
        if all(check[key] == value for key, value in baseline.items()):
            if observed <= historical_time:
                raise StateError("Saved publication check is not later than the historical observation")
            previous, previous_time = check, observed
    if refresh_report is None:
        return previous

    staged = resolve_staged_report(context, refresh_report)
    check = parse_evidence_json(staged.read_bytes(), refresh_report)
    observed = _check_fields(check, target_identity)
    for key, value in baseline.items():
        if check[key] != value:
            raise StateError(f"Publication check {key} does not match the reviewed historical reference")
    if check == previous:
        return previous
    if observed <= previous_time:
        raise StateError("Publication check must be later than the historical observation and latest applicable check")
    _publish_bytes(context, path, _canonical(check))
    return check


def publication_status(
    context: RunContext, dag: dict, digest: str, wave: int, criterion: str, item: str,
    *, refresh_report: str | None = None,
) -> dict:
    """Read the reviewed publication reference and optionally register a supplied check."""
    from criterion_evidence import _item_dir, _selected_item, read_item

    requirement = _selected_item(context, dag, wave, criterion, item)
    target = requirement.get("publication")
    if target is None:
        raise StateError(f"Criterion {criterion} item {item} has no publication declaration")
    deliverables, implementations, _ = wave_implementation_paths(context, dag, digest, wave)
    base_paths = deliverables | implementations | set(wave_test_paths(context, digest, wave))
    result, gaps = read_item(
        context, dag, digest, wave, criterion, item, requirement,
        base_paths=base_paths, review_approved=named_provenance_module().has_approved_verdict,
    )
    if gaps:
        raise StateError("No verified historical publication reference: " + "; ".join(gaps))

    historical = result["historical_publication"]
    identity = {**_identity(context, digest, wave), "criterion_id": criterion, "item_id": item}
    baseline = {key: result[key] for key in ("snapshot_id", "report_digest")}
    target_identity = {**identity, "remote": target["remote"], "expected_url": target["url"]}
    path = _item_dir(context, wave, criterion, item) / "publication-check.json"
    check = _latest_check(context, path, target_identity, baseline, historical, refresh_report)
    if check is None:
        status = "unchecked"
    elif check["result"] == "unavailable":
        status = "unavailable"
    elif check["checked_url"] == historical["url"] and check["revision"] == historical["revision"]:
        status = "current"
    else:
        status = "changed"
    return {
        **identity, **baseline, "target": target, "historical_publication": historical,
        "latest_check": check, "status": status,
    }
