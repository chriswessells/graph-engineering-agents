"""CLI regressions for external prerequisite evidence and strict eligibility."""

import json

import pytest

from tests.test_named_runs import (
    BUILD,
    INITIATE,
    PLAN,
    STATUS,
    VERIFY,
    approve,
    approved_pair,
    complete_documentation,
    failure,
    named_path,
    plan,
    record_review,
    record_tests,
    snapshot,
    success,
    transition,
    write_artifact,
    write_evidence,
    write_path_only_evidence,
)

SOURCE = "source-run"
DEPENDENT = "dependent-run"
SOURCE_DOC = "docs/upstream.md"


def dependent_plan(root, *, strict=False):
    approved_pair(root, "dependent", dependencies=["design-upstream"])
    policy = ("--require-current-prerequisites",) if strict else ()
    digest = plan(root, DEPENDENT, "dependent", "--requires", f"{SOURCE}:1", *policy)
    approve(root, DEPENDENT, digest)
    return digest


def make_source_evidence_outdated(root, source_digest, reason):
    if reason == "unregistered":
        write_path_only_evidence(root, SOURCE, source_digest, SOURCE_DOC)
    else:
        with (root / SOURCE_DOC).open("a") as stream:
            stream.write("\nEdited after approval.\n")
    assert "INCOMPLETE" in failure(root, VERIFY, SOURCE, "--wave", "1")


def external_summary(root, source_digest, *, strict, historical, evidence):
    resumed = success(root, PLAN, DEPENDENT)
    assert resumed["require_current_prerequisites"] is strict
    summary, = resumed["external_prerequisites"]
    assert summary["run_id"] == SOURCE
    assert summary["wave"] == 1
    assert summary["dag_digest"] == source_digest
    assert summary["historical_status"] == historical
    assert summary["evidence_status"] == evidence
    assert bool(summary["reason"]) is (evidence != "current")
    return resumed


def handoff_text(root):
    return (named_path(root, DEPENDENT) / "waves/1/initiation.md").read_text()


@pytest.mark.parametrize("source_evidence", ["current", "unregistered", "stale"])
def test_compatibility_reports_evidence_without_changing_source(project_root, source_evidence):
    root = project_root
    digest = complete_documentation(root, SOURCE, "upstream")
    current = source_evidence == "current"
    if not current:
        make_source_evidence_outdated(root, digest, source_evidence)
    dependent_digest = dependent_plan(root)
    source = named_path(root, SOURCE)
    source_bytes = snapshot(source)
    doc_bytes = (root / SOURCE_DOC).read_bytes()
    dependent = named_path(root, DEPENDENT)
    before_resume = snapshot(dependent)

    resumed = external_summary(
        root, digest, strict=False, historical="accepted",
        evidence="current" if current else "not_current",
    )
    assert resumed["next_wave"] == 1
    assert resumed["digest"] == dependent_digest
    assert resumed["dag_status"] == "approved"
    assert snapshot(dependent) == before_resume

    success(root, INITIATE, DEPENDENT, "--wave", "1")
    text = handoff_text(root)
    assert f"`{SOURCE}:1` (pinned DAG digest `{digest}`)" in text
    if current:
        assert "Current evidence verified." in text
    else:
        assert "Historically accepted. Current evidence did not validate." in text
        assert "refresh" in text.lower()
        assert "named-runs.md" in text
    transition(root, DEPENDENT, "active")
    assert snapshot(source) == source_bytes
    assert (root / SOURCE_DOC).read_bytes() == doc_bytes


@pytest.mark.parametrize("source_evidence", ["unregistered", "stale"])
def test_strict_plan_requires_refresh_before_start(project_root, source_evidence):
    root = project_root
    digest = complete_documentation(root, SOURCE, "upstream")
    make_source_evidence_outdated(root, digest, source_evidence)
    dependent_digest = dependent_plan(root, strict=True)
    source = named_path(root, SOURCE)
    dependent = named_path(root, DEPENDENT)
    source_bytes = snapshot(source)
    status_path = source / "waves/1/status.json"
    assert json.loads((dependent / "dag.json").read_bytes())["require_current_prerequisites"] is True
    initial = snapshot(dependent)
    blocked = external_summary(root, digest, strict=True, historical="accepted", evidence="not_current")
    assert blocked["run_status"] == "blocked"
    assert blocked["next_wave"] is None
    assert "requires current evidence" in blocked["wave_states"][0]["reason"]
    for script, args in [(INITIATE, ("--wave", "1")), (STATUS, ("--wave", "1", "--status", "active"))]:
        diagnostic = failure(root, script, DEPENDENT, *args)
        assert SOURCE in diagnostic
        assert "requires current evidence" in diagnostic
    assert snapshot(dependent) == initial
    assert snapshot(source) == source_bytes

    record_tests(root, SOURCE)
    record_review(root, SOURCE, iteration=2)
    success(root, BUILD, SOURCE)
    assert success(root, VERIFY, SOURCE, "--wave", "1")["verdict"] == "COMPLETE"
    refreshed = snapshot(source)
    ready = external_summary(root, digest, strict=True, historical="accepted", evidence="current")
    assert ready["run_status"] == "ready"
    assert ready["next_wave"] == 1
    assert ready["digest"] == dependent_digest
    success(root, INITIATE, DEPENDENT, "--wave", "1")
    transition(root, DEPENDENT, "active")
    assert "Current evidence verified." in handoff_text(root)
    assert snapshot(source) == refreshed
    assert status_path.read_bytes() == source_bytes[status_path.relative_to(source)]


def test_strict_policy_is_covered_by_plan_approval(project_root):
    root = project_root
    complete_documentation(root, SOURCE, "upstream")
    dependent_plan(root, strict=True)
    dependent = named_path(root, DEPENDENT)
    dag = dependent / "dag.json"
    changed = json.loads(dag.read_bytes())
    changed.pop("require_current_prerequisites")
    dag.write_text(json.dumps(changed))
    before = snapshot(dependent)

    for script, args in [
        (PLAN, ()),
        (INITIATE, ("--wave", "1")),
        (STATUS, ("--wave", "1", "--status", "active")),
    ]:
        assert "approv" in failure(root, script, DEPENDENT, *args).lower()
    assert snapshot(dependent) == before


def test_current_evidence_never_substitutes_for_historical_completion(project_root):
    root = project_root
    digest = complete_documentation(root, SOURCE, "upstream")
    dependent_plan(root)
    status = named_path(root, SOURCE) / "waves/1/status.json"
    running = json.loads(status.read_bytes())
    running["status"] = "active"
    running["completed_at"] = None
    running.pop("provenance_verified")
    status.write_text(json.dumps(running))
    assert success(root, VERIFY, SOURCE, "--wave", "1")["verdict"] == "COMPLETE"
    source_bytes = snapshot(named_path(root, SOURCE))
    dependent_bytes = snapshot(named_path(root, DEPENDENT))

    blocked = external_summary(root, digest, strict=False, historical="invalid", evidence="not_checked")
    assert blocked["run_status"] == "blocked"
    assert blocked["next_wave"] is None
    for script, args in [(INITIATE, ("--wave", "1")), (STATUS, ("--wave", "1", "--status", "active"))]:
        assert SOURCE in failure(root, script, DEPENDENT, *args)
    assert snapshot(named_path(root, SOURCE)) == source_bytes
    assert snapshot(named_path(root, DEPENDENT)) == dependent_bytes


def test_strict_verifies_only_the_pinned_source_wave(project_root):
    root = project_root
    approved_pair(root, "upstream")
    approved_pair(root, "followup", dependencies=["design-upstream"])
    success(
        root, PLAN, SOURCE, "--spec", "upstream", "--design", "design-upstream",
        "--spec", "followup", "--design", "design-followup",
        "--deliverable", f"design-upstream={SOURCE_DOC}",
    )
    digest = success(root, "dag-planner/scripts/validate-dag.py", SOURCE)["digest"]
    approve(root, SOURCE, digest)
    transition(root, SOURCE, "active")
    write_artifact(root, SOURCE_DOC, "# Upstream\n")
    write_evidence(root, SOURCE, digest, SOURCE_DOC)
    success(root, BUILD, SOURCE)
    transition(root, SOURCE, "complete")
    assert "INCOMPLETE" in failure(root, VERIFY, SOURCE)
    dependent_plan(root, strict=True)
    historical = snapshot(named_path(root, SOURCE))

    resumed = external_summary(root, digest, strict=True, historical="accepted", evidence="current")
    assert resumed["next_wave"] == 1
    assert resumed["run_status"] == "ready"
    success(root, INITIATE, DEPENDENT, "--wave", "1")
    transition(root, DEPENDENT, "active")
    assert snapshot(named_path(root, SOURCE)) == historical


def test_strict_start_rechecks_source_after_handoff(project_root):
    root = project_root
    digest = complete_documentation(root, SOURCE, "upstream")
    dependent_plan(root, strict=True)
    transition(root, DEPENDENT, "pending")
    success(root, INITIATE, DEPENDENT, "--wave", "1")
    assert "Current evidence verified." in handoff_text(root)
    make_source_evidence_outdated(root, digest, "stale")
    before = snapshot(named_path(root, DEPENDENT))

    blocked = external_summary(root, digest, strict=True, historical="accepted", evidence="not_current")
    assert blocked["next_wave"] is None
    for script, args in [(INITIATE, ("--wave", "1")), (STATUS, ("--wave", "1", "--status", "active"))]:
        assert "requires current evidence" in failure(root, script, DEPENDENT, *args)
    assert snapshot(named_path(root, DEPENDENT)) == before
