"""CLI regression tests for criterion-specific named evidence."""

import json

import pytest

from tests.test_build_provenance import create_spec
from tests.test_named_runs import (
    APPROVE,
    BUILD,
    PLAN,
    RECORD,
    STATUS,
    TEST_FILE,
    VALIDATE,
    VERIFY,
    approve,
    complete_documentation,
    failure,
    markdown_frontmatter,
    named_path,
    plan,
    record_review,
    record_tests,
    snapshot,
    success,
    transition,
    write_artifact,
    write_wave_inputs,
)
from tests.test_validate_dag import create_design_file

RUN = "evidence-run"
SPEC = "mixed"
DOC = "docs/result.md"
OBSERVATION = "evidence/before-after.md"
TYPED_TEST = "tests/test_protocol.py"
FALLBACK_TEST = "tests/test_fallback.py"
REQUIREMENTS = {
    "AC-1": {
        "protocol": {"type": "test", "path": TYPED_TEST},
        "fallback": {"type": "test", "path": FALLBACK_TEST},
    },
    "AC-2": {"before-after": {"type": "observation", "path": OBSERVATION}},
}
ITEM_FIELDS = (
    "run_id", "wave", "dag_digest", "criterion_id", "item_id",
    "evidence_type", "artifact_path", "attempt", "snapshot_id",
)


def declared_spec(root, declaration):
    create_spec(root, SPEC, ["Test protocol", "Observe trials", "Shared evidence only"])
    create_design_file(root, f"design-{SPEC}")
    spec = root / f"specs/{SPEC}.md"
    body = spec.read_text()
    spec.write_text(body.replace("\n---\n", f"\nevidence_requirements: {declaration}\n---\n", 1))
    return spec


def start(root, *, run=RUN, base=True):
    declared_spec(root, json.dumps(REQUIREMENTS))
    digest = plan(root, run, SPEC, "--deliverable", f"design-{SPEC}={DOC}")
    approve(root, run, digest)
    transition(root, run, "active")
    write_artifact(root, DOC, "# Base implementation\n")
    write_artifact(root, TYPED_TEST, "def test_protocol():\n    assert True\n")
    write_artifact(root, FALLBACK_TEST, "def test_fallback():\n    assert True\n")
    write_artifact(
        root, OBSERVATION,
        "# Before and after\n\nTrial 2 was incomplete. The model deviated from the requested procedure.\n",
    )
    write_wave_inputs(root, run, digest, [DOC])
    if base:
        record_tests(root, run)
        record_review(root, run)
    return digest


def selectors(operation, criterion, item, attempt):
    return ("--wave", "1", operation, "--criterion", f"{SPEC}/{criterion}",
            "--item", item, "--attempt", str(attempt))


def capture(root, criterion, item, attempt=1, *, role=None, run=RUN):
    args = selectors("capture-item", criterion, item, attempt)
    if role:
        args += ("--review-role", role)
    return success(root, RECORD, run, *args)


def stage(root, item_capture, *, outcome=None):
    fields = {key: item_capture[key] for key in ITEM_FIELDS}
    base = f"reports/{item_capture['snapshot_id']}"
    if fields["evidence_type"] == "test":
        report = f"{base}.json"
        write_artifact(root, report, json.dumps({**fields, "result": outcome or "pass"}))
    else:
        report = f"{base}.md"
        fields["review_role"] = item_capture["review_role"]
        write_artifact(
            root, report,
            f"{markdown_frontmatter(fields)}\n## Review Verdict\n\n"
            f"**Verdict:** {outcome or 'APPROVED'}\n\nThe review considered the incomplete trial.\n",
        )
    return report


def registration(item_capture, report, *, criterion=None, item=None, attempt=None):
    return (
        *selectors("record-item", criterion or item_capture["criterion_id"].split("/")[1],
                   item or item_capture["item_id"], attempt or item_capture["attempt"]),
        "--snapshot", item_capture["snapshot_id"], "--report", report,
    )


def record(root, criterion, item, attempt=1, *, role=None, outcome=None):
    item_capture = capture(root, criterion, item, attempt, role=role)
    report = stage(root, item_capture, outcome=outcome)
    return success(root, RECORD, RUN, *registration(item_capture, report))


def satisfy(root):
    record(root, "AC-1", "protocol")
    record(root, "AC-1", "fallback")
    record(root, "AC-2", "before-after", role="pe")
    success(root, BUILD, RUN)


def evidence_dir(root, criterion, item):
    return named_path(root, RUN) / f"waves/1/evidence/criteria/{SPEC}/{criterion}/{item}"


def validate_failed(root):
    return json.loads(failure(root, VERIFY, RUN, "--wave", "1"))


def details_by_id(result):
    return {entry["id"]: entry for entry in result["details"]}


def assert_wave_cannot_complete(root):
    status = named_path(root, RUN) / "waves/1/status.json"
    prior = status.read_bytes()
    failure(root, STATUS, RUN, "--wave", "1", "--status", "complete")
    assert status.read_bytes() == prior


def test_wave_requires_every_declared_item_and_existing_shared_evidence(project_root):
    root = project_root
    start(root)
    record(root, "AC-1", "protocol")
    success(root, BUILD, RUN)
    details = details_by_id(validate_failed(root))
    assert "fallback" in json.dumps(details[f"{SPEC}/AC-1"])
    assert "before-after" in json.dumps(details[f"{SPEC}/AC-2"])
    assert details[f"{SPEC}/AC-3"]["status"] == "satisfied"
    assert_wave_cannot_complete(root)

    record(root, "AC-1", "fallback")
    record(root, "AC-2", "before-after", role="pe")
    success(root, BUILD, RUN)
    validated = success(root, VERIFY, RUN, "--wave", "1")
    assert validated["verdict"] == "COMPLETE"
    assert validated["fully_traced"] == 3
    evidence = json.loads((named_path(root, RUN) / "provenance.json").read_bytes())
    rows = {entry["id"]: entry for entry in evidence["acceptance_criteria"]}
    assert len(rows[f"{SPEC}/AC-1"]["required_evidence"]) == 2
    assert len(rows[f"{SPEC}/AC-2"]["required_evidence"]) == 1
    assert "required_evidence" not in rows[f"{SPEC}/AC-3"]

    quality = named_path(root, RUN) / "waves/1/test-results.json"
    shared = quality.read_bytes()
    quality.unlink()
    assert_wave_cannot_complete(root)
    quality.write_bytes(shared)
    transition(root, RUN, "complete")


@pytest.mark.parametrize("damaged", ["observation", "binding", "stale-observation", "stale-test"])
def test_live_validation_localizes_item_loss_without_rebuilding(project_root, damaged):
    root = project_root
    start(root)
    satisfy(root)
    transition(root, RUN, "complete")
    state = named_path(root, RUN)
    canonical = (state / "provenance.json").read_bytes()
    if damaged == "binding":
        (evidence_dir(root, "AC-2", "before-after") / "binding.json").unlink()
    elif damaged == "observation":
        (root / OBSERVATION).unlink()
    else:
        target = OBSERVATION if damaged == "stale-observation" else TYPED_TEST
        (root / target).write_text("Changed same-path bytes\n")

    result = validate_failed(root)
    assert result["fully_traced"] == 2
    affected = f"{SPEC}/AC-1" if damaged == "stale-test" else f"{SPEC}/AC-2"
    for identifier, detail in details_by_id(result).items():
        assert (detail["status"] == "satisfied") is (identifier != affected)
    gap = json.dumps(details_by_id(result)[affected])
    assert (TYPED_TEST if damaged == "stale-test" else OBSERVATION) in gap
    assert (state / "provenance.json").read_bytes() == canonical


def test_delayed_failed_and_replayed_item_bindings_never_prove_acceptance(project_root):
    root = project_root
    start(root)
    old_capture = capture(root, "AC-1", "protocol")
    old_report = stage(root, old_capture)
    (root / TYPED_TEST).write_text("def test_protocol():\n    assert 2 == 2\n")
    assert TYPED_TEST in failure(root, RECORD, RUN, *registration(old_capture, old_report))

    fresh_capture = capture(root, "AC-1", "protocol")
    fresh_report = stage(root, fresh_capture)
    failure(root, RECORD, RUN, *registration(fresh_capture, old_report))
    failure(root, RECORD, RUN, *registration(fresh_capture, fresh_report, item="fallback"))
    success(root, RECORD, RUN, *registration(fresh_capture, fresh_report))
    binding = evidence_dir(root, "AC-1", "protocol") / "binding.json"
    passing_binding = binding.read_bytes()
    delayed = capture(root, "AC-1", "protocol", 2)
    delayed_report = stage(root, delayed)
    record(root, "AC-1", "protocol", 3, outcome="fail")
    record(root, "AC-1", "fallback")
    record(root, "AC-2", "before-after", role="arch")
    latest = binding.read_bytes()
    failure(root, RECORD, RUN, *registration(delayed, delayed_report))
    assert binding.read_bytes() == latest
    success(root, BUILD, RUN)
    detail = details_by_id(validate_failed(root))[f"{SPEC}/AC-1"]
    assert {item["id"]: item["status"] for item in detail["required_evidence"]} == {
        "protocol": "incomplete",
        "fallback": "satisfied",
    }
    assert_wave_cannot_complete(root)

    for replay in (passing_binding, (evidence_dir(root, "AC-1", "fallback") / "binding.json").read_bytes()):
        binding.write_bytes(replay)
        result = validate_failed(root)
        assert result["fully_traced"] == 2
        assert_wave_cannot_complete(root)


@pytest.mark.parametrize(
    "declaration",
    [
        '{"AC-1":{"protocol":{"type":"manual","path":"tests/test_protocol.py"}}}',
        '{"AC-4":{"protocol":{"type":"test","path":"tests/test_protocol.py"}}}',
        '{"AC-1":{"protocol":{"type":"test","path":"../outside.py"}}}',
        '{"AC-1":{"protocol":{"type":"test","path":"tests/t.py"}},"AC-1":{}}',
    ],
    ids=["unknown-type", "unknown-criterion", "unsafe-path", "duplicate-criterion"],
)
def test_invalid_declaration_cannot_create_named_plan(project_root, declaration):
    declared_spec(project_root, declaration)
    failure(project_root, PLAN, RUN, "--spec", SPEC, "--design", f"design-{SPEC}")
    assert not (named_path(project_root, RUN) / "dag.json").exists()


def test_observation_cannot_double_as_shared_evidence(project_root):
    root = project_root
    declared_spec(root, json.dumps(REQUIREMENTS))
    diagnostic = failure(
        root, PLAN, RUN, "--spec", SPEC, "--design", f"design-{SPEC}",
        "--deliverable", f"design-{SPEC}={OBSERVATION}",
    )
    assert OBSERVATION in diagnostic
    digest = start(root, base=False)
    write_wave_inputs(root, RUN, digest, [DOC])
    alias = root / "tests/observation-alias.md"
    alias.symlink_to(root / OBSERVATION)
    args = ("--wave", "1", "capture", "--test-file", alias.relative_to(root).as_posix())
    assert OBSERVATION in failure(root, RECORD, RUN, *args)

    write_wave_inputs(root, RUN, digest, [DOC], test_file=TEST_FILE)
    source_alias = root / "src/observation-alias.md"
    source_alias.symlink_to(root / OBSERVATION)
    write_wave_inputs(root, RUN, digest, [DOC, "src/observation-alias.md"])
    assert OBSERVATION in failure(root, RECORD, RUN, "--wave", "1", "capture", "--test-file", TEST_FILE)


def test_requirement_edit_invalidates_plan_and_existing_records(project_root):
    root = project_root
    digest = start(root)
    record(root, "AC-1", "protocol")
    state = named_path(root, RUN)
    before = snapshot(state)
    spec = root / f"specs/{SPEC}.md"
    spec.write_text(spec.read_text().replace(TYPED_TEST, "tests/test_new.py"))
    failure(root, VALIDATE, RUN)
    failure(root, APPROVE, RUN, "--expected-digest", digest)
    failure(root, RECORD, RUN, *selectors("capture-item", "AC-1", "protocol", 2))
    assert snapshot(state) == before


def test_undeclared_named_evidence_retains_existing_shape(project_root):
    complete_documentation(project_root, RUN, "guide")
    path = named_path(project_root, RUN) / "provenance.json"
    saved = path.read_bytes()
    assert "required_evidence" not in json.loads(saved)["acceptance_criteria"][0]
    assert success(project_root, VERIFY, RUN)["verdict"] == "COMPLETE"
    assert path.read_bytes() == saved


def test_observation_role_binding_and_rejection_are_independent(project_root):
    root = project_root
    start(root)
    record(root, "AC-1", "protocol")
    record(root, "AC-1", "fallback")
    failure(root, RECORD, RUN, *selectors("capture-item", "AC-2", "before-after", 1))
    failure(
        root, RECORD, RUN, *selectors("capture-item", "AC-1", "protocol", 2),
        "--review-role", "pe",
    )
    late = capture(root, "AC-2", "before-after", role="pe")
    report = stage(root, late)
    record(root, "AC-2", "before-after", 2, role="arch", outcome="NEEDS_CHANGES")
    failure(root, RECORD, RUN, *registration(late, report))
    success(root, BUILD, RUN)
    result = validate_failed(root)
    assert result["fully_traced"] == 2
    assert "before-after" in json.dumps(details_by_id(result)[f"{SPEC}/AC-2"])
    assert_wave_cannot_complete(root)
    record(root, "AC-2", "before-after", 3, role="pe")
    success(root, BUILD, RUN)
    assert success(root, VERIFY, RUN)["verdict"] == "COMPLETE"


def test_staged_item_report_cannot_cross_named_runs(project_root):
    root = project_root
    start(root)
    foreign_capture = capture(root, "AC-1", "protocol")
    report = stage(root, foreign_capture)
    start(root, run="another-run")
    current_capture = capture(root, "AC-1", "protocol", run="another-run")
    assert current_capture["snapshot_id"] != foreign_capture["snapshot_id"]
    state = named_path(root, "another-run")
    before = snapshot(state)
    failure(root, RECORD, "another-run", *registration(foreign_capture, report))
    failure(root, RECORD, "another-run", *registration(current_capture, report))
    assert snapshot(state) == before
