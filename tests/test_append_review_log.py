"""Tests for skills/state-update/scripts/append-review-log.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "skills" / "state-update" / "scripts" / "append-review-log.py"


def run_script(project_root, wave, agent, severity, finding, **kwargs):
    """Run append-review-log.py and return (returncode, stdout, stderr)."""
    cmd = [
        sys.executable, str(SCRIPT),
        "--wave", str(wave),
        "--agent", agent,
        "--severity", severity,
        "--finding", finding,
        "--project-root", str(project_root),
    ]
    for key, value in kwargs.items():
        if value is not None:
            cmd.extend([f"--{key.replace('_', '-')}", str(value)])

    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def read_log(project_root, wave):
    """Read all entries from the review log for a wave."""
    log_file = project_root / ".state" / "waves" / str(wave) / "review-log.jsonl"
    entries = []
    with open(log_file) as f:
        for line in f:
            if line.strip():
                entries.append(json.loads(line))
    return entries


class TestBasicAppend:
    """Tests for basic append functionality."""

    def test_append_single_finding(self, project_root):
        rc, stdout, _ = run_script(
            project_root, 1, "adversarial-pe", "high",
            "Missing input validation on login endpoint"
        )
        assert rc == 0
        entries = read_log(project_root, 1)
        assert len(entries) == 1
        assert entries[0]["wave"] == 1
        assert entries[0]["agent"] == "adversarial-pe"
        assert entries[0]["severity"] == "high"
        assert entries[0]["finding"] == "Missing input validation on login endpoint"
        assert entries[0]["status"] == "open"
        assert "timestamp" in entries[0]

    def test_append_multiple_findings(self, project_root):
        run_script(project_root, 1, "adversarial-pe", "critical", "SQL injection vulnerability")
        run_script(project_root, 1, "adversarial-pe", "medium", "Variable naming inconsistency")
        run_script(project_root, 1, "adversarial-architect", "high", "No retry logic on external calls")

        entries = read_log(project_root, 1)
        assert len(entries) == 3
        assert entries[0]["severity"] == "critical"
        assert entries[1]["severity"] == "medium"
        assert entries[2]["agent"] == "adversarial-architect"

    def test_append_preserves_existing(self, project_root):
        """Appending does not overwrite previous entries."""
        run_script(project_root, 1, "adversarial-pe", "high", "First finding")
        entries_before = read_log(project_root, 1)

        run_script(project_root, 1, "adversarial-pe", "medium", "Second finding")
        entries_after = read_log(project_root, 1)

        assert len(entries_after) == 2
        assert entries_after[0] == entries_before[0]


class TestOptionalFields:
    """Tests for optional fields."""

    def test_with_location(self, project_root):
        rc, _, _ = run_script(
            project_root, 1, "adversarial-pe", "high", "Buffer overflow risk",
            location="src/parser.py:42"
        )
        assert rc == 0
        entries = read_log(project_root, 1)
        assert entries[0]["location"] == "src/parser.py:42"

    def test_with_category(self, project_root):
        rc, _, _ = run_script(
            project_root, 1, "adversarial-pe", "critical", "Hardcoded secret",
            category="security"
        )
        assert rc == 0
        entries = read_log(project_root, 1)
        assert entries[0]["category"] == "security"

    def test_with_recommendation(self, project_root):
        rc, _, _ = run_script(
            project_root, 1, "adversarial-pe", "high", "No error handling",
            recommendation="Wrap in try/catch with structured error response"
        )
        assert rc == 0
        entries = read_log(project_root, 1)
        assert entries[0]["recommendation"] == "Wrap in try/catch with structured error response"

    def test_with_iteration(self, project_root):
        rc, _, _ = run_script(
            project_root, 1, "adversarial-pe", "high", "Still no validation",
            iteration=3
        )
        assert rc == 0
        entries = read_log(project_root, 1)
        assert entries[0]["iteration"] == 3

    def test_with_custom_status(self, project_root):
        rc, _, _ = run_script(
            project_root, 1, "adversarial-pe", "high", "Accepted by team",
            status="accepted_risk"
        )
        assert rc == 0
        entries = read_log(project_root, 1)
        assert entries[0]["status"] == "accepted_risk"


class TestValidation:
    """Tests for input validation."""

    def test_empty_finding_rejected(self, project_root):
        rc, _, stderr = run_script(
            project_root, 1, "adversarial-pe", "high", "   "
        )
        assert rc == 1
        assert "empty" in stderr.lower()

    def test_invalid_severity_rejected(self, project_root):
        """argparse should reject invalid severity values."""
        cmd = [
            sys.executable, str(SCRIPT),
            "--wave", "1",
            "--agent", "adversarial-pe",
            "--severity", "extreme",
            "--finding", "Something",
            "--project-root", str(project_root),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        assert result.returncode != 0

    def test_invalid_agent_rejected(self, project_root):
        """argparse should reject invalid agent values."""
        cmd = [
            sys.executable, str(SCRIPT),
            "--wave", "1",
            "--agent", "unknown-agent",
            "--severity", "high",
            "--finding", "Something",
            "--project-root", str(project_root),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        assert result.returncode != 0


class TestOutputFormat:
    """Tests for correct JSON output."""

    def test_success_output_is_valid_json(self, project_root):
        rc, stdout, _ = run_script(
            project_root, 1, "adversarial-pe", "high", "Test finding"
        )
        assert rc == 0
        data = json.loads(stdout)
        assert data["success"] is True
        assert data["wave"] == 1
        assert data["agent"] == "adversarial-pe"
        assert data["severity"] == "high"
        assert "timestamp" in data
        assert "log_file" in data

    def test_jsonl_format(self, project_root):
        """Each line in the log file must be valid JSON."""
        run_script(project_root, 1, "adversarial-pe", "high", "Finding 1")
        run_script(project_root, 1, "adversarial-pe", "medium", "Finding 2")

        log_file = project_root / ".state" / "waves" / "1" / "review-log.jsonl"
        with open(log_file) as f:
            lines = f.readlines()

        assert len(lines) == 2
        for line in lines:
            # Each line must be valid JSON
            parsed = json.loads(line)
            assert "wave" in parsed
            assert "agent" in parsed
            assert "severity" in parsed
            assert "finding" in parsed
            assert "timestamp" in parsed


class TestDirectoryCreation:
    """Tests for automatic directory creation."""

    def test_creates_wave_directory(self, tmp_path):
        """Script creates .state/waves/<n>/ if it doesn't exist."""
        rc, _, _ = run_script(
            tmp_path, 5, "adversarial-pe", "high", "Test finding"
        )
        assert rc == 0
        log_file = tmp_path / ".state" / "waves" / "5" / "review-log.jsonl"
        assert log_file.exists()
