"""Tests for skills/dag-planner/scripts/validate-dag.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "skills" / "dag-planner" / "scripts" / "validate-dag.py"
APPROVE_SCRIPT = SCRIPT.with_name("approve-dag.py")


def run_script(project_root, dag_file=None):
    """Run validate-dag.py and return (returncode, parsed_output)."""
    cmd = [sys.executable, str(SCRIPT), "--project-root", str(project_root)]
    if dag_file:
        cmd.extend(["--dag-file", str(dag_file)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        output = json.loads(result.stdout)
    except json.JSONDecodeError:
        output = {"raw_stdout": result.stdout, "raw_stderr": result.stderr}
    return result.returncode, output


def run_approval(project_root, digest):
    """Record approval through the same CLI used in production."""
    return subprocess.run(
        [
            sys.executable, str(APPROVE_SCRIPT), "--project-root", str(project_root),
            "--expected-digest", digest,
        ],
        capture_output=True, text=True,
    )


def approve_current_dag(project_root):
    rc, output = run_script(project_root)
    assert rc == 0, output
    result = run_approval(project_root, output["digest"])
    assert result.returncode == 0, (result.stdout, result.stderr)
    return output["digest"]


def write_dag(project_root, dag):
    """Write a dag.json file."""
    dag_file = project_root / ".state" / "dag.json"
    dag_file.parent.mkdir(parents=True, exist_ok=True)
    dag_file.write_text(json.dumps(dag))
    return dag_file


def create_design_file(project_root, design_id, status="approved", depends_on=None):
    """Create a design markdown file with frontmatter."""
    design_dir = project_root / "design"
    design_dir.mkdir(parents=True, exist_ok=True)
    deps = depends_on or []
    deps_str = ", ".join(deps)
    content = f"""---
id: {design_id}
status: {status}
spec: {design_id.replace('design-', '')}
depends_on: [{deps_str}]
---

# Design: {design_id}

Implementation design.
"""
    (design_dir / f"{design_id}.md").write_text(content)


class TestValidDAG:
    """Tests for valid DAG structures."""

    def test_simple_valid_dag(self, project_root, sample_dag):
        # Create design files for the referenced designs
        create_design_file(project_root, "design-mvp")
        create_design_file(project_root, "design-feature-001")
        create_design_file(project_root, "design-feature-002")
        write_dag(project_root, sample_dag)

        rc, output = run_script(project_root)
        assert rc == 0
        assert output["verdict"] == "VALID"
        assert output["wave_count"] == 2
        assert output["total_designs"] == 3

    def test_single_wave_dag(self, project_root):
        create_design_file(project_root, "design-mvp")
        dag = {
            "version": 1,
            "status": "approved",
            "waves": [{
                "id": "wave-1",
                "status": "pending",
                "designs": ["design-mvp"],
                "depends_on": [],
                "initiation_file": ".state/waves/1/initiation.md",
                "parallelizable": False,
            }],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 0
        assert output["verdict"] == "VALID"


class TestCircularDependencies:
    """Tests for circular dependency detection."""

    def test_self_referencing_wave(self, project_root):
        create_design_file(project_root, "design-a")
        dag = {
            "version": 1,
            "waves": [{
                "id": "wave-1",
                "status": "pending",
                "designs": ["design-a"],
                "depends_on": ["wave-1"],
                "initiation_file": ".state/waves/1/initiation.md",
            }],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("ircular" in e or "depends on unknown" in e for e in output["errors"])

    def test_mutual_dependency(self, project_root):
        create_design_file(project_root, "design-a")
        create_design_file(project_root, "design-b")
        dag = {
            "version": 1,
            "waves": [
                {"id": "wave-1", "status": "pending", "designs": ["design-a"],
                 "depends_on": ["wave-2"], "initiation_file": ".state/waves/1/initiation.md"},
                {"id": "wave-2", "status": "pending", "designs": ["design-b"],
                 "depends_on": ["wave-1"], "initiation_file": ".state/waves/2/initiation.md"},
            ],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("ircular" in e or "not earlier" in e for e in output["errors"])


class TestMissingDesigns:
    """Tests for missing design file detection."""

    def test_design_file_not_found(self, project_root):
        # Don't create the design file
        dag = {
            "version": 1,
            "waves": [{
                "id": "wave-1",
                "status": "pending",
                "designs": ["design-nonexistent"],
                "depends_on": [],
                "initiation_file": ".state/waves/1/initiation.md",
            }],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("does not exist" in e for e in output["errors"])

    def test_some_designs_missing(self, project_root):
        create_design_file(project_root, "design-mvp")
        # design-feature-001 not created
        dag = {
            "version": 1,
            "waves": [{
                "id": "wave-1",
                "status": "pending",
                "designs": ["design-mvp", "design-feature-001"],
                "depends_on": [],
                "initiation_file": ".state/waves/1/initiation.md",
            }],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"


class TestWaveOrdering:
    """Tests for wave ordering validation."""

    def test_dependency_on_later_wave(self, project_root):
        create_design_file(project_root, "design-a")
        create_design_file(project_root, "design-b")
        dag = {
            "version": 1,
            "waves": [
                {"id": "wave-1", "status": "pending", "designs": ["design-a"],
                 "depends_on": ["wave-2"], "initiation_file": ".state/waves/1/initiation.md"},
                {"id": "wave-2", "status": "pending", "designs": ["design-b"],
                 "depends_on": [], "initiation_file": ".state/waves/2/initiation.md"},
            ],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("not earlier" in e for e in output["errors"])


class TestEmptyDAG:
    """Tests for empty or missing DAG."""

    def test_no_waves(self, project_root):
        dag = {"version": 1, "waves": []}
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("no waves" in e.lower() for e in output["errors"])

    def test_missing_dag_file(self, project_root):
        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("not found" in e for e in output["errors"])

    def test_invalid_json(self, project_root):
        dag_file = project_root / ".state" / "dag.json"
        dag_file.parent.mkdir(parents=True, exist_ok=True)
        dag_file.write_text("not json{{{")

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"


class TestOrphanDesigns:
    """Tests for orphan design detection."""

    def test_orphan_design_as_warning(self, project_root):
        create_design_file(project_root, "design-mvp")
        create_design_file(project_root, "design-orphan")  # Not in any wave
        dag = {
            "version": 1,
            "waves": [{
                "id": "wave-1",
                "status": "pending",
                "designs": ["design-mvp"],
                "depends_on": [],
                "initiation_file": ".state/waves/1/initiation.md",
            }],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        # Orphans are warnings, not errors
        assert rc == 0
        assert output["verdict"] == "VALID"
        assert any("orphan" in w for w in output["warnings"])

    def test_design_in_multiple_waves(self, project_root):
        create_design_file(project_root, "design-mvp")
        dag = {
            "version": 1,
            "waves": [
                {"id": "wave-1", "status": "pending", "designs": ["design-mvp"],
                 "depends_on": [], "initiation_file": ".state/waves/1/initiation.md"},
                {"id": "wave-2", "status": "pending", "designs": ["design-mvp"],
                 "depends_on": ["wave-1"], "initiation_file": ".state/waves/2/initiation.md"},
            ],
        }
        write_dag(project_root, dag)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INVALID"
        assert any("multiple waves" in e for e in output["errors"])
