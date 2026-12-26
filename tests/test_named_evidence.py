"""CLI coverage for named evidence registration and content freshness."""

import hashlib
import json

import pytest

from tests.test_named_runs import (
    BUILD,
    RECORD,
    TEST_FILE,
    VERIFY,
    approve,
    approved_pair,
    capture_evidence,
    complete_documentation,
    failure,
    named_path,
    plan,
    record_review,
    record_tests,
    snapshot,
    stage_review,
    stage_tests,
    success,
    transition,
    write_artifact,
    write_path_only_evidence,
    write_wave_inputs,
)

RUN = "docs"
DELIVERABLE = "docs/guide.md"
SOURCE = "src/guide.py"


def start_wave(root, *, implementation=False):
    approved_pair(root, "guide")
    digest = plan(root, RUN, "guide", "--deliverable", f"design-guide={DELIVERABLE}")
    approve(root, RUN, digest)
    transition(root, RUN, "active")
    write_artifact(root, DELIVERABLE, "# Guide\n")
    files = [DELIVERABLE]
    if implementation:
        write_artifact(root, SOURCE, "VERSION = 1\n")
        files.append(SOURCE)
    write_wave_inputs(root, RUN, digest, files)
    return digest


def register_review_args(capture, report, *, role="pe", iteration=1):
    return (
        "--wave", "1", "record-review", "--snapshot", capture["snapshot_id"],
        "--role", role, "--iteration", str(iteration), "--report", report,
    )


def register_tests_args(capture, report):
    return ("--wave", "1", "record-tests", "--snapshot", capture["snapshot_id"], "--report", report)


def assert_complete(root):
    assert success(root, VERIFY, RUN, "--wave", "1")["verdict"] == "COMPLETE"


def assert_stale(root, path):
    diagnostic = failure(root, VERIFY, RUN, "--wave", "1")
    assert "stale" in diagnostic.lower()
    assert path in diagnostic


def content_digest(contents):
    return hashlib.sha256(contents).hexdigest()


def edit_in_place(root, path):
    with (root / path).open("a") as stream:
        stream.write("\n# Same-path edit after capture\n")


def test_completed_docs_validate_with_registered_evidence(project_root):
    root = project_root
    digest = complete_documentation(root, RUN, "guide")
    state = named_path(root, RUN)
    before = snapshot(state)
    assert_complete(root)
    quality = state / "waves/1/test-results.json"
    review = state / "reviews/wave-1-pe-1.md"
    for kind, report in [("tests", quality), ("review", review)]:
        report_digest = content_digest(report.read_bytes())
        record = state / f"waves/1/evidence/registrations/{kind}-{report_digest}.json"
        receipt = json.loads(record.read_bytes())
        manifest_file = state / f"waves/1/evidence/snapshots/{receipt['snapshot_id']}.json"
        assert content_digest(manifest_file.read_bytes()) == receipt["snapshot_id"]
        manifest = json.loads(manifest_file.read_bytes())
        assert (manifest["run_id"], manifest["wave"], manifest["dag_digest"]) == (RUN, 1, digest)
        assert manifest["files"]["deliverables"][DELIVERABLE] == content_digest((root / DELIVERABLE).read_bytes())
        assert manifest["files"]["tests"][TEST_FILE] == content_digest((root / TEST_FILE).read_bytes())
    assert snapshot(state) == before


@pytest.mark.parametrize("changed_path", [DELIVERABLE, SOURCE, TEST_FILE])
def test_same_path_changes_stay_stale_after_rebuild(project_root, changed_path):
    root = project_root
    start_wave(root, implementation=True)
    record_tests(root, RUN)
    record_review(root, RUN)
    success(root, BUILD, RUN)
    assert_complete(root)
    state = named_path(root, RUN)
    before = snapshot(state / "waves/1")
    reviews = snapshot(state / "reviews")
    edit_in_place(root, changed_path)

    assert_stale(root, changed_path)
    success(root, BUILD, RUN, "--dry-run")
    assert snapshot(state / "waves/1") == before
    success(root, BUILD, RUN)
    assert_stale(root, changed_path)
    assert snapshot(state / "waves/1") == before
    assert snapshot(state / "reviews") == reviews
    failure(root, "state-update/scripts/update-wave-status.py", RUN, "--wave", "1", "--status", "complete")


@pytest.mark.parametrize("first_refresh", ["tests", "review"])
def test_refresh_requires_independent_evidence_and_preserves_history(project_root, first_refresh):
    root = project_root
    complete_documentation(root, RUN, "guide")
    state = named_path(root, RUN)
    status = state / "waves/1/status.json"
    quality = state / "waves/1/test-results.json"
    provenance = state / "provenance.json"
    old_review = state / "reviews/wave-1-pe-1.md"
    prior_status = status.read_bytes()
    prior_quality = quality.read_bytes()
    prior_provenance = provenance.read_bytes()
    prior_review = old_review.read_bytes()
    edit_in_place(root, DELIVERABLE)

    if first_refresh == "tests":
        record_tests(root, RUN)
    else:
        record_review(root, RUN, iteration=2)
    success(root, BUILD, RUN)
    assert_stale(root, DELIVERABLE)
    if first_refresh == "tests":
        record_review(root, RUN, iteration=2)
    else:
        record_tests(root, RUN)
    assert "INCOMPLETE" in failure(root, VERIFY, RUN, "--wave", "1")
    success(root, BUILD, RUN)

    assert_complete(root)
    assert status.read_bytes() == prior_status
    assert old_review.read_bytes() == prior_review
    assert (state / "reviews/wave-1-pe-2.md").is_file()
    quality_archive = state / "waves/1/evidence/archive/test-results" / f"{content_digest(prior_quality)}.json"
    provenance_archive = state / "evidence/archive/provenance" / f"{content_digest(prior_provenance)}.json"
    assert quality_archive.read_bytes() == prior_quality
    assert provenance_archive.read_bytes() == prior_provenance
    assert quality.read_bytes() != prior_quality
    assert provenance.read_bytes() != prior_provenance


@pytest.mark.parametrize("kind", ["tests", "review"])
def test_captured_report_cannot_be_registered_after_same_path_edit(project_root, kind):
    root = project_root
    start_wave(root)
    if kind == "tests":
        capture = capture_evidence(root, RUN)
        report = stage_tests(root, capture)
        args = register_tests_args(capture, report)
    else:
        capture = capture_evidence(root, RUN, role="pe", iteration=1)
        report = stage_review(root, capture)
        args = register_review_args(capture, report)
    state = named_path(root, RUN)
    prior_state = snapshot(state)
    report_bytes = (root / report).read_bytes()
    edit_in_place(root, DELIVERABLE)

    diagnostic = failure(root, RECORD, RUN, *args)
    assert "stale" in diagnostic.lower()
    assert DELIVERABLE in diagnostic
    assert snapshot(state) == prior_state
    assert (root / report).read_bytes() == report_bytes

    if kind == "tests":
        replacement = capture_evidence(root, RUN)
        substituted = register_tests_args(replacement, report)
    else:
        replacement = capture_evidence(root, RUN, role="pe", iteration=1)
        substituted = register_review_args(replacement, report)
    assert replacement["snapshot_id"] != capture["snapshot_id"]
    new_state = snapshot(state)
    assert "snapshot" in failure(root, RECORD, RUN, *substituted).lower()
    assert snapshot(state) == new_state


def test_delayed_or_relabeled_approval_cannot_override_newer_rejection(project_root):
    root = project_root
    start_wave(root)
    record_tests(root, RUN)
    old_capture = capture_evidence(root, RUN, role="pe", iteration=1)
    old_report = stage_review(root, old_capture)
    record_review(root, RUN, iteration=2, verdict="NEEDS_CHANGES")
    state = named_path(root, RUN)
    before = snapshot(state)

    attempts = [
        register_review_args(old_capture, old_report),
        register_review_args(old_capture, old_report, role="arch"),
        register_review_args(old_capture, old_report, iteration=3),
    ]
    for args in attempts:
        failure(root, RECORD, RUN, *args)
    report = root / old_report
    original = report.read_text()
    report.write_text(original.replace("review_iteration: 1", "review_iteration: 3"))
    failure(root, RECORD, RUN, *register_review_args(old_capture, old_report, iteration=3))
    assert snapshot(state) == before

    success(root, BUILD, RUN)
    assert "INCOMPLETE" in failure(root, VERIFY, RUN, "--wave", "1")


def test_path_only_named_evidence_needs_fresh_registered_reports(project_root):
    root = project_root
    digest = start_wave(root)
    write_path_only_evidence(root, RUN, digest, DELIVERABLE)
    state = named_path(root, RUN)
    test_report = state / "waves/1/test-results.json"
    review = state / "reviews/wave-1-pe-1.md"
    old_test_report = test_report.read_bytes()
    old_review = review.read_bytes()

    success(root, BUILD, RUN)
    diagnostic = failure(root, VERIFY, RUN, "--wave", "1")
    assert "unverified" in diagnostic.lower()
    assert "capture" in diagnostic and "register" in diagnostic
    success(root, BUILD, RUN)
    assert "unverified" in failure(root, VERIFY, RUN, "--wave", "1").lower()
    assert test_report.read_bytes() == old_test_report
    assert review.read_bytes() == old_review

    record_tests(root, RUN)
    record_review(root, RUN, iteration=2)
    success(root, BUILD, RUN)
    assert_complete(root)
    assert review.read_bytes() == old_review
    archived = state / "waves/1/evidence/archive/test-results" / f"{content_digest(old_test_report)}.json"
    assert archived.read_bytes() == old_test_report


def test_editing_registered_report_bytes_does_not_create_evidence(project_root):
    root = project_root
    start_wave(root)
    record_tests(root, RUN)
    record_review(root, RUN)
    success(root, BUILD, RUN)
    assert_complete(root)
    state = named_path(root, RUN)
    review = state / "reviews/wave-1-pe-1.md"
    review.write_bytes(review.read_bytes() + b"\nEdited after registration.\n")

    success(root, BUILD, RUN)
    assert "receipt" in failure(root, VERIFY, RUN, "--wave", "1").lower()
