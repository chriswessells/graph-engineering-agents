"""Check that the Codex bundle works from a separate checkout."""

import subprocess
import sys
import tomllib
from pathlib import Path
from runpy import run_path


def install(repo_root, target, *options):
    return subprocess.run(
        [sys.executable, repo_root / "scripts/install-codex.py", target, *options],
        capture_output=True,
        text=True,
    )


def test_install_codex_bundle(repo_root, tmp_path):
    target = tmp_path / "project with spaces"
    target.mkdir()
    config = target / ".codex/config.toml"
    config.parent.mkdir()
    config.write_text("[agents]\nmax_concurrent_threads_per_session = 3\n")

    preview = install(repo_root, target, "--dry-run")
    assert preview.returncode == 0, preview.stderr
    assert "Would add .codex/agents/coder.toml" in preview.stdout
    assert not (target / ".agents").exists()

    result = install(repo_root, target)
    assert result.returncode == 0, result.stderr
    assert config.read_text() == "[agents]\nmax_concurrent_threads_per_session = 3\n"

    agent_files = list((target / ".codex/agents").glob("*.toml"))
    expected_roles = {path.stem for path in (repo_root / "agents").glob("*.md")}
    assert {path.stem for path in agent_files} == expected_roles - {"orchestrator"}
    for agent_file in agent_files:
        agent = tomllib.loads(agent_file.read_text())
        assert agent["name"] == agent_file.stem
        assert agent["description"] and agent["developer_instructions"]

    dest_skills = target / ".agents/skills"
    shared_skills = {path.parent.name for path in (repo_root / "skills").glob("*/SKILL.md")}
    assert {path.parent.name for path in dest_skills.glob("*/SKILL.md")} == (
        shared_skills | {"graph-orchestrator"}
    )
    for source in (repo_root / "skills").glob("*/scripts/*.py"):
        installed = dest_skills / source.relative_to(repo_root / "skills")
        assert installed.is_file() and not installed.is_symlink()
        assert installed.read_bytes() == source.read_bytes()

    review_protocol = dest_skills / "graph-orchestrator/references/steering/review-protocol.md"
    assert review_protocol.read_bytes() == (repo_root / "steering/review-protocol.md").read_bytes()
    repeat = install(repo_root, target)
    assert repeat.returncode == 0, repeat.stderr
    assert "already installed" in repeat.stdout


def test_global_install_codex_bundle(repo_root, tmp_path, monkeypatch, capsys):
    script = repo_root / "scripts/install-codex.py"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(sys, "argv", [str(script), "--global", "--dry-run"])

    run_path(str(script), run_name="__main__")

    assert "Would add .codex/agents/coder.toml" in capsys.readouterr().out
    assert not list(tmp_path.iterdir())

    monkeypatch.setattr(sys, "argv", [str(script), "--global"])
    run_path(str(script), run_name="__main__")

    assert (tmp_path / ".codex/agents/coder.toml").is_file()
    skills = tmp_path / ".agents/skills"
    assert (skills / "graph-orchestrator/SKILL.md").is_file()
    assert (skills / "spec-format/scripts/validate-spec.py").is_file()
    assert not (tmp_path / ".codex/config.toml").exists()


def test_install_stops_before_copying_on_conflict(repo_root, tmp_path):
    coder_file = tmp_path / ".codex/agents/coder.toml"
    coder_file.parent.mkdir(parents=True)
    coder_file.write_text('name = "custom-coder"\n')

    result = install(repo_root, tmp_path)

    assert result.returncode == 1
    assert ".codex/agents/coder.toml" in result.stderr
    assert coder_file.read_text() == 'name = "custom-coder"\n'
    assert list(coder_file.parent.iterdir()) == [coder_file]
    assert not (tmp_path / ".agents").exists()


def test_install_rejects_symlinked_destination(repo_root, tmp_path):
    target = tmp_path / "target"
    external = tmp_path / "external"
    target.mkdir()
    external.mkdir()
    (target / ".agents").symlink_to(external, target_is_directory=True)

    result = install(repo_root, target)

    assert result.returncode == 1
    assert ".agents" in result.stderr
    assert not list(external.iterdir())
    assert not (target / ".codex").exists()
