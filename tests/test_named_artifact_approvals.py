"""Content-bound specification and design approvals through the named CLI."""

import hashlib
import json
import shutil

import pytest

from tests.test_named_runs import (
    APPROVE, INITIATE, PLAN, REVIEW_ARTIFACT, STATUS, VALIDATE,
    approve, approved_pair, failure, named_path, plan, snapshot, success, transition,
    write_architect_dag_review, write_artifact_review,
)

RUN = "artifact-approval"
SELECT = ("--spec", "guide", "--design", "design-guide")


def review_artifact(root, kind, artifact_id):
    return success(root, REVIEW_ARTIFACT, RUN, "--kind", kind, "--artifact-id", artifact_id)


def reviews_for_pair(root):
    reviews = [
        review_artifact(root, "spec", "guide"),
        review_artifact(root, "design", "design-guide"),
    ]
    for review in reviews:
        for role in review["review_paths"]:
            write_artifact_review(root, review, role)
    return reviews


def test_review_survives_status_promotion_and_all_roles_are_bound(project_root):
    root = project_root
    approved_pair(root, "guide")
    artifacts = {
        "spec": root / "specs/guide.md",
        "design": root / "design/design-guide.md",
    }
    for kind, path in artifacts.items():
        status = "draft" if kind == "spec" else "in-review"
        path.write_text(path.read_text().replace("status: approved", f"status: {status}", 1))
    reviews = reviews_for_pair(root)
    assert not (named_path(root, RUN) / "dag.json").exists()
    assert set(reviews[0]["review_paths"]) == {"adversarial-reviewer"}
    assert set(reviews[1]["review_paths"]) == {"adversarial-pe", "adversarial-architect"}
    for review in reviews:
        path = artifacts[review["artifact_kind"]]
        status = "draft" if review["artifact_kind"] == "spec" else "in-review"
        path.write_text(path.read_text().replace(f"status: {status}", "status: approved", 1))
        assert review_artifact(root, review["artifact_kind"], review["artifact_id"]) == review

    digest = success(root, PLAN, RUN, *SELECT, seed_approvals=False)["digest"]
    approve(root, RUN, digest)
    success(root, INITIATE, RUN, "--wave", "1")
    transition(root, RUN, "active")

    dag = json.loads((named_path(root, RUN) / "dag.json").read_bytes())
    assert dag["artifact_approval_protocol"] == 1
    for review in reviews:
        saved = dag["artifact_approval_reviews"][review["artifact_kind"]][review["artifact_id"]]
        assert saved == {
            role: {"path": path, "sha256": hashlib.sha256((root / path).read_bytes()).hexdigest()}
            for role, path in review["review_paths"].items()
        }


@pytest.mark.parametrize("defect", ["missing", "stale-spec", "stale-design", "rejecting", "malformed"])
def test_artifact_review_gate_identifies_failure_without_saving_plan(project_root, defect):
    root = project_root
    approved_pair(root, "guide")
    spec, design = reviews_for_pair(root)
    selection = SELECT
    kind, artifact_id, role = "design", "design-guide", "adversarial-pe"
    if defect == "missing":
        (root / design["review_paths"][role]).unlink()
        expected = "missing"
    elif defect == "stale-spec":
        path = root / "specs/guide.md"
        path.write_text(path.read_text().replace("Complete guide", "Complete the revised guide"))
        kind, artifact_id, role, expected = "spec", "guide", "adversarial-reviewer", "stale"
    elif defect == "stale-design":
        approved_pair(root, "base")
        selection += ("--spec", "base", "--design", "design-base")
        for kind, artifact_id in (("spec", "base"), ("design", "design-base")):
            review = review_artifact(root, kind, artifact_id)
            for reviewer in review["review_paths"]:
                write_artifact_review(root, review, reviewer)
        path = root / "design/design-guide.md"
        path.write_text(path.read_text().replace("depends_on: []", "depends_on: [design-base]"))
        kind, artifact_id = "design", "design-guide"
        expected = "stale"
    elif defect == "rejecting":
        write_artifact_review(root, design, role, verdict="NEEDS_CHANGES", notes='The word "APPROVED" is quoted.\n')
        expected = "structured"
    else:
        write_artifact_review(root, design, role, fields={"artifact_digest": spec["artifact_digest"]})
        expected = "mismatch"
    diagnostic = failure(root, PLAN, RUN, *selection)
    assert kind in diagnostic and artifact_id in diagnostic and role in diagnostic
    assert expected in diagnostic.lower()
    assert not (named_path(root, RUN) / "dag.json").exists()


@pytest.mark.parametrize("sealed", [False, True], ids=["draft", "sealed"])
def test_changed_approval_report_bytes_invalidate_saved_binding(project_root, sealed):
    root = project_root
    approved_pair(root, "guide")
    _, design = reviews_for_pair(root)
    digest = success(root, PLAN, RUN, *SELECT, seed_approvals=False)["digest"]
    if sealed:
        approve(root, RUN, digest)
    else:
        write_architect_dag_review(root, RUN, digest)
    path = root / design["review_paths"]["adversarial-architect"]
    path.write_bytes(path.read_bytes() + b"\nFollow-up note.\n")
    before = snapshot(named_path(root, RUN))

    script, args = (STATUS, ("--wave", "1", "--status", "active")) if sealed else (
        APPROVE, ("--expected-digest", digest),
    )
    diagnostic = failure(root, script, RUN, *args)
    assert "design-guide" in diagnostic and "adversarial-architect" in diagnostic
    assert "binding mismatch" in diagnostic
    assert snapshot(named_path(root, RUN)) == before


def test_historical_architect_bound_seal_preserves_digest_and_saved_evidence(project_root):
    root = project_root
    approved_pair(root, "guide")
    plan(root, RUN, "guide")
    state = named_path(root, RUN)
    path = state / "dag.json"
    historical = json.loads(path.read_bytes())
    del historical["artifact_approval_protocol"]
    del historical["artifact_approval_reviews"]
    shutil.rmtree(state / "reviews/artifact-approvals")
    path.write_text(json.dumps(historical))
    digest = success(root, VALIDATE, RUN)["digest"]
    review = write_architect_dag_review(root, RUN, digest)
    historical.update(
        status="approved", approved_at="2026-12-20T00:00:00+00:00", approval_digest=digest,
        approval_review={
            "path": review.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(review.read_bytes()).hexdigest(),
        },
    )
    path.write_text(json.dumps(historical))
    before = snapshot(state)

    assert success(root, PLAN, RUN)["digest"] == digest
    assert success(root, PLAN, RUN, *SELECT, seed_approvals=False)["digest"] == digest
    assert success(root, APPROVE, RUN, "--expected-digest", digest)["digest"] == digest
    assert snapshot(state) == before
    success(root, INITIATE, RUN, "--wave", "1")
    transition(root, RUN, "active")
