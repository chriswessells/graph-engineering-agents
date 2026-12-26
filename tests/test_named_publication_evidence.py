"""Offline CLI regressions for reviewed publication evidence and refreshes."""

import json

import pytest

from tests.test_criterion_evidence import ITEM_FIELDS
from tests.test_named_runs import (
    BUILD, PLAN, RECORD, STATUS, VERIFY,
    approve, approved_pair, failure, markdown_frontmatter, named_path, plan,
    record_review, record_tests, snapshot, success, transition, write_artifact, write_wave_inputs,
)

RUN = "publication"
SPEC = "release"
CRITERION = f"{SPEC}/AC-1"
ITEM = "wiki-page"
OBSERVATION = "evidence/public-page.json"
DOC = "docs/release.md"
REMOTE = "https://example.invalid/repo.wiki.git"
URL = "https://example.invalid/wiki/Public-Page"
PUB_STATUS = "provenance-builder/scripts/publication-status.py"
TARGET = ("--criterion", CRITERION, "--item", ITEM)
SELECT = ("--wave", "1", *TARGET)
HISTORICAL = {
    "remote": REMOTE,
    "url": URL,
    "revision": "a" * 40,
    "result": "verified",
    "observed_at": "2026-12-26T10:00:00Z",
}
BASELINE_FIELDS = (
    "run_id", "dag_digest", "wave", "criterion_id", "item_id", "snapshot_id", "report_digest",
)


def declare(root):
    approved_pair(root, SPEC)
    item = {
        "type": "observation", "path": OBSERVATION,
        "publication": {"remote": REMOTE, "url": URL},
    }
    declaration = json.dumps({"AC-1": {ITEM: item}})
    spec = root / f"specs/{SPEC}.md"
    spec.write_text(spec.read_text().replace("\n---\n", f"\nevidence_requirements: {declaration}\n---\n", 1))


def start_wave(root, historical=None):
    declare(root)
    digest = plan(root, RUN, SPEC, "--deliverable", f"design-{SPEC}={DOC}")
    approve(root, RUN, digest)
    transition(root, RUN, "active")
    write_artifact(root, DOC, "# Release\n")
    write_artifact(root, OBSERVATION, json.dumps(historical if historical is not None else HISTORICAL))
    write_wave_inputs(root, RUN, digest, [DOC])
    return digest


def capture_and_stage(root, *, verdict="APPROVED", attempt="1"):
    capture = success(root, RECORD, RUN, "--wave", "1", "capture-item", *TARGET,
                      "--attempt", attempt, "--review-role", "pe")
    report = "reports/publication-review.md"
    identity = {key: capture[key] for key in ITEM_FIELDS}
    identity["review_role"] = capture["review_role"]
    write_artifact(
        root, report, f"{markdown_frontmatter(identity)}\n## Review Verdict\n\n**Verdict:** {verdict}\n",
    )
    return ("--wave", "1", "record-item", *TARGET, "--attempt", attempt,
            "--snapshot", capture["snapshot_id"], "--report", report)


def latest_report(base, *, at="2026-12-26T11:00:00Z", **overrides):
    return {
        **{key: base[key] for key in BASELINE_FIELDS},
        "remote": REMOTE, "expected_url": URL, "observed_at": at, "result": "verified",
        "checked_url": URL, "revision": HISTORICAL["revision"], **overrides,
    }


def refresh_args(root, check):
    staged = "reports/latest-publication.json"
    write_artifact(root, staged, json.dumps(check))
    return (*SELECT, "--refresh-report", staged)


def test_publication_refresh_tracks_status_and_preserves_completed_evidence(project_root):
    root = project_root
    digest = start_wave(root)
    record_tests(root, RUN)
    record_review(root, RUN)
    registered = success(root, RECORD, RUN, *capture_and_stage(root))
    success(root, BUILD, RUN)
    assert success(root, VERIFY, RUN)["verdict"] == "COMPLETE"
    transition(root, RUN, "complete")
    state = named_path(root, RUN)
    wave_status = state / "waves/1/status.json"
    completion_bytes = wave_status.read_bytes()
    completed = snapshot(state)

    baseline = success(root, PUB_STATUS, RUN, *SELECT)
    assert baseline["status"] == "unchecked"
    assert baseline["latest_check"] is None
    assert baseline["target"] == {"remote": REMOTE, "url": URL}
    assert baseline["historical_publication"] == HISTORICAL
    assert baseline["dag_digest"] == digest
    for field in BASELINE_FIELDS:
        assert baseline[field] == registered[field]
    provenance = json.loads((state / "provenance.json").read_bytes())
    [criterion] = provenance["acceptance_criteria"]
    [item] = criterion["required_evidence"]
    assert item["historical_publication"] == HISTORICAL
    assert snapshot(state) == completed  # Status without a refresh is read-only.

    current = latest_report(baseline)
    failure(root, PUB_STATUS, RUN, *refresh_args(root, {**current, "observed_at": HISTORICAL["observed_at"]}))
    assert snapshot(state) == completed
    url_change = latest_report(
        baseline, at="2026-12-26T12:00:00Z", checked_url="https://example.invalid/wiki/Moved",
    )
    revision_change = latest_report(baseline, at="2026-12-26T13:00:00Z", revision="b" * 40)
    unavailable = {key: value for key, value in current.items() if key not in ("checked_url", "revision")}
    unavailable.update(result="unavailable", reason="Independent verifier could not reach the remote",
                       observed_at="2026-12-26T14:00:00Z")
    for check, expected in (
        (current, "current"), (url_change, "changed"), (revision_change, "changed"), (unavailable, "unavailable"),
    ):
        refreshed = success(root, PUB_STATUS, RUN, *refresh_args(root, check))
        assert refreshed["status"] == expected
        assert refreshed["latest_check"] == check
        assert refreshed["historical_publication"] == HISTORICAL
        assert success(root, PUB_STATUS, RUN, *SELECT) == refreshed

    refreshed_state = snapshot(state)
    [new_file] = refreshed_state.keys() - completed.keys()
    assert new_file.name == "publication-check.json"
    assert {key: refreshed_state[key] for key in completed} == completed
    assert success(root, PUB_STATUS, RUN, *refresh_args(root, unavailable))["status"] == "unavailable"
    for rejected in (
        latest_report(baseline, at="2026-12-26T15:00:00Z", item_id="another-page"),
        latest_report(baseline, at="2026-12-26T15:00:00Z", expected_url=URL + "-elsewhere"),
        latest_report(baseline, at="2026-12-26T15:00:00Z", report_digest="0" * 64),
        revision_change,
        {**unavailable, "reason": "Conflicting report at the same time"},
    ):
        failure(root, PUB_STATUS, RUN, *refresh_args(root, rejected))
        assert snapshot(state) == refreshed_state
    assert success(root, VERIFY, RUN)["verdict"] == "COMPLETE"
    assert success(root, PLAN, RUN)["run_status"] == "complete"

    new_historical = {**HISTORICAL, "revision": "c" * 64, "observed_at": "2026-12-26T15:00:00Z"}
    write_artifact(root, OBSERVATION, json.dumps(new_historical))
    failure(root, PUB_STATUS, RUN, *SELECT)
    assert "INCOMPLETE" in failure(root, VERIFY, RUN)
    assert snapshot(state) == refreshed_state
    success(root, RECORD, RUN, *capture_and_stage(root, attempt="2"))
    renewed = success(root, PUB_STATUS, RUN, *SELECT)
    assert renewed["status"] == "unchecked"
    assert renewed["latest_check"] is None
    assert renewed["historical_publication"] == new_historical
    assert renewed["snapshot_id"] != baseline["snapshot_id"]
    failure(root, PUB_STATUS, RUN, *refresh_args(root, unavailable))
    assert wave_status.read_bytes() == completion_bytes


@pytest.mark.parametrize(
    "overrides",
    [{"url": URL + "-wrong"}, {"remote": REMOTE + "-wrong"}, {"result": "unverified"}, {"revision": "abcd"}],
    ids=["url", "remote", "result", "revision"],
)
def test_historical_publication_rejects_unverified_or_mismatched_observation(project_root, overrides):
    root = project_root
    start_wave(root, {**HISTORICAL, **overrides})
    failure(root, RECORD, RUN, *capture_and_stage(root))
    failure(root, PUB_STATUS, RUN, *SELECT)


def test_historical_publication_requires_current_approved_capture(project_root):
    root = project_root
    start_wave(root)
    record_tests(root, RUN)
    record_review(root, RUN)
    failure(root, PUB_STATUS, RUN, *SELECT)

    args = capture_and_stage(root, verdict="NEEDS_CHANGES")
    stage = root / args[-1]
    original = stage.read_text()
    stage.write_text(original.replace(f"item_id: {ITEM}", "item_id: another-page"))
    failure(root, RECORD, RUN, *args)
    stage.write_text(original)
    success(root, RECORD, RUN, *args)
    failure(root, PUB_STATUS, RUN, *SELECT)
    success(root, BUILD, RUN)
    assert "INCOMPLETE" in failure(root, VERIFY, RUN)
    failure(root, STATUS, RUN, "--wave", "1", "--status", "complete")


def test_publication_overlap_invalidates_live_evidence_even_when_bytes_match(project_root):
    root = project_root
    start_wave(root)
    observation = root / OBSERVATION
    deliverable = root / DOC
    deliverable.write_bytes(observation.read_bytes())
    record_tests(root, RUN)
    record_review(root, RUN)
    args = capture_and_stage(root)
    success(root, RECORD, RUN, *args)
    success(root, BUILD, RUN)
    assert success(root, VERIFY, RUN)["verdict"] == "COMPLETE"
    assert success(root, PUB_STATUS, RUN, *SELECT)["historical_publication"] == HISTORICAL
    transition(root, RUN, "complete")
    state = named_path(root, RUN)
    before = snapshot(state)
    observation_bytes = observation.read_bytes()

    observation.unlink()
    observation.symlink_to(deliverable)
    assert observation.read_bytes() == deliverable.read_bytes() == observation_bytes
    for script, invocation in ((RECORD, args), (PUB_STATUS, SELECT), (VERIFY, ())):
        diagnostic = failure(root, script, RUN, *invocation)
        assert OBSERVATION in diagnostic and DOC in diagnostic
        assert "also serves as base wave evidence" in diagnostic
    assert snapshot(state) == before


@pytest.mark.parametrize("deliverable", [URL, "../outside.md"])
def test_publication_declaration_does_not_relax_local_deliverable_paths(project_root, deliverable):
    root = project_root
    declare(root)
    diagnostic = failure(
        root, PLAN, RUN, "--spec", SPEC, "--design", f"design-{SPEC}",
        "--deliverable", f"design-{SPEC}={deliverable}",
    )
    assert deliverable in diagnostic
    assert not (named_path(root, RUN) / "dag.json").exists()
