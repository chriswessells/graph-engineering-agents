"""Tests that validate all agent files have correct YAML frontmatter and valid cross-references."""

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parent.parent
AGENTS_DIR = REPO_ROOT / "agents"
SKILLS_DIR = REPO_ROOT / "skills"
STEERING_DIR = REPO_ROOT / "steering"

REQUIRED_FIELDS = {"name", "description", "model", "tools"}
VALID_MODELS = {"claude-opus-4.6", "claude-sonnet-4", "claude-haiku-4.5", "auto"}
VALID_TOOL_TAGS = {"read", "write", "shell", "web", "subagent", "knowledge", "todo_list", "*"}


def parse_agent_frontmatter(file_path: Path) -> dict:
    """Parse YAML frontmatter from an agent .md file.
    
    Simple YAML parser that handles top-level scalar and list values.
    """
    content = file_path.read_text()
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    assert match, f"{file_path.name}: Missing YAML frontmatter"
    
    raw = match.group(1)
    frontmatter = {}
    current_key = None
    
    for line in raw.split("\n"):
        stripped = line.strip()
        
        # Skip empty lines and comments
        if not stripped or stripped.startswith("#"):
            continue
        
        # Check if this is a list item (starts with "- " at some indent level)
        list_match = re.match(r"^(\s+)-\s+(.*)", line)
        if list_match and current_key is not None:
            item = list_match.group(2).strip().strip("\"'")
            if item:  # Skip empty items
                if not isinstance(frontmatter.get(current_key), list):
                    frontmatter[current_key] = []
                frontmatter[current_key].append(item)
            continue
        
        # Check if this is a top-level key (no leading whitespace)
        key_match = re.match(r"^(\w[\w-]*):\s*(.*)", line)
        if key_match:
            key = key_match.group(1)
            value = key_match.group(2).strip()
            
            if value == "" or value == "[]":
                # Will be filled by subsequent list items, or empty
                frontmatter[key] = []
                current_key = key
            elif value.startswith("[") and value.endswith("]"):
                # Inline list: [item1, item2]
                items = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
                frontmatter[key] = items
                current_key = None
            elif value.startswith('"') and value.endswith('"'):
                frontmatter[key] = value[1:-1]
                current_key = None
            elif value.startswith("'") and value.endswith("'"):
                frontmatter[key] = value[1:-1]
                current_key = None
            else:
                frontmatter[key] = value
                current_key = None
        elif line.startswith(" ") or line.startswith("\t"):
            # Indented content that's not a list item — nested structure, skip
            continue
        else:
            current_key = None
    
    return frontmatter


def get_agent_files():
    """Get all agent .md files."""
    return sorted(AGENTS_DIR.glob("*.md"))


def extract_resources(file_path: Path) -> list[str]:
    """Extract resource URIs from agent frontmatter."""
    content = file_path.read_text()
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return []
    
    raw = match.group(1)
    resources = []
    in_resources = False
    
    for line in raw.split("\n"):
        if line.strip() == "resources:":
            in_resources = True
            continue
        if in_resources:
            if line.strip().startswith("- "):
                uri = line.strip()[2:].strip().strip("\"'")
                resources.append(uri)
            elif not line.startswith(" ") and not line.startswith("\t") and line.strip():
                break
    
    return resources


class TestAllAgentsExist:
    """Verify all 8 expected agents exist."""

    EXPECTED_AGENTS = [
        "orchestrator",
        "librarian",
        "writer",
        "coder",
        "adversarial-reviewer",
        "adversarial-pe",
        "adversarial-architect",
        "quality",
    ]

    def test_all_agents_present(self):
        agent_names = [f.stem for f in get_agent_files()]
        for expected in self.EXPECTED_AGENTS:
            assert expected in agent_names, f"Missing agent file: {expected}.md"

    def test_no_extra_agents(self):
        agent_names = [f.stem for f in get_agent_files()]
        for name in agent_names:
            assert name in self.EXPECTED_AGENTS, f"Unexpected agent file: {name}.md"


class TestFrontmatterStructure:
    """Verify frontmatter has required fields and valid values."""

    @pytest.fixture(params=get_agent_files(), ids=lambda f: f.stem)
    def agent_file(self, request):
        return request.param

    def test_has_required_fields(self, agent_file):
        fm = parse_agent_frontmatter(agent_file)
        for field in REQUIRED_FIELDS:
            assert field in fm, f"{agent_file.name}: Missing required field '{field}'"

    def test_model_is_valid(self, agent_file):
        fm = parse_agent_frontmatter(agent_file)
        assert fm.get("model") in VALID_MODELS, (
            f"{agent_file.name}: Invalid model '{fm.get('model')}'"
        )

    def test_tools_are_valid(self, agent_file):
        fm = parse_agent_frontmatter(agent_file)
        tools = fm.get("tools", [])
        if isinstance(tools, str):
            tools = [tools]
        tools = [t for t in tools if t]  # Filter empty strings from parser
        assert len(tools) > 0, f"{agent_file.name}: No tools defined"
        for tool in tools:
            assert tool in VALID_TOOL_TAGS, (
                f"{agent_file.name}: Invalid tool tag '{tool}'"
            )

    def test_has_system_prompt_body(self, agent_file):
        content = agent_file.read_text()
        # After the frontmatter, there should be substantial content
        parts = content.split("---", 2)
        assert len(parts) >= 3, f"{agent_file.name}: No body after frontmatter"
        body = parts[2].strip()
        assert len(body) > 100, (
            f"{agent_file.name}: System prompt body too short ({len(body)} chars)"
        )


class TestResourceReferences:
    """Verify all skill:// and file:// references point to existing files."""

    @pytest.fixture(params=get_agent_files(), ids=lambda f: f.stem)
    def agent_file(self, request):
        return request.param

    def test_skill_references_exist(self, agent_file):
        resources = extract_resources(agent_file)
        for uri in resources:
            if uri.startswith("skill://"):
                # skill://.kiro/skills/<name>/SKILL.md → skills/<name>/SKILL.md
                rel_path = uri.replace("skill://.kiro/", "")
                full_path = REPO_ROOT / rel_path
                assert full_path.exists(), (
                    f"{agent_file.name}: Skill reference not found: {uri} "
                    f"(expected at {full_path})"
                )

    def test_steering_references_exist(self, agent_file):
        resources = extract_resources(agent_file)
        for uri in resources:
            if uri.startswith("file://"):
                # file://.kiro/steering/<name>.md → steering/<name>.md
                rel_path = uri.replace("file://.kiro/", "")
                full_path = REPO_ROOT / rel_path
                assert full_path.exists(), (
                    f"{agent_file.name}: Steering reference not found: {uri} "
                    f"(expected at {full_path})"
                )


class TestModelAssignments:
    """Verify model assignments match the architecture spec."""

    def test_orchestrator_uses_opus(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "orchestrator.md")
        assert fm["model"] == "claude-opus-4.6"

    def test_adversarial_pe_uses_opus(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "adversarial-pe.md")
        assert fm["model"] == "claude-opus-4.6"

    def test_adversarial_architect_uses_opus(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "adversarial-architect.md")
        assert fm["model"] == "claude-opus-4.6"

    def test_writer_uses_sonnet(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "writer.md")
        assert fm["model"] == "claude-sonnet-4"

    def test_coder_uses_sonnet(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "coder.md")
        assert fm["model"] == "claude-sonnet-4"

    def test_adversarial_reviewer_uses_sonnet(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "adversarial-reviewer.md")
        assert fm["model"] == "claude-sonnet-4"

    def test_quality_uses_sonnet(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "quality.md")
        assert fm["model"] == "claude-sonnet-4"

    def test_librarian_uses_haiku(self):
        fm = parse_agent_frontmatter(AGENTS_DIR / "librarian.md")
        assert fm["model"] == "claude-haiku-4.5"
