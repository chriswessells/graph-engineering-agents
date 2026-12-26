"""Exercise named workflow runs through their production CLI entry points."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_build_provenance import create_spec
from tests.test_validate_dag import create_design_file

SKILLS = Path(__file__).parent.parent / "skills"
PLAN = "dag-planner/scripts/generate-dag.py"
VALIDATE = "dag-planner/scripts/validate-dag.py"
APPROVE = "dag-planner/scripts/approve-dag.py"
REVIEW_ARTIFACT = "dag-planner/scripts/review-artifact.py"
INITIATE = "wave-coordinator/scripts/generate-wave-initiation.py"
STATUS = "state-update/scripts/update-wave-status.py"
LOG = "state-update/scripts/append-review-log.py"
BUILD = "provenance-builder/scripts/build-provenance.py"
VERIFY = "provenance-builder/scripts/validate-provenance.py"
RECORD = "provenance-builder/scripts/record-evidence.py"
TEST_FILE = "tests/test_fixture.py"
IDENTITY_FIELDS = ("run_id", "wave", "dag_digest", "snapshot_id")


def command(root, script, run, *args):
    invocation = [sys.executable, str(SKILLS / script), "--project-root", str(root)]
    if run is not None:
        invocation.extend(("--run", run))
    return subprocess.run([*invocation, *args], capture_output=True, text=True)


def success(root, script, run, *args, seed_approvals=True):
    if seed_approvals and script == PLAN and run is not None:
        kinds = {"--spec": "spec", "--design": "design"}
        for option, artifact_id in zip(args, args[1:]):
            if option in kinds:
                review = success(root, REVIEW_ARTIFACT, run, "--kind", kinds[option],
                                 "--artifact-id", artifact_id)
                for role, path in review["review_paths"].items():
                    if not (root / path).exists():
                        write_artifact_review(root, review, role)
    result = command(root, script, run, *args)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


def failure(root, script, run, *args):
    result = command(root, script, run, *args)
    diagnostic = result.stdout + result.stderr
    assert result.returncode != 0, diagnostic
    assert "Traceback" not in diagnostic
    return diagnostic


def named_path(root, run):
    return root / ".state" / "runs" / run


def approved_pair(root, slug, *, dependencies=None):
    create_spec(root, slug, [f"Complete {slug}"])
    create_design_file(root, f"design-{slug}", depends_on=dependencies)


def plan(root, run, slug, *args):
    success(root, PLAN, run, "--spec", slug, "--design", f"design-{slug}", *args)
    return success(root, VALIDATE, run)["digest"]


def approve(root, run, digest):
    if run is not None:
        write_architect_dag_review(root, run, digest)
    return success(root, APPROVE, run, "--expected-digest", digest)


def transition(root, run, state):
    return success(root, STATUS, run, "--wave", "1", "--status", state)


def write_artifact(root, relative, contents):
    artifact = root / relative
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_text(contents)
    return artifact


def markdown_frontmatter(fields):
    return "---\n" + "".join(f"{key}: {value}\n" for key, value in fields.items()) + "---\n"


def write_artifact_review(root, review, role, *, verdict="APPROVED", fields=None, notes=""):
    identity = {key: review[key] for key in ("run_id", "artifact_kind", "artifact_id", "artifact_digest")}
    identity.update(review_role=role)
    identity.update(fields or {})
    return write_artifact(
        root, review["review_paths"][role],
        f"{markdown_frontmatter(identity)}\n## Review Verdict\n\n**Verdict:** {verdict}\n{notes}",
    )


def write_architect_dag_review(
    root, run, digest, *, fields=None, verdict="APPROVED", body=None,
):
    identity = {"review_role": "adversarial-architect", "run_id": run, "dag_digest": digest}
    identity.update(fields or {})
    if body is None:
        body = f"\n## Review Verdict\n\n**Verdict:** {verdict}\n"
    return write_artifact(
        named_path(root, run), f"reviews/dag-arch-{digest}.md",
        markdown_frontmatter(identity) + body,
    )


def write_wave_inputs(root, run, digest, files, test_file=TEST_FILE):
    state = named_path(root, run)
    identity = {"run_id": run, "wave": 1, "dag_digest": digest}
    paths = "".join(f"- `{path}`\n" for path in files)
    write_artifact(state, "waves/1/changelist.md", f"{markdown_frontmatter(identity)}\n## Files Modified\n{paths}")
    write_artifact(root, test_file, "def test_fixture():\n    assert True\n")
    return identity


def capture_evidence(root, run, test_file=TEST_FILE, *, role=None, iteration=None):
    args = ["--wave", "1", "capture", "--test-file", test_file]
    if role is not None:
        args.extend(("--review-role", role, "--review-iteration", str(iteration)))
    return success(root, RECORD, run, *args)


def stage_tests(root, capture, test_file=TEST_FILE, *, result="pass"):
    fields = {key: capture[key] for key in IDENTITY_FIELDS}
    report = f"tests/fixtures/quality-{capture['snapshot_id']}.json"
    write_artifact(root, report, json.dumps({**fields, "result": result, "test_files": [test_file]}))
    return report


def stage_review(root, capture, *, verdict="APPROVED"):
    fields = {key: capture[key] for key in (*IDENTITY_FIELDS, "review_role", "review_iteration")}
    report = f"tests/fixtures/review-{capture['snapshot_id']}.md"
    write_artifact(root, report, f"{markdown_frontmatter(fields)}\n## Review Verdict\n\n**Verdict:** {verdict}\n")
    return report


def record_tests(root, run, test_file=TEST_FILE, *, result="pass"):
    capture = capture_evidence(root, run, test_file)
    report = stage_tests(root, capture, test_file, result=result)
    return success(root, RECORD, run, "--wave", "1", "record-tests",
                   "--snapshot", capture["snapshot_id"], "--report", report)


def record_review(root, run, test_file=TEST_FILE, *, role="pe", iteration=1, verdict="APPROVED"):
    capture = capture_evidence(root, run, test_file, role=role, iteration=iteration)
    report = stage_review(root, capture, verdict=verdict)
    return success(root, RECORD, run, "--wave", "1", "record-review",
                   "--snapshot", capture["snapshot_id"], "--role", role, "--iteration", str(iteration),
                   "--report", report)


def write_evidence(root, run, digest, deliverable, test_file=TEST_FILE):
    write_wave_inputs(root, run, digest, [deliverable], test_file)
    record_tests(root, run, test_file)
    record_review(root, run, test_file)


def write_path_only_evidence(root, run, digest, deliverable, test_file=TEST_FILE):
    state = named_path(root, run)
    identity = write_wave_inputs(root, run, digest, [deliverable], test_file)
    write_artifact(
        state, "waves/1/test-results.json",
        json.dumps({**identity, "result": "pass", "test_files": [test_file]}),
    )
    write_artifact(
        state, "reviews/wave-1-pe-1.md",
        f"{markdown_frontmatter(identity)}\n## Review Verdict\n\n**Verdict:** APPROVED\n",
    )


def complete_documentation(root, run, slug):
    approved_pair(root, slug)
    deliverable = f"docs/{slug}.md"
    digest = plan(root, run, slug, "--deliverable", f"design-{slug}={deliverable}")
    approve(root, run, digest)
    success(root, INITIATE, run, "--wave", "1")
    transition(root, run, "active")
    write_artifact(root, deliverable, f"# {slug}\n")
    write_evidence(root, run, digest, deliverable)
    success(root, BUILD, run)
    assert success(root, VERIFY, run, "--wave", "1")["verdict"] == "COMPLETE"
    transition(root, run, "complete")
    return digest


def snapshot(path):
    return {item.relative_to(path): item.read_bytes() for item in path.rglob("*") if item.is_file()}


def test_named_doc_completion_and_resume_are_scoped(project_root):
    old_digest = complete_documentation(project_root, "old", "historical")
    old_state = named_path(project_root, "old")
    old_snapshot = snapshot(old_state)
    historical_provenance = json.loads((old_state / "provenance.json").read_bytes())
    assert historical_provenance["total_waves"] == 1
    legacy_evidence = write_artifact(project_root, ".state/waves/1/changelist.md", "historical legacy evidence")
    approved_pair(project_root, "guide")
    new_digest = plan(project_root, "new", "guide", "--deliverable", "design-guide=docs/guide.md")
    assert new_digest != old_digest
    draft = success(project_root, PLAN, "new")
    assert draft["next_wave"] is None
    assert draft["dag_status"] == "draft"
    assert draft["run_status"] == "awaiting_approval"
    assert draft["digest"] == new_digest
    approve(project_root, "new", new_digest)
    ready = success(project_root, PLAN, "new")
    assert ready["next_wave"] == 1
    assert ready["run_id"] == "new"
    assert ready["run_status"] == "ready"
    assert ready["wave_states"][0]["eligible"] is True
    success(project_root, INITIATE, "new", "--wave", "1")
    transition(project_root, "new", "active")
    success(
        project_root, LOG, "new", "--wave", "1", "--iteration", "1",
        "--agent", "adversarial-pe", "--severity", "medium", "--finding", "Current run finding",
    )
    new_state = named_path(project_root, "new")
    status = new_state / "waves/1/status.json"
    assert json.loads((new_state / "waves/1/review-log.jsonl").read_bytes())["run_id"] == "new"
    active_snapshot = snapshot(new_state)
    active = success(project_root, PLAN, "new", "--dry-run")
    assert active["next_wave"] is None
    assert active["run_status"] == "executing"
    assert active["dag_status"] == "approved"
    assert active["digest"] == new_digest
    assert active["wave_states"][0]["status"] == "active"
    assert active["wave_states"][0]["evidence"]["verdict"] == "INCOMPLETE"
    assert snapshot(new_state) == active_snapshot

    write_artifact(project_root, "docs/guide.md", "# Guide\n")
    write_evidence(project_root, "new", new_digest, "docs/guide.md")
    original_status = status.read_bytes()
    assert "provenance" in failure(project_root, STATUS, "new", "--wave", "1", "--status", "complete").lower()
    assert status.read_bytes() == original_status

    success(project_root, BUILD, "new")
    result = success(project_root, VERIFY, "new", "--wave", "1")
    assert result["verdict"] == "COMPLETE"
    provenance = json.loads((new_state / "provenance.json").read_bytes())
    assert [row["id"] for row in provenance["acceptance_criteria"]] == ["guide/AC-1"]
    assert provenance["acceptance_criteria"][0]["implementation"]["files"] == ["docs/guide.md"]
    tests = new_state / "waves/1/test-results.json"
    passing_tests = tests.read_bytes()
    failed_tests = json.loads(passing_tests)
    failed_tests["result"] = "fail"
    tests.write_text(json.dumps(failed_tests))
    failure(project_root, STATUS, "new", "--wave", "1", "--status", "complete")
    assert status.read_bytes() == original_status
    tests.write_bytes(passing_tests)
    transition(project_root, "new", "complete")
    completed_snapshot = snapshot(new_state)
    completed = success(project_root, PLAN, "new")
    assert completed["next_wave"] is None
    assert completed["run_status"] == "complete"
    assert completed["dag_status"] == "approved"
    assert completed["digest"] == new_digest
    assert completed["wave_states"][0]["status"] == "complete"
    assert completed["wave_states"][0]["evidence"]["verdict"] == "COMPLETE"
    assert json.loads(status.read_bytes())["provenance_verified"] is True
    assert snapshot(new_state) == completed_snapshot
    assert snapshot(old_state) == old_snapshot
    assert legacy_evidence.read_text() == "historical legacy evidence"


@pytest.mark.parametrize("evidence", ["changelist", "tests", "review", "provenance"])
@pytest.mark.parametrize("placement", ["copy", "symlink"])
def test_named_evidence_cannot_be_reused(project_root, evidence, placement):
    old_digest = complete_documentation(project_root, "old", "old")
    approved_pair(project_root, "new")
    digest = plan(project_root, "new", "new")
    approve(project_root, "new", digest)
    transition(project_root, "new", "active")
    paths = {
        "changelist": "waves/1/changelist.md",
        "tests": "waves/1/test-results.json",
        "review": "reviews/wave-1-pe-1.md",
        "provenance": "provenance.json",
    }
    relative = paths[evidence]
    source = named_path(project_root, "old") / relative
    destination = named_path(project_root, "new") / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if placement == "copy":
        destination.write_bytes(source.read_bytes())
    else:
        destination.symlink_to(source)
    script = VERIFY if evidence == "provenance" else BUILD
    diagnostic = failure(project_root, script, "new")
    assert destination.name in diagnostic
    assert "new" in diagnostic
    assert destination.read_bytes() == source.read_bytes()
    assert json.loads((named_path(project_root, "old") / "waves/1/status.json").read_bytes())["dag_digest"] == old_digest


@pytest.mark.parametrize("change_run_identity", [False, True], ids=["wrong-run", "wrong-digest"])
def test_approval_digest_and_status_cannot_be_replayed(project_root, change_run_identity):
    approved_pair(project_root, "feature")
    first = plan(project_root, "first", "feature")
    second = plan(project_root, "second", "feature")
    assert first != second
    dag = named_path(project_root, "second") / "dag.json"
    unsealed = dag.read_bytes()
    assert "digest" in failure(project_root, APPROVE, "second", "--expected-digest", first)
    assert dag.read_bytes() == unsealed
    approve(project_root, "first", first)
    approve(project_root, "second", second)
    transition(project_root, "first", "active")
    original = named_path(project_root, "first") / "waves/1/status.json"
    record = json.loads(original.read_bytes())
    if change_run_identity:
        record["run_id"] = "second"
    recorded = json.dumps(record)
    replay = write_artifact(named_path(project_root, "second"), "waves/1/status.json", recorded)
    for script, args in [(PLAN, ()), (INITIATE, ("--wave", "1")), (STATUS, ("--wave", "1", "--status", "active"))]:
        assert replay.name in failure(project_root, script, "second", *args)
    assert replay.read_text() == recorded


def test_external_completed_prerequisite_is_pinned_and_excluded_from_local_provenance(project_root):
    approved_pair(project_root, "source")
    digest = plan(
        project_root, "source-run", "source", "--deliverable", "design-source=docs/source.md",
    )
    approve(project_root, "source-run", digest)
    transition(project_root, "source-run", "active")
    approved_pair(project_root, "dependent", dependencies=["design-source"])
    local_digest = plan(
        project_root, "local", "dependent", "--requires", "source-run:1",
        "--deliverable", "design-dependent=docs/dependent.md",
    )
    approve(project_root, "local", local_digest)
    local = named_path(project_root, "local")
    initial = snapshot(local)
    blocked = success(project_root, PLAN, "local")
    assert blocked["next_wave"] is None
    assert blocked["run_status"] == "blocked"
    assert blocked["wave_states"][0]["status"] == "pending"
    assert blocked["wave_states"][0]["eligible"] is False
    for script, args in [(INITIATE, ("--wave", "1")), (STATUS, ("--wave", "1", "--status", "active"))]:
        assert "source-run" in failure(project_root, script, "local", *args)
    assert snapshot(local) == initial

    write_artifact(project_root, "docs/source.md", "# Source\n")
    write_evidence(project_root, "source-run", digest, "docs/source.md")
    success(project_root, BUILD, "source-run")
    transition(project_root, "source-run", "complete")
    assert success(project_root, PLAN, "local")["next_wave"] == 1
    success(project_root, INITIATE, "local", "--wave", "1")
    status = local / "waves/1/status.json"
    handoff = local / "waves/1/initiation.md"
    old_handoff = handoff.read_bytes()
    handoff_sections = handoff.read_text()
    assert "### Same-run Wave Dependencies\nNone." in handoff_sections
    external_section = handoff_sections.split("### External Prerequisites\n", 1)[1].split("\n### ", 1)[0]
    assert "`source-run:1`" in external_section
    assert f"`{digest}`" in external_section
    assert "this wave has no dependencies" not in handoff_sections
    source_status = named_path(project_root, "source-run") / "waves/1/status.json"
    original = source_status.read_bytes()
    forged = json.loads(original)
    forged.pop("provenance_verified")
    source_status.write_text(json.dumps(forged))
    assert "source-run" in failure(project_root, STATUS, "local", "--wave", "1", "--status", "active")
    assert handoff.read_bytes() == old_handoff
    assert not status.exists()
    source_status.write_bytes(original)
    transition(project_root, "local", "active")
    success(project_root, BUILD, "local")

    provenance = json.loads((local / "provenance.json").read_bytes())
    assert provenance["external_dependencies"] == [
        {"run_id": "source-run", "wave": 1, "dag_digest": digest},
    ]
    assert [row["id"] for row in provenance["acceptance_criteria"]] == ["dependent/AC-1"]


@pytest.mark.parametrize("location", ["missing", "outside"])
def test_declared_doc_deliverable_must_exist_inside_checkout(project_root, location):
    approved_pair(project_root, "guide")
    path = "docs/guide.md"
    digest = plan(project_root, "docs", "guide", "--deliverable", f"design-guide={path}")
    approve(project_root, "docs", digest)
    transition(project_root, "docs", "active")
    if location == "outside":
        outside = project_root.parent / f"{project_root.name}-outside.md"
        outside.write_text("Outside checkout")
        (project_root / "docs" / "guide.md").symlink_to(outside)
    write_path_only_evidence(project_root, "docs", digest, path)
    assert path in failure(project_root, RECORD, "docs", "--wave", "1", "capture", "--test-file", TEST_FILE)
    build = command(project_root, BUILD, "docs")
    data = build.stdout + build.stderr
    if build.returncode == 0:
        data = failure(project_root, VERIFY, "docs", "--wave", "1")
    assert path in data
    status = named_path(project_root, "docs") / "waves/1/status.json"
    start_state = status.read_bytes()
    failure(project_root, STATUS, "docs", "--wave", "1", "--status", "complete")
    assert status.read_bytes() == start_state


@pytest.mark.parametrize("bad_run", ["../escape", "UPPER", "does-not-exist"])
def test_invalid_or_unknown_run_does_not_write(project_root, bad_run):
    before = snapshot(project_root)
    assert bad_run in failure(project_root, PLAN, bad_run)
    assert snapshot(project_root) == before


def test_named_approval_and_legacy_overrides_protect_canonical_paths(project_root):
    approved_pair(project_root, "guide")
    digest = plan(project_root, "docs", "guide")
    state = named_path(project_root, "docs")
    draft = snapshot(state)
    assert "approv" in failure(project_root, BUILD, "docs").lower()
    assert "approv" in failure(project_root, STATUS, "docs", "--wave", "1", "--status", "active").lower()
    assert snapshot(state) == draft
    failure(project_root, PLAN, "docs", "--output", str(project_root / "candidate.json"))
    failure(project_root, VALIDATE, "docs", "--dag-file", str(state / "dag.json"))
    failure(project_root, VERIFY, "docs", "--provenance-file", str(state / "provenance.json"))
    failure(project_root, VALIDATE, None, "--dag-file", str(state / "dag.json"))
    success(project_root, PLAN, None)
    for script, filename in [(PLAN, "dag.json"), (BUILD, "provenance.json")]:
        ordinary = project_root / ".state" / f"candidate-{filename}"
        success(project_root, script, None, "--output", str(ordinary))
        assert ordinary.is_file()
        variant = project_root / ".STATE" / "RUNS" / "docs" / filename
        alias = project_root / f"alias-{filename}"
        alias.symlink_to(variant)
        failure(project_root, script, None, "--output", str(variant))
        failure(project_root, script, None, "--output", str(alias))
    assert snapshot(state) == draft
    approve(project_root, "docs", digest)
    updated = json.loads((state / "dag.json").read_bytes())
    updated.pop("approval_digest")
    (state / "dag.json").write_text(json.dumps(updated))
    stale = snapshot(state)
    for script in [VALIDATE, PLAN, BUILD]:
        assert "approv" in failure(project_root, script, "docs").lower()
    assert snapshot(state) == stale


def test_named_invalid_selection_keeps_existing_plan(project_root):
    approved_pair(project_root, "guide")
    approved_pair(project_root, "unrelated")
    plan(project_root, "docs", "guide")
    state = named_path(project_root, "docs")
    draft = snapshot(state)
    for flags in [
        ("--spec", "guide"),
        ("--spec", "guide", "--design", "design-unrelated"),
        ("--spec", "guide", "--spec", "guide", "--design", "design-guide"),
        ("--spec", "missing", "--design", "design-guide"),
    ]:
        failure(project_root, PLAN, "docs", *flags)
    assert snapshot(state) == draft


def test_resume_uses_authoritative_progress_and_reports_next_internal_wave(project_root):
    approved_pair(project_root, "first-doc")
    approved_pair(project_root, "next-doc", dependencies=["design-first-doc"])
    success(
        project_root, PLAN, "two-waves",
        "--spec", "first-doc", "--design", "design-first-doc",
        "--spec", "next-doc", "--design", "design-next-doc",
        "--deliverable", "design-first-doc=docs/first.md",
    )
    digest = success(project_root, VALIDATE, "two-waves")["digest"]
    approve(project_root, "two-waves", digest)
    transition(project_root, "two-waves", "active")
    active = success(project_root, PLAN, "two-waves")
    assert [wave["status"] for wave in active["wave_states"]] == ["active", "pending"]
    assert active["next_wave"] is None
    write_artifact(project_root, "docs/first.md", "# First\n")
    write_evidence(project_root, "two-waves", digest, "docs/first.md")
    success(project_root, BUILD, "two-waves")
    assert success(project_root, VERIFY, "two-waves", "--wave", "1")["verdict"] == "COMPLETE"
    assert "INCOMPLETE" in failure(project_root, VERIFY, "two-waves")
    transition(project_root, "two-waves", "complete")
    resumed = success(project_root, PLAN, "two-waves")
    assert [wave["status"] for wave in resumed["wave_states"]] == ["complete", "pending"]
    assert resumed["next_wave"] == 2
    assert resumed["run_status"] == "ready"


def test_external_wait_requires_acknowledgement_and_current_initiation(project_root):
    run = "external-wait"
    approved_pair(project_root, "guide")
    digest = plan(project_root, run, "guide")
    approve(project_root, run, digest)
    transition(project_root, run, "active")
    description = "Await sign-in by the account holder"
    success(
        project_root, STATUS, run, "--wave", "1", "--status", "blocked",
        "--blocker-type", "external-wait", "--blocker", description,
    )

    state = named_path(project_root, run)
    status = state / "waves/1/status.json"
    blocked = status.read_bytes()
    record = json.loads(blocked)["blockers"][-1]
    assert record["type"] == "external-wait"
    assert record["description"] == description
    assert record["blocked_at"]
    assert record["resolved_at"] is None

    resumed = success(project_root, PLAN, run)
    assert resumed["next_wave"] is None
    assert resumed["run_status"] == "blocked"
    wave = resumed["wave_states"][0]
    assert wave["status"] == "blocked"
    assert wave["eligible"] is False
    assert wave["reason"] == f"External wait: {description}"

    activate = ("--wave", "1", "--status", "active")
    diagnostic = failure(project_root, STATUS, run, *activate)
    assert description in diagnostic
    assert "--resolve-blocker" in diagnostic
    assert status.read_bytes() == blocked

    success(project_root, INITIATE, run, "--wave", "1")
    initiation = state / "waves/1/initiation.md"
    initiation.write_text(initiation.read_text().replace(digest, "0" * 64, 1))
    assert "generate-wave-initiation.py" in failure(
        project_root, STATUS, run, *activate, "--resolve-blocker",
    )
    assert status.read_bytes() == blocked

    success(project_root, INITIATE, run, "--wave", "1")
    result = success(project_root, STATUS, run, *activate, "--resolve-blocker")
    active = json.loads(status.read_bytes())
    assert active["status"] == "active"
    assert active["blockers"][-1] == {**record, "resolved_at": result["timestamp"]}
    resumed = success(project_root, PLAN, run)
    assert resumed["run_status"] == "executing"
    assert resumed["wave_states"][0]["reason"] is None


def test_external_wait_keeps_an_independent_wave_eligible(project_root):
    run = "independent-waves"
    approved_pair(project_root, "first-doc")
    approved_pair(project_root, "second-doc")
    success(
        project_root, PLAN, run,
        "--spec", "first-doc", "--design", "design-first-doc",
        "--spec", "second-doc", "--design", "design-second-doc",
    )
    dag_path = named_path(project_root, run) / "dag.json"
    dag = json.loads(dag_path.read_bytes())
    # The planner groups independent designs together. Split the draft before
    # sealing it to exercise two independent entries in the resume queue.
    first, second = dag["waves"][0]["designs"]
    wave = {**dag["waves"][0], "parallelizable": False}
    dag["waves"] = [
        {**wave, "designs": [first]},
        {
            **wave,
            "id": "wave-2",
            "designs": [second],
            "initiation_file": f".state/runs/{run}/waves/2/initiation.md",
        },
    ]
    dag_path.write_text(json.dumps(dag))
    digest = success(project_root, VALIDATE, run)["digest"]
    approve(project_root, run, digest)
    transition(project_root, run, "active")
    success(
        project_root, STATUS, run, "--wave", "1", "--status", "blocked",
        "--blocker-type", "external-wait", "--blocker", "Await outside action",
    )

    resumed = success(project_root, PLAN, run)
    assert resumed["run_status"] == "ready"
    assert resumed["next_wave"] == 2
    first_wave, second_wave = resumed["wave_states"]
    assert first_wave["status"] == "blocked"
    assert first_wave["eligible"] is False
    assert second_wave["status"] == "pending"
    assert second_wave["eligible"] is True


def test_untyped_named_blocker_remains_retryable(project_root):
    run = "retryable"
    approved_pair(project_root, "guide")
    approve(project_root, run, plan(project_root, run, "guide"))
    transition(project_root, run, "active")
    success(
        project_root, STATUS, run, "--wave", "1", "--status", "blocked",
        "--blocker", "Retry temporary failure",
    )
    status = named_path(project_root, run) / "waves/1/status.json"
    blocked = status.read_bytes()
    record = json.loads(blocked)["blockers"][-1]
    assert "type" not in record
    assert record["resolved_at"] is None

    resumed = success(project_root, PLAN, run)
    assert resumed["run_status"] == "ready"
    assert resumed["next_wave"] == 1
    assert resumed["wave_states"][0]["eligible"] is True
    failure(project_root, STATUS, run, "--wave", "1", "--status", "active", "--resolve-blocker")
    assert status.read_bytes() == blocked

    transition(project_root, run, "active")
    retried = json.loads(status.read_bytes())
    assert retried["status"] == "active"
    assert retried["blockers"][-1]["resolved_at"]


@pytest.mark.parametrize("description", [(), ("--blocker", " \t ")], ids=["missing", "blank"])
def test_external_wait_requires_a_nonblank_description(project_root, description):
    run = "external-wait"
    approved_pair(project_root, "guide")
    approve(project_root, run, plan(project_root, run, "guide"))
    transition(project_root, run, "active")
    status = named_path(project_root, run) / "waves/1/status.json"
    active = status.read_bytes()
    assert "--blocker" in failure(
        project_root, STATUS, run, "--wave", "1", "--status", "blocked",
        "--blocker-type", "external-wait", *description,
    )
    assert status.read_bytes() == active


def test_pending_wave_can_adopt_reapproved_plan(project_root):
    approved_pair(project_root, "guide")
    original_digest = plan(project_root, "docs", "guide")
    approve(project_root, "docs", original_digest)
    success(project_root, INITIATE, "docs", "--wave", "1")
    transition(project_root, "docs", "pending")
    state = named_path(project_root, "docs")
    status = state / "waves/1/status.json"
    initiation = state / "waves/1/initiation.md"
    pending = status.read_bytes()
    old_handoff = initiation.read_bytes()

    fresh_digest = plan(project_root, "docs", "guide", "--deliverable", "design-guide=docs/guide.md")
    assert fresh_digest != original_digest
    approve(project_root, "docs", fresh_digest)
    resume = success(project_root, PLAN, "docs")
    assert resume["digest"] == fresh_digest
    wave = resume["wave_states"][0]
    assert wave["status"] == "pending"
    assert "generate-wave-initiation.py" in wave["reason"]
    assert "generate-wave-initiation.py" in failure(
        project_root, STATUS, "docs", "--wave", "1", "--status", "active",
    )
    assert status.read_bytes() == pending
    assert initiation.read_bytes() == old_handoff
    success(project_root, INITIATE, "docs", "--wave", "1")
    assert success(project_root, PLAN, "docs")["next_wave"] == 1
    transition(project_root, "docs", "active")
    fresh = json.loads(status.read_bytes())
    assert fresh["status"] == "active"
    assert fresh["dag_digest"] == fresh_digest


@pytest.mark.parametrize(
    ("opener", "closer"),
    [
        pytest.param("```shell", "```", id="fenced-example"),
        pytest.param("<!--", "-->", id="html-comment"),
        pytest.param("<pre>", "</pre>", id="html-preformatted"),
    ],
)
def test_hidden_examples_do_not_change_named_acceptance_census(project_root, opener, closer):
    approved_pair(project_root, "guide")
    spec = project_root / "specs/guide.md"
    spec.write_text(
        spec.read_text().replace("acceptance_criteria_count: 1", "acceptance_criteria_count: 2")
        + f"\n{opener}\n- [ ] AC-999: Example checklist text\n## Old heading\n{closer}\n"
        "\n- [ ] AC-2: Check the second real criterion\n"
    )
    digest = plan(project_root, "docs", "guide", "--deliverable", "design-guide=docs/guide.md")
    approve(project_root, "docs", digest)
    transition(project_root, "docs", "active")
    write_artifact(project_root, "docs/guide.md", "# Guide\n")
    write_evidence(project_root, "docs", digest, "docs/guide.md")
    success(project_root, BUILD, "docs")
    state = named_path(project_root, "docs")
    provenance_path = state / "provenance.json"
    provenance = json.loads(provenance_path.read_bytes())
    assert [entry["id"] for entry in provenance["acceptance_criteria"]] == ["guide/AC-1", "guide/AC-2"]

    recorded = provenance_path.read_bytes()
    provenance["acceptance_criteria"].pop()
    provenance_path.write_text(json.dumps(provenance))
    assert "guide/AC-2" in failure(project_root, VERIFY, "docs", "--wave", "1")
    status = state / "waves/1/status.json"
    active = status.read_bytes()
    assert "guide/AC-2" in failure(project_root, STATUS, "docs", "--wave", "1", "--status", "complete")
    assert status.read_bytes() == active
    provenance_path.write_bytes(recorded)
    assert success(project_root, VERIFY, "docs", "--wave", "1")["verdict"] == "COMPLETE"
    transition(project_root, "docs", "complete")


def test_named_review_findings_require_a_started_wave(project_root):
    approved_pair(project_root, "guide")
    digest = plan(project_root, "docs", "guide")
    approve(project_root, "docs", digest)
    log = named_path(project_root, "docs") / "waves/1/review-log.jsonl"
    args = (
        "--wave", "1", "--iteration", "1", "--agent", "adversarial-pe",
        "--severity", "medium", "--finding", "Current run finding",
    )
    failure(project_root, LOG, "docs", *args)
    transition(project_root, "docs", "pending")
    failure(project_root, LOG, "docs", *args)
    assert not log.exists()
    transition(project_root, "docs", "active")
    success(project_root, LOG, "docs", *args)
    record = json.loads(log.read_text())
    assert (record["run_id"], record["wave"], record["dag_digest"]) == ("docs", 1, digest)


@pytest.mark.parametrize("relative", [".state/waves", "docs/reviews"])
def test_legacy_provenance_rejects_named_evidence_alias(project_root, relative):
    complete_documentation(project_root, "historical", "guide")
    success(project_root, PLAN, None)
    named_state = named_path(project_root, "historical")
    original = snapshot(named_state)
    alias = project_root / relative
    for child in alias.iterdir():
        child.rmdir()
    alias.rmdir()
    alias.symlink_to(named_state / alias.name, target_is_directory=True)

    assert alias.name in failure(project_root, BUILD, None, "--dry-run")
    assert not (project_root / ".state/provenance.json").exists()
    assert snapshot(named_state) == original
    assert alias.is_symlink()


@pytest.mark.parametrize("defect", ["missing", "malformed", "foreign-digest", "stale-evidence"])
def test_terminal_run_is_incomplete_without_valid_current_provenance(project_root, defect):
    digest = complete_documentation(project_root, "docs", "guide")
    state = named_path(project_root, "docs")
    report = state / "provenance.json"
    if defect == "missing":
        report.unlink()
    elif defect == "malformed":
        report.write_text("{")
    elif defect == "foreign-digest":
        provenance = json.loads(report.read_bytes())
        provenance["dag_digest"] = "0" * 64
        report.write_text(json.dumps(provenance))
    else:
        quality = state / "waves/1/test-results.json"
        tests = json.loads(quality.read_bytes())
        tests["result"] = "fail"
        quality.write_text(json.dumps(tests))
    before_resume = snapshot(state)

    resumed = success(project_root, PLAN, "docs")

    assert resumed["run_status"] == "incomplete"
    assert resumed["dag_status"] == "approved"
    assert resumed["digest"] == digest
    assert resumed["next_wave"] is None
    assert resumed["wave_states"][0]["status"] == "complete"
    assert resumed["wave_states"][0]["evidence"]["verdict"] == (
        "INCOMPLETE" if defect == "stale-evidence" else "COMPLETE"
    )
    status = json.loads((state / "waves/1/status.json").read_bytes())
    assert status["provenance_verified"] is True
    assert snapshot(state) == before_resume


def test_legacy_plan_and_handoff_keep_existing_output(project_root):
    approved_pair(project_root, "guide")

    draft = success(project_root, PLAN, None, "--dry-run")
    assert draft["status"] == "draft"
    assert "run_status" not in draft
    success(project_root, PLAN, None)
    digest = success(project_root, VALIDATE, None)["digest"]
    approve(project_root, None, digest)
    success(project_root, INITIATE, None, "--wave", "1")

    handoff = (project_root / ".state/waves/1/initiation.md").read_text()
    assert "### Dependencies from Prior Waves\nNone — this wave has no dependencies." in handoff
    assert "### External Prerequisites" not in handoff
    assert not (project_root / ".state/runs").exists()
