"""Tests for skills/provenance-builder/scripts/build-provenance.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "skills" / "provenance-builder" / "scripts" / "build-provenance.py"


def run_script(project_root, dry_run=False, output_path=None):
    """Run build-provenance.py and return (returncode, stdout, stderr)."""
    cmd = [sys.executable, str(SCRIPT), "--project-root", str(project_root)]
    if dry_run:
        cmd.append("--dry-run")
    if output_path:
        cmd.extend(["--output", str(output_path)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def create_spec(project_root, spec_id, acs):
    """Create a spec file with acceptance criteria."""
    specs_dir = project_root / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    ac_lines = "\n".join(f"- [ ] AC-{i}: {desc}" for i, desc in enumerate(acs, 1))
    content = f"""---
id: {spec_id}
title: Test Spec
status: approved
acceptance_criteria_count: {len(acs)}
---

## Acceptance Criteria
{ac_lines}
"""
    (specs_dir / f"{spec_id}.md").write_text(content)


def create_design(project_root, design_id, spec_id, depends_on=None):
    """Create a design file."""
    design_dir = project_root / "design"
    design_dir.mkdir(parents=True, exist_ok=True)
    deps = depends_on or []
    content = f"""---
id: {design_id}
spec: {spec_id}
status: approved
depends_on: [{', '.join(deps)}]
---

# Design
"""
    (design_dir / f"{design_id}.md").write_text(content)


def create_dag(project_root, waves):
    """Create a dag.json with specified waves."""
    state_dir = project_root / ".state"
    state_dir.mkdir(parents=True, exist_ok=True)
    dag = {
        "version": 1,
        "status": "approved",
        "waves": waves,
    }
    (state_dir / "dag.json").write_text(json.dumps(dag))


@pytest.fixture
def wave_review(project_root):
    create_spec(project_root, "mvp", ["Example criterion"])
    create_design(project_root, "design-mvp", "mvp")
    create_dag(project_root, [{"id": "wave-1", "designs": ["design-mvp"]}])
    return project_root / "docs" / "reviews" / "wave-1-pe-1.md"


@pytest.mark.parametrize(
    ("verdict", "approved"),
    [("NEEDS_CHANGES", False), ("APPROVED", True)],
)
def test_review_approval_uses_current_verdict(project_root, wave_review, verdict, approved):
    wave_review.write_text(
        f"## Review Verdict\n\n**Verdict:** {verdict}\n\n"
        "## Findings\n\nThe previous draft was `APPROVED`.\n"
    )

    rc, stdout, _ = run_script(project_root, dry_run=True)
    assert rc == 0
    ac = json.loads(stdout)["acceptance_criteria"][0]
    expected = "docs/reviews/wave-1-pe-1.md" if approved else None
    assert ac["reviews"]["pe_approved"] == expected


@pytest.mark.parametrize(
    "review_body",
    [
        pytest.param("## Findings\n\n**Verdict:** APPROVED\n", id="missing"),
        pytest.param(
            "## Review Verdict\n\n**Verdict:** APPROVED_WITH_NOTES\n", id="inexact"
        ),
        pytest.param(
            "## Review Verdict\n\n**Verdict:** APPROVED\n**Verdict:** NEEDS_CHANGES\n",
            id="ambiguous",
        ),
        pytest.param(
            "> ## Review Verdict\n>\n> **Verdict:** APPROVED\n", id="blockquote"
        ),
        pytest.param(
            "```markdown\n## Review Verdict\n\n**Verdict:** APPROVED\n```\n",
            id="fenced-example",
        ),
        pytest.param(
            "- Previous review\n\n  ## Review Verdict\n\n  **Verdict:** APPROVED\n",
            id="list-example",
        ),
        pytest.param(
            "<pre>\n## Review Verdict\n\n**Verdict:** APPROVED\n</pre>\n",
            id="html-pre-example",
        ),
    ],
)
def test_review_approval_requires_exact_unambiguous_field(project_root, wave_review, review_body):
    wave_review.write_text(review_body)

    rc, stdout, _ = run_script(project_root, dry_run=True)
    assert rc == 0
    ac = json.loads(stdout)["acceptance_criteria"][0]
    assert ac["reviews"]["pe_approved"] is None


def test_review_approval_ignores_inline_comment_marker(project_root, wave_review):
    wave_review.write_text(
        "This review discusses the literal `<!--` marker.\n\n"
        "## Review Verdict\n\n**Verdict:** APPROVED\n"
    )

    rc, stdout, _ = run_script(project_root, dry_run=True)
    assert rc == 0
    ac = json.loads(stdout)["acceptance_criteria"][0]
    assert ac["reviews"]["pe_approved"] == "docs/reviews/wave-1-pe-1.md"


class TestBuildProvenance:
    """Tests for provenance assembly."""

    def test_empty_project(self, project_root):
        rc, stdout, _ = run_script(project_root, dry_run=True)
        assert rc == 0
        provenance = json.loads(stdout)
        assert provenance["acceptance_criteria"] == []
        assert provenance["project"] == project_root.name

    def test_spec_only(self, project_root):
        create_spec(project_root, "mvp", ["User can log in", "User can log out"])
        rc, stdout, _ = run_script(project_root, dry_run=True)
        assert rc == 0
        provenance = json.loads(stdout)
        assert len(provenance["acceptance_criteria"]) == 2
        assert provenance["acceptance_criteria"][0]["id"] == "mvp/AC-1"
        assert provenance["acceptance_criteria"][1]["id"] == "mvp/AC-2"
        # Without design/impl/tests, should be unsatisfied
        assert all(ac["status"] == "unsatisfied" for ac in provenance["acceptance_criteria"])

    def test_with_design(self, project_root):
        create_spec(project_root, "mvp", ["User can log in"])
        create_design(project_root, "design-mvp", "mvp")
        rc, stdout, _ = run_script(project_root, dry_run=True)
        assert rc == 0
        provenance = json.loads(stdout)
        assert len(provenance["acceptance_criteria"]) == 1
        ac = provenance["acceptance_criteria"][0]
        assert ac["design"] == "design/design-mvp.md"
        # Still partial/unsatisfied without impl and tests
        assert ac["status"] in ("partial", "unsatisfied")

    def test_writes_provenance_file(self, project_root):
        create_spec(project_root, "mvp", ["User can log in"])
        rc, stdout, _ = run_script(project_root)
        assert rc == 0
        output = json.loads(stdout)
        assert output["success"] is True

        prov_file = project_root / ".state" / "provenance.json"
        assert prov_file.exists()
        provenance = json.loads(prov_file.read_text())
        assert len(provenance["acceptance_criteria"]) == 1

    def test_custom_output_path(self, project_root):
        create_spec(project_root, "mvp", ["User can log in"])
        custom_path = project_root / "custom-provenance.json"
        rc, stdout, _ = run_script(project_root, output_path=custom_path)
        assert rc == 0
        assert custom_path.exists()

    def test_with_dag_and_waves(self, project_root):
        create_spec(project_root, "mvp", ["User can log in"])
        create_design(project_root, "design-mvp", "mvp")
        create_dag(project_root, [
            {"id": "wave-1", "status": "pending", "designs": ["design-mvp"], "depends_on": []},
        ])

        rc, stdout, _ = run_script(project_root, dry_run=True)
        assert rc == 0
        provenance = json.loads(stdout)
        ac = provenance["acceptance_criteria"][0]
        assert ac["implementation"]["wave"] == "wave-1"
        assert provenance["total_waves"] == 1

    def test_multiple_specs(self, project_root):
        create_spec(project_root, "mvp", ["Login works"])
        create_spec(project_root, "feature-001", ["Dashboard loads", "Charts render"])

        rc, stdout, _ = run_script(project_root, dry_run=True)
        assert rc == 0
        provenance = json.loads(stdout)
        assert len(provenance["acceptance_criteria"]) == 3
        ids = [ac["id"] for ac in provenance["acceptance_criteria"]]
        assert "mvp/AC-1" in ids
        assert "feature-001/AC-1" in ids
        assert "feature-001/AC-2" in ids
