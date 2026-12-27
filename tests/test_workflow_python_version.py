"""Regression checks for the interpreter prerequisite in named workflows."""

import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from tests.test_install_codex import install

RUN_ID = "version-check"
ARTIFACT_ID = "example"
REVIEW_ARTIFACT = "dag-planner/scripts/review-artifact.py"
ENTRY_POINTS = (
    "dag-planner/scripts/approve-dag.py",
    "dag-planner/scripts/generate-dag.py",
    REVIEW_ARTIFACT,
    "dag-planner/scripts/validate-dag.py",
    "provenance-builder/scripts/build-provenance.py",
    "provenance-builder/scripts/publication-status.py",
    "provenance-builder/scripts/record-evidence.py",
    "provenance-builder/scripts/validate-provenance.py",
    "state-update/scripts/append-review-log.py",
    "state-update/scripts/update-wave-status.py",
    "wave-coordinator/scripts/generate-wave-initiation.py",
)
SPEC = (
    "---\n"
    "id: example\n"
    "title: Example specification\n"
    "status: in-review\n"
    "created_at: 2026-12-27T00:00:00Z\n"
    "---\n"
    "\n"
    "## Acceptance Criteria\n"
    "\n"
    "- [ ] AC-1: Return an artifact identity.\n"
)


@pytest.fixture(scope="module")
def python39():
    for candidate in ("/usr/bin/python3", shutil.which("python3.9")):
        if not candidate:
            continue
        try:
            probe = subprocess.run(
                [
                    candidate,
                    "-c",
                    "import json, sys; print(json.dumps([sys.executable, sys.version_info[:3]]))",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
        except (OSError, subprocess.CalledProcessError):
            continue
        executable, version = json.loads(probe.stdout)
        if version[:2] == [3, 9]:
            return executable, ".".join(map(str, version))
    pytest.skip("Python 3.9 is unavailable")


@pytest.fixture
def identity_checkout(tmp_path):
    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / f"{ARTIFACT_ID}.md").write_bytes(SPEC.encode("utf-8"))
    return tmp_path


@pytest.fixture
def installed_skills(repo_root, tmp_path):
    target = tmp_path / "installed project"
    target.mkdir()
    result = install(repo_root, target)
    assert result.returncode == 0, result.stderr
    return target / ".agents/skills"


def run_entry_point(executable, scripts, entry_point, checkout, *args):
    return subprocess.run(
        [
            executable, "-B", scripts / entry_point,
            "--project-root", checkout, "--run", RUN_ID, *args,
        ],
        cwd=checkout,
        capture_output=True,
        text=True,
    )


def assert_runtime_error(result, executable, version):
    assert result.returncode != 0
    assert "Python 3.12+" in result.stderr
    assert version in result.stderr
    assert executable in result.stderr
    assert any(term in result.stderr.lower() for term in ("path", "use ", "select "))
    assert "Traceback" not in result.stderr + result.stdout


@pytest.mark.parametrize("entry_point", ENTRY_POINTS)
def test_named_entry_points_reject_python_39(repo_root, tmp_path, python39, entry_point):
    executable, version = python39
    result = run_entry_point(executable, repo_root / "skills", entry_point, tmp_path)
    assert_runtime_error(result, executable, version)
    assert not (tmp_path / ".state").exists()


@pytest.mark.parametrize("existing_state", [False, True], ids=["fresh", "existing"])
def test_artifact_identity_failure_leaves_state_unchanged(
    repo_root, identity_checkout, python39, existing_state
):
    state = identity_checkout / ".state"
    state_file = state / "runs" / RUN_ID / "dag.json"
    contents = b'{"status":"approved"}\n'
    if existing_state:
        state_file.parent.mkdir(parents=True)
        state_file.write_bytes(contents)
        before_mtime = state_file.stat().st_mtime_ns

    executable, version = python39
    result = run_entry_point(
        executable, repo_root / "skills", REVIEW_ARTIFACT, identity_checkout,
        "--kind", "spec", "--artifact-id", ARTIFACT_ID,
    )
    assert_runtime_error(result, executable, version)
    if existing_state:
        assert sorted(state.rglob("*")) == [state / "runs", state_file.parent, state_file]
        assert state_file.read_bytes() == contents
        assert state_file.stat().st_mtime_ns == before_mtime
    else:
        assert not state.exists()


def test_installed_artifact_identity_succeeds_with_supported_python(
    installed_skills, identity_checkout
):
    result = run_entry_point(
        sys.executable, installed_skills, REVIEW_ARTIFACT, identity_checkout,
        "--kind", "spec", "--artifact-id", ARTIFACT_ID,
    )
    assert result.returncode == 0, result.stderr
    reviewed = SPEC.replace("status: in-review", "status: <reviewed>", 1).encode("utf-8")
    digest = hashlib.sha256(reviewed).hexdigest()
    review_path = (
        f".state/runs/{RUN_ID}/reviews/artifact-approvals/spec/{ARTIFACT_ID}/"
        f"adversarial-reviewer-{digest}.md"
    )
    assert json.loads(result.stdout) == {
        "success": True,
        "run_id": RUN_ID,
        "artifact_kind": "spec",
        "artifact_id": ARTIFACT_ID,
        "artifact_digest": digest,
        "review_paths": {"adversarial-reviewer": review_path},
    }
    assert not (identity_checkout / ".state").exists()


def test_installed_cross_skill_entry_point_rejects_python_39(
    installed_skills, identity_checkout, python39
):
    executable, version = python39
    result = run_entry_point(
        executable, installed_skills, "provenance-builder/scripts/publication-status.py",
        identity_checkout,
    )
    assert_runtime_error(result, executable, version)
    assert not (identity_checkout / ".state").exists()


@pytest.mark.parametrize(
    "guide", [
        "graph-orchestrator/SKILL.md",
        "dag-planner/named-runs.md",
        "dag-planner/artifact-approvals.md",
    ]
)
def test_installed_guides_show_interpreter_selection(installed_skills, guide):
    content = (installed_skills / guide).read_text(encoding="utf-8")
    assert "3.12" in content
    if guide == "dag-planner/artifact-approvals.md":
        assert "](named-runs.md#select-a-python-interpreter)" in content
        assert '"$WORKFLOW_PYTHON" "$DAG_SKILL/scripts/review-artifact.py"' in content
    else:
        assert '"$WORKFLOW_PYTHON" --version' in content
    if guide == "dag-planner/named-runs.md":
        assert '"$WORKFLOW_PYTHON" "$SKILLS_DIR/$script_path"' in content
