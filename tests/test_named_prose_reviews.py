"""Separate prose review evidence and staging through the named wave CLI."""

import pytest

from tests.test_named_runs import (
    BUILD, RECORD, STATUS, VERIFY, approved_pair, approve, capture_evidence, failure,
    named_path, plan, record_review, record_tests, stage_review, success, transition,
    write_artifact, write_wave_inputs,
)

RUN = "prose-review"
DOC = "docs/guide.md"
SOURCE = "src/guide.py"
STAGING_HINT = "outside .state/"


def start_wave(root, *, mixed=False):
    approved_pair(root, "guide")
    files = [DOC, SOURCE] if mixed else [DOC]
    args = [value for path in files for value in ("--deliverable", f"design-guide={path}")]
    digest = plan(root, RUN, "guide", *args)
    approve(root, RUN, digest)
    transition(root, RUN, "active")
    write_artifact(root, DOC, "# Guide\n")
    if mixed:
        write_artifact(root, SOURCE, "VALUE = 1\n")
    write_wave_inputs(root, RUN, digest, files)
    return digest


def prose_registration_args(capture, report):
    return (
        "--wave", "1", "record-review", "--role", "prose", "--iteration",
        str(capture["review_iteration"]), "--snapshot", capture["snapshot_id"], "--report", report,
    )


@pytest.mark.parametrize(("mixed", "technical_role"), [(False, "pe"), (True, "arch")],
                         ids=["documentation-only", "mixed"])
def test_prose_review_complements_required_technical_provenance(project_root, mixed, technical_role):
    root = project_root
    digest = start_wave(root, mixed=mixed)
    capture = capture_evidence(root, RUN, role="prose", iteration=1)
    assert capture["run_id"] == RUN
    assert capture["dag_digest"] == digest
    assert capture["wave"] == 1
    assert capture["review_role"] == "prose"
    assert capture["review_iteration"] == 1
    assert capture["snapshot_id"]
    staged = stage_review(root, capture)
    success(root, RECORD, RUN, *prose_registration_args(capture, staged))
    saved = named_path(root, RUN) / "reviews/wave-1-prose-1.md"
    assert saved.read_bytes() == (root / staged).read_bytes()
    record_tests(root, RUN)

    success(root, BUILD, RUN)
    assert "INCOMPLETE" in failure(root, VERIFY, RUN)
    assert "provenance" in failure(root, STATUS, RUN, "--wave", "1", "--status", "complete").lower()

    record_review(root, RUN, role=technical_role)
    success(root, BUILD, RUN)
    assert success(root, VERIFY, RUN)["verdict"] == "COMPLETE"
    transition(root, RUN, "complete")


def test_prose_registration_rejects_invalid_identity_verdict_and_staging(project_root):
    root = project_root
    start_wave(root)
    capture = capture_evidence(root, RUN, role="prose", iteration=1)
    relative = stage_review(root, capture, verdict="NEEDS_REVISION")
    staged = root / relative
    original = staged.read_text()
    for before, after in [
        (f"run_id: {RUN}", "run_id: other-run"),
        (f"dag_digest: {capture['dag_digest']}", "dag_digest: " + "0" * 64),
        ("wave: 1", "wave: 2"),
        ("review_role: prose", "review_role: pe"),
        ("review_iteration: 1", "review_iteration: 2"),
        (f"snapshot_id: {capture['snapshot_id']}", "snapshot_id: " + "0" * 64),
        ("**Verdict:** NEEDS_REVISION", "> **Verdict:** APPROVED"),
    ]:
        assert before in original
        staged.write_text(original.replace(before, after, 1))
        failure(root, RECORD, RUN, *prose_registration_args(capture, relative))
    staged.write_text(original)
    mis_staged = ".state/noncanonical-prose.md"
    write_artifact(root, mis_staged, original)
    diagnostic = failure(root, RECORD, RUN, *prose_registration_args(capture, mis_staged))
    assert STAGING_HINT in diagnostic and "checkout" in diagnostic

    success(root, RECORD, RUN, *prose_registration_args(capture, relative))
    saved = named_path(root, RUN) / "reviews/wave-1-prose-1.md"
    assert saved.read_text() == original
    assert "**Verdict:** NEEDS_REVISION" in saved.read_text()


def test_prose_registration_requires_new_capture_after_edit(project_root):
    root = project_root
    start_wave(root)
    capture = capture_evidence(root, RUN, role="prose", iteration=1)
    report = stage_review(root, capture)
    write_artifact(root, DOC, "# Revised guide\n")
    diagnostic = failure(root, RECORD, RUN, *prose_registration_args(capture, report))
    assert DOC in diagnostic
    assert not (named_path(root, RUN) / "reviews/wave-1-prose-1.md").exists()

    refreshed = capture_evidence(root, RUN, role="prose", iteration=1)
    assert refreshed["snapshot_id"] != capture["snapshot_id"]
    report = stage_review(root, refreshed)
    success(root, RECORD, RUN, *prose_registration_args(refreshed, report))
