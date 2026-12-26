"""Integration tests for DAG approval, initiation, and wave activation."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_validate_dag import (
    approve_current_dag,
    create_design_file,
    run_approval,
    run_script as validate_dag,
    write_dag,
)

SCRIPTS = Path(__file__).parent.parent / "skills"
GENERATE = SCRIPTS / "dag-planner" / "scripts" / "generate-dag.py"
UPDATE = SCRIPTS / "state-update" / "scripts" / "update-wave-status.py"
INITIATE = SCRIPTS / "wave-coordinator" / "scripts" / "generate-wave-initiation.py"


def run_wave(script, project_root, wave, *args):
    return subprocess.run(
        [sys.executable, str(script), "--project-root", str(project_root), "--wave", str(wave), *args],
        capture_output=True, text=True,
    )


def assert_ready(project_root, wave, expected_error=None):
    # Exercise direct activation without requiring initiation as a gate.
    for script, args in ((UPDATE, ("--status", "active")), (INITIATE, ())):
        result = run_wave(script, project_root, wave, *args)
        output = result.stdout + result.stderr
        if expected_error is None:
            assert result.returncode == 0, output
        else:
            assert result.returncode != 0, output
            assert expected_error in output


def wave_files(project_root, wave):
    directory = project_root / ".state" / "waves" / str(wave)
    return directory / "status.json", directory / "initiation.md"


def advance(project_root, wave, status):
    result = run_wave(UPDATE, project_root, wave, "--status", status)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def dag_file(project_root, sample_dag):
    for wave in sample_dag["waves"]:
        for design in wave["designs"]:
            create_design_file(project_root, design)
    sample_dag.update(status="draft", approved_at=None)
    return write_dag(project_root, sample_dag)


@pytest.mark.parametrize(
    ("phase", "wave", "predecessor", "expected_error"),
    [
        ("draft", 1, None, "no matching approval"),
        ("approved", 2, None, "has no status file"),
        ("approved", 2, "active", "expected complete"),
        ("approved", 2, "complete", None),
        ("approved", 1, None, None),
        ("executing", 2, "complete", None),
        ("approved", 3, None, "not found in DAG"),
    ],
    ids=["draft", "missing", "incomplete", "complete", "first", "executing", "undeclared"],
)
def test_wave_readiness(project_root, dag_file, phase, wave, predecessor, expected_error):
    digest = None if phase == "draft" else approve_current_dag(project_root)
    if predecessor:
        advance(project_root, 1, "active")
        if predecessor == "complete":
            advance(project_root, 1, "complete")
    if phase == "executing":
        dag = json.loads(dag_file.read_bytes())
        dag["status"] = "executing"
        write_dag(project_root, dag)

    target_status, initiation = wave_files(project_root, wave)
    assert_ready(project_root, wave, expected_error)
    if expected_error is None:
        state = json.loads(target_status.read_bytes())
        assert state["status"] == "active"
        assert state["dag_digest"] == digest
        assert f"wave: {wave}\n" in initiation.read_text()
    else:
        assert not target_status.exists()
        assert not initiation.exists()


@pytest.mark.parametrize(
    ("modify_predecessor", "expected_error"),
    [
        ("malformed", "Invalid JSON"),
        ("wrong-wave", "Invalid wave status"),
        ("foreign-dag", "no matching DAG digest"),
    ],
)
def test_unready_wave_preserves_artifacts(project_root, dag_file, modify_predecessor, expected_error):
    approve_current_dag(project_root)
    advance(project_root, 1, "active")
    advance(project_root, 1, "complete")
    predecessor_status, _ = wave_files(project_root, 1)
    complete = json.loads(predecessor_status.read_bytes())
    if modify_predecessor == "malformed":
        predecessor_status.write_text("{")
    else:
        field, value = ("wave", 2) if modify_predecessor == "wrong-wave" else ("dag_digest", "0" * 64)
        complete[field] = value
        predecessor_status.write_text(json.dumps(complete))
    advance(project_root, 2, "pending")
    target_status, initiation = wave_files(project_root, 2)
    pending_state = target_status.read_bytes()
    existing_initiation = b"Existing initiation artifact\n"
    initiation.write_bytes(existing_initiation)

    assert_ready(project_root, 2, expected_error)
    assert target_status.read_bytes() == pending_state
    assert initiation.read_bytes() == existing_initiation


def change_wave_definition(project_root, dag_file):
    dag = json.loads(dag_file.read_bytes())
    dag["waves"][0]["parallelizable"] = not dag["waves"][0]["parallelizable"]
    write_dag(project_root, dag)


def test_approval_rejects_changed_reviewed_plan(project_root, dag_file):
    rc, review = validate_dag(project_root)
    assert rc == 0, review
    change_wave_definition(project_root, dag_file)
    changed_draft = dag_file.read_bytes()

    result = run_approval(project_root, review["digest"])

    assert result.returncode != 0
    assert "does not match" in result.stdout
    assert dag_file.read_bytes() == changed_draft
    updated_digest = approve_current_dag(project_root)
    assert updated_digest != review["digest"]
    assert json.loads(dag_file.read_bytes())["approval_digest"] == updated_digest


@pytest.mark.parametrize("before_execution", [True, False])
def test_approved_definition_change_requires_new_approval(project_root, dag_file, before_execution):
    original_digest = approve_current_dag(project_root)
    if not before_execution:
        advance(project_root, 1, "active")
        advance(project_root, 1, "complete")
    change_wave_definition(project_root, dag_file)
    target = 1 if before_execution else 2

    assert_ready(project_root, target, "no matching approval")
    assert all(not path.exists() for path in wave_files(project_root, target))

    if before_execution:
        assert approve_current_dag(project_root) != original_digest
        assert_ready(project_root, target)
    else:
        rc, review = validate_dag(project_root)
        assert rc == 0, review
        changed_dag = dag_file.read_bytes()
        result = run_approval(project_root, review["digest"])
        assert result.returncode != 0
        assert "fresh run" in result.stdout
        assert dag_file.read_bytes() == changed_dag


@pytest.mark.parametrize("target_name", ["dag", "status"])
@pytest.mark.parametrize("alias", [False, True], ids=["direct", "symlink"])
def test_candidate_cannot_replace_another_projects_state(
    project_root, dag_file, target_name, alias
):
    other_project = project_root / "other-project"
    create_design_file(other_project, "design-unrelated")
    other_dag = {
        "version": 1,
        "status": "draft",
        "approved_at": None,
        "waves": [{"id": "wave-1", "designs": ["design-unrelated"], "depends_on": []}],
    }
    other_dag_path = write_dag(other_project, other_dag)
    approve_current_dag(other_project)
    advance(other_project, 1, "active")
    other_status, _ = wave_files(other_project, 1)
    original_dag = other_dag_path.read_bytes()
    original_status = other_status.read_bytes()
    output = other_dag_path if target_name == "dag" else other_status
    if alias:
        link = project_root / "candidate-link.json"
        link.symlink_to(output)
        output = link

    command = [sys.executable, str(GENERATE), "--project-root", str(project_root), "--output"]
    result = subprocess.run([*command, str(output)], capture_output=True, text=True)
    assert result.returncode != 0
    assert "reserved workflow state" in result.stdout
    assert other_dag_path.read_bytes() == original_dag
    assert other_status.read_bytes() == original_status
    if alias:
        assert output.is_symlink()

    candidate = project_root / "candidate.json"
    result = subprocess.run([*command, str(candidate)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(candidate.read_bytes())["status"] == "draft"


@pytest.mark.parametrize("existing_handoff", ["stale", "unbound"])
def test_activation_requires_current_handoff_when_present(project_root, dag_file, existing_handoff):
    original_digest = approve_current_dag(project_root)
    result = run_wave(INITIATE, project_root, 1)
    assert result.returncode == 0, result.stdout + result.stderr
    target_status, initiation = wave_files(project_root, 1)
    if existing_handoff == "stale":
        change_wave_definition(project_root, dag_file)
        current_digest = approve_current_dag(project_root)
        assert current_digest != original_digest
    else:
        current_digest = original_digest
        contents = initiation.read_text().replace(f"dag_digest: {original_digest}\n", "")
        initiation.write_text(contents)
    advance(project_root, 1, "pending")
    pending_state = target_status.read_bytes()
    old_handoff = initiation.read_bytes()

    result = run_wave(UPDATE, project_root, 1, "--status", "active")
    assert result.returncode != 0
    assert "generate-wave-initiation.py again" in result.stderr
    assert target_status.read_bytes() == pending_state
    assert initiation.read_bytes() == old_handoff

    result = run_wave(INITIATE, project_root, 1)
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"dag_digest: {current_digest}\n" in initiation.read_text()
    advance(project_root, 1, "active")
    assert json.loads(target_status.read_bytes())["dag_digest"] == current_digest
