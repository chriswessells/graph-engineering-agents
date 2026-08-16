"""Tests for skills/provenance-builder/scripts/validate-provenance.py"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "skills" / "provenance-builder" / "scripts" / "validate-provenance.py"


def run_script(project_root, provenance_file=None, wave=None):
    """Run validate-provenance.py and return (returncode, parsed_output)."""
    cmd = [sys.executable, str(SCRIPT), "--project-root", str(project_root)]
    if provenance_file:
        cmd.extend(["--provenance-file", str(provenance_file)])
    if wave is not None:
        cmd.extend(["--wave", str(wave)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    try:
        output = json.loads(result.stdout)
    except json.JSONDecodeError:
        output = {"raw_stdout": result.stdout, "raw_stderr": result.stderr}
    return result.returncode, output


def write_provenance(project_root, provenance):
    """Write provenance.json file."""
    prov_file = project_root / ".state" / "provenance.json"
    prov_file.parent.mkdir(parents=True, exist_ok=True)
    prov_file.write_text(json.dumps(provenance))
    return prov_file


def create_project_files(project_root, spec="specs/mvp.md", design="design/design-mvp.md",
                          impl_files=None, test_files=None, review_files=None):
    """Create project files for a complete provenance chain."""
    if spec:
        p = project_root / spec
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nid: mvp\n---\n\n- [ ] AC-1: Test\n")
    if design:
        p = project_root / design
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nid: design-mvp\nspec: mvp\n---\n\n# Design\n")
    for f in (impl_files or []):
        p = project_root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("// implementation\n")
    for f in (test_files or []):
        p = project_root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("// test\n")
    for f in (review_files or []):
        p = project_root / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("APPROVED\n")


class TestCompleteProvenance:
    """Tests for fully satisfied provenance chains."""

    def test_complete_chain(self, project_root):
        create_project_files(
            project_root,
            impl_files=["src/auth/login.ts"],
            test_files=["tests/auth/login.test.ts"],
            review_files=["docs/reviews/wave-1-pe-final.md"],
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [{
                "id": "mvp/AC-1",
                "spec": "specs/mvp.md",
                "design": "design/design-mvp.md",
                "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                "tests": {"files": ["tests/auth/login.test.ts"], "result": "pass", "coverage": "95%"},
                "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md", "arch_approved": None},
                "status": "satisfied",
            }],
        }
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 0
        assert output["verdict"] == "COMPLETE"
        assert output["fully_traced"] == 1
        assert output["total_acs"] == 1

    def test_multiple_acs_all_satisfied(self, project_root):
        create_project_files(
            project_root,
            impl_files=["src/auth/login.ts", "src/auth/session.ts"],
            test_files=["tests/auth/login.test.ts", "tests/auth/session.test.ts"],
            review_files=["docs/reviews/wave-1-pe-final.md"],
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [
                {
                    "id": "mvp/AC-1",
                    "spec": "specs/mvp.md",
                    "design": "design/design-mvp.md",
                    "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                    "tests": {"files": ["tests/auth/login.test.ts"], "result": "pass", "coverage": "95%"},
                    "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                    "status": "satisfied",
                },
                {
                    "id": "mvp/AC-2",
                    "spec": "specs/mvp.md",
                    "design": "design/design-mvp.md",
                    "implementation": {"wave": "wave-1", "files": ["src/auth/session.ts"], "commit": "def"},
                    "tests": {"files": ["tests/auth/session.test.ts"], "result": "pass", "coverage": "90%"},
                    "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                    "status": "satisfied",
                },
            ],
        }
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 0
        assert output["verdict"] == "COMPLETE"
        assert output["fully_traced"] == 2


class TestIncompleteProvenance:
    """Tests for incomplete provenance chains."""

    def test_missing_implementation_files(self, project_root):
        create_project_files(
            project_root,
            impl_files=[],  # No implementation files
            test_files=["tests/auth/login.test.ts"],
            review_files=["docs/reviews/wave-1-pe-final.md"],
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [{
                "id": "mvp/AC-1",
                "spec": "specs/mvp.md",
                "design": "design/design-mvp.md",
                "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                "tests": {"files": ["tests/auth/login.test.ts"], "result": "pass"},
                "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                "status": "satisfied",
            }],
        }
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INCOMPLETE"
        assert "mvp/AC-1" in output["missing_implementation"]

    def test_tests_not_passing(self, project_root):
        create_project_files(
            project_root,
            impl_files=["src/auth/login.ts"],
            test_files=["tests/auth/login.test.ts"],
            review_files=["docs/reviews/wave-1-pe-final.md"],
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [{
                "id": "mvp/AC-1",
                "spec": "specs/mvp.md",
                "design": "design/design-mvp.md",
                "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                "tests": {"files": ["tests/auth/login.test.ts"], "result": "fail"},
                "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                "status": "satisfied",
            }],
        }
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INCOMPLETE"
        assert "mvp/AC-1" in output["missing_tests"]

    def test_missing_reviews(self, project_root):
        create_project_files(
            project_root,
            impl_files=["src/auth/login.ts"],
            test_files=["tests/auth/login.test.ts"],
            review_files=[],  # No review files
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [{
                "id": "mvp/AC-1",
                "spec": "specs/mvp.md",
                "design": "design/design-mvp.md",
                "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                "tests": {"files": ["tests/auth/login.test.ts"], "result": "pass"},
                "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                "status": "satisfied",
            }],
        }
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INCOMPLETE"
        assert "mvp/AC-1" in output["missing_reviews"]

    def test_missing_spec_file(self, project_root):
        # Don't create spec file
        create_project_files(
            project_root, spec=None,
            design="design/design-mvp.md",
            impl_files=["src/auth/login.ts"],
            test_files=["tests/auth/login.test.ts"],
            review_files=["docs/reviews/wave-1-pe-final.md"],
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [{
                "id": "mvp/AC-1",
                "spec": "specs/mvp.md",
                "design": "design/design-mvp.md",
                "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                "tests": {"files": ["tests/auth/login.test.ts"], "result": "pass"},
                "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                "status": "satisfied",
            }],
        }
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INCOMPLETE"


class TestEdgeCases:
    """Tests for edge cases."""

    def test_missing_provenance_file(self, project_root):
        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INCOMPLETE"

    def test_empty_provenance(self, project_root):
        provenance = {"project": "test", "acceptance_criteria": []}
        write_provenance(project_root, provenance)

        rc, output = run_script(project_root)
        assert rc == 1
        assert output["verdict"] == "INCOMPLETE"
        assert output["total_acs"] == 0

    def test_wave_filter(self, project_root):
        create_project_files(
            project_root,
            impl_files=["src/auth/login.ts"],
            test_files=["tests/auth/login.test.ts"],
            review_files=["docs/reviews/wave-1-pe-final.md"],
        )
        provenance = {
            "project": "test",
            "acceptance_criteria": [
                {
                    "id": "mvp/AC-1",
                    "spec": "specs/mvp.md",
                    "design": "design/design-mvp.md",
                    "implementation": {"wave": "wave-1", "files": ["src/auth/login.ts"], "commit": "abc"},
                    "tests": {"files": ["tests/auth/login.test.ts"], "result": "pass"},
                    "reviews": {"pe_approved": "docs/reviews/wave-1-pe-final.md"},
                    "status": "satisfied",
                },
                {
                    "id": "feature-001/AC-1",
                    "spec": "specs/feature-001.md",
                    "design": "design/design-feature-001.md",
                    "implementation": {"wave": "wave-2", "files": [], "commit": None},
                    "tests": {"files": [], "result": "pending"},
                    "reviews": {},
                    "status": "unsatisfied",
                },
            ],
        }
        write_provenance(project_root, provenance)

        # Filter to wave 1 only — should be complete
        rc, output = run_script(project_root, wave=1)
        assert rc == 0
        assert output["verdict"] == "COMPLETE"
        assert output["total_acs"] == 1
