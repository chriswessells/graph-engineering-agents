"""Tests for skills/state-update/scripts/update-wave-status.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_validate_dag import approve_current_dag, create_design_file, write_dag

SCRIPT = Path(__file__).parent.parent / "skills" / "state-update" / "scripts" / "update-wave-status.py"


@pytest.fixture
def project_root(project_root, sample_dag):
    """Run status transition tests against a valid, approved execution plan."""
    for wave in sample_dag["waves"]:
        for design in wave["designs"]:
            create_design_file(project_root, design)
    sample_dag.update(status="draft", approved_at=None)
    write_dag(project_root, sample_dag)
    approve_current_dag(project_root)
    return project_root


def run_script(project_root, wave, status, designs=None, blocker=None):
    """Run update-wave-status.py and return (returncode, stdout, stderr)."""
    cmd = [
        sys.executable, str(SCRIPT),
        "--wave", str(wave),
        "--status", status,
        "--project-root", str(project_root),
    ]
    if designs:
        cmd.extend(["--designs", designs])
    if blocker:
        cmd.extend(["--blocker", blocker])

    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def read_status(project_root, wave):
    """Read the status.json for a wave."""
    status_file = project_root / ".state" / "waves" / str(wave) / "status.json"
    with open(status_file) as f:
        return json.load(f)


class TestCreateNewWave:
    """Tests for creating a new wave status file."""

    def test_create_pending(self, project_root):
        rc, stdout, stderr = run_script(project_root, 1, "pending", designs="design-mvp,design-feature-001")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "pending"
        assert data["wave"] == 1
        assert data["designs"] == ["design-mvp", "design-feature-001"]
        assert data["started_at"] is None
        assert data["completed_at"] is None

    def test_create_and_activate(self, project_root):
        # Create pending first
        run_script(project_root, 1, "pending")
        # Then activate
        rc, stdout, stderr = run_script(project_root, 1, "active")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "active"
        assert data["started_at"] is not None

    def test_create_directly_active(self, project_root):
        """Creating a new wave and immediately setting to active should work."""
        rc, stdout, stderr = run_script(project_root, 1, "active")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "active"
        assert data["started_at"] is not None


class TestValidTransitions:
    """Tests for valid state transitions."""

    def test_pending_to_active(self, project_root):
        run_script(project_root, 1, "pending")
        rc, stdout, _ = run_script(project_root, 1, "active")
        assert rc == 0
        output = json.loads(stdout)
        assert output["previous_status"] == "pending"
        assert output["new_status"] == "active"

    def test_active_to_complete(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        rc, stdout, _ = run_script(project_root, 1, "complete")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "complete"
        assert data["completed_at"] is not None

    def test_active_to_blocked(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        rc, _, _ = run_script(project_root, 1, "blocked", blocker="Waiting on API spec")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "blocked"
        assert len(data["blockers"]) == 1
        assert data["blockers"][0]["description"] == "Waiting on API spec"

    def test_active_to_escalated(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        rc, _, _ = run_script(project_root, 1, "escalated")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "escalated"
        assert data["iterations"] == 1

    def test_blocked_to_active(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        run_script(project_root, 1, "blocked", blocker="Waiting")
        rc, _, _ = run_script(project_root, 1, "active")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "active"
        assert data["blockers"][0]["resolved_at"] is not None

    def test_escalated_to_active(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        run_script(project_root, 1, "escalated")
        rc, _, _ = run_script(project_root, 1, "active")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "active"
        assert data["iterations"] == 2  # incremented on escalate and resume

    def test_escalated_to_complete(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        run_script(project_root, 1, "escalated")
        rc, _, _ = run_script(project_root, 1, "complete")
        assert rc == 0
        data = read_status(project_root, 1)
        assert data["status"] == "complete"
        assert data["completed_at"] is not None


class TestInvalidTransitions:
    """Tests for invalid state transitions that should be rejected."""

    def test_complete_to_active(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        run_script(project_root, 1, "complete")
        rc, _, stderr = run_script(project_root, 1, "active")
        assert rc == 1
        assert "Invalid transition" in stderr
        assert "complete → active" in stderr

    def test_complete_to_pending(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        run_script(project_root, 1, "complete")
        rc, _, stderr = run_script(project_root, 1, "pending")
        assert rc == 1
        assert "Invalid transition" in stderr

    def test_pending_to_complete(self, project_root):
        run_script(project_root, 1, "pending")
        rc, _, stderr = run_script(project_root, 1, "complete")
        assert rc == 1
        assert "Invalid transition" in stderr

    def test_pending_to_blocked(self, project_root):
        run_script(project_root, 1, "pending")
        rc, _, stderr = run_script(project_root, 1, "blocked")
        assert rc == 1
        assert "Invalid transition" in stderr

    def test_blocked_to_complete(self, project_root):
        run_script(project_root, 1, "pending")
        run_script(project_root, 1, "active")
        run_script(project_root, 1, "blocked")
        rc, _, stderr = run_script(project_root, 1, "complete")
        assert rc == 1
        assert "Invalid transition" in stderr


class TestOutputFormat:
    """Tests for correct JSON output."""

    def test_success_output_is_valid_json(self, project_root):
        rc, stdout, _ = run_script(project_root, 1, "pending")
        assert rc == 0
        data = json.loads(stdout)
        assert data["success"] is True
        assert data["wave"] == 1

    def test_transition_output_has_timestamps(self, project_root):
        run_script(project_root, 1, "pending")
        rc, stdout, _ = run_script(project_root, 1, "active")
        assert rc == 0
        data = json.loads(stdout)
        assert "timestamp" in data
        assert data["previous_status"] == "pending"
        assert data["new_status"] == "active"
