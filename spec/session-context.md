# Session Context — Graph Engineering Agents

**Last updated:** 2026-08-12
**Resume with:** `kiro-cli chat` from `~/workspace/graph-engineering-agents/` then say "read the current directory to understand what we are designing"

---

## What Exists

- **Repository:** https://github.com/chriswessells/graph-engineering-agents (MIT license)
- **Plan document:** `spec/agent-graph-plan.md` — complete architecture covering 14 sections
- **Session context:** `spec/session-context.md` — this file
- **8 agent files:** `agents/*.md` — orchestrator, librarian, writer, coder, adversarial-reviewer, adversarial-pe, adversarial-architect, quality (all v3 format)
- **10 skills:** `skills/*/SKILL.md` — dag-planner, provenance-builder, wave-coordinator, state-update, spec-format, design-format, severity-classification, critique-framework, testing-strategy, coding-standards
- **11 Python scripts:** Deterministic scripts for state management, DAG, provenance, and scaffolding
- **6 steering files:** `steering/*.md` — project-conventions, review-protocol, coding-standards, spec-format, provenance-rules, dag-format
- **Install script:** `scripts/install.sh` with --dry-run, --backup, --force
- **Test suite:** 117 pytest tests passing (state, DAG, provenance, agent frontmatter validation)

---

## What's Been Decided

### Architecture
- 8 agents: orchestrator, librarian, writer, coder, adversarial-reviewer, adversarial-pe, quality, adversarial-architect
- Hub-and-spoke DAG with orchestrator as sole coordinator
- Two workflow modes: technical (spec-based, `~/workplace/<project>/`) and non-technical (research/writing, `~/workplace/shared/`)

### Technical Workflow (5 phases)
1. **Spec** — writer creates MVP + feature specs with acceptance criteria; adversarial-reviewer loops until no critical/high
2. **Design** — coder designs from approved specs; adversarial-pe + architect loop until no critical/high
3. **DAG** — orchestrator creates parallel wave plan; architect reviews
4. **Wave execution** — autonomous loop per wave: implement → test → review → resolve (max 5 iterations)
5. **Provenance** — orchestrator proves every AC traces through spec → design → code → test → review

### Context Strategy
- Skills-first (on-demand loaded, frees context for actual work)
- Deterministic python/shell scripts inside skills for consistent outputs (state mutations, provenance validation, scaffolding)
- No MCP tools unless strictly necessary
- Each agent explicitly references only needed steering/skills via `resources:` (no auto-inheritance on CLI)

### Permissions Model (Dual-Layer)
- **Layer 1 (Primary — v2+v3):** `tools` array controls tool visibility. Adversarial agents get `["read"]` only.
- **Layer 2 (Secondary — v3 only):** `permissions.rules` for fine-grained path/command restrictions within allowed tools.
- Adversarial agents: `tools: ["read"]` — physically cannot invoke write/shell. Additional permissions for writing review docs (v3).
- Coder: `tools: ["read", "write", "shell"]` — permissions restrict to src/, infra/, design/, .state/ paths
- Writer: `tools: ["read", "write"]` — permissions restrict to docs/, specs/, adrs/, *.md paths
- Quality: `tools: ["read", "write", "shell"]` — permissions restrict to tests/ and test commands only
- Orchestrator: `tools: ["read", "subagent", "todo_list"]` — fs_write and shell denied via permissions
- Librarian: `tools: ["read", "web", "knowledge"]` — write restricted to shared knowledge base

### Key Design Decisions
- Only critical/high findings block progress; medium/low are documented but do not block
- Quality agent DELETES medium/low tests that don't cover critical/high paths
- Wave initiation files carry forward lessons from prior waves
- Provenance chain is machine-verifiable via `validate-provenance.py`
- Max loop iterations: 5 per review cycle, then escalate to human
- Agent format: Markdown (.md) with YAML frontmatter for v3 engine
- Subagent config key: `toolsSettings.subagent` (not `toolsSettings.crew`)

---

## Kiro CLI v3 Research Findings (2026-08-12)

### Binary Version
- `kiro-cli 2.18.0` installed at `/home/chris/.local/bin/kiro-cli`
- v2 is default engine; v3 is opt-in via `--v3` or `--agent-engine v3`

### Agent Format (v3)
- **File:** `.md` with YAML frontmatter (body = system prompt)
- **Location:** `~/.kiro/agents/<name>.md` (global) or `.kiro/agents/<name>.md` (workspace)
- **Validation:** `kiro-cli agent validate` only works on JSON; MD format requires running on v3 engine to verify
- **All fields optional;** minimal valid is empty frontmatter + body

### Tool Tags
`read`, `write`, `shell`, `web`, `subagent`, `knowledge`, `todo_list`, `@mcp`, `@builtin`, `@<server>`, `@<server>/<tool>`, `*`

### Permissions (v3 only)
```yaml
permissions:
  rules:
    - capability: <fs_read|fs_write|shell|web_fetch|web_search|mcp|subagent>
      match: ["glob patterns"]
      exclude: ["exemption patterns"]
      effect: <allow|ask|deny>
```
- Priority: deny > ask > allow
- **⚠️ Silently ignored on v2 engine**

### Skills
- `SKILL.md` with `name` + `description` in frontmatter (both required)
- `scripts/` directory for deterministic executables
- Must be declared in agent `resources:` with `skill://` URI (no auto-loading for custom agents)
- Loading: metadata at startup → full body on-demand → scripts only when agent invokes via shell

### Steering
- `.kiro/steering/*.md` files
- **CLI limitation:** Inclusion modes (`fileMatch`, `manual`, `auto`) are NOT supported — all load automatically
- **Workaround:** Custom agents must explicitly list steering in `resources:` (they don't auto-inherit)

### Subagent / Multi-Agent
- Config key: `toolsSettings.subagent.availableAgents` and `trustedAgents` (supports globs)
- **No sub-subagents** (recursion prohibited)
- **Isolated context windows** (shared filesystem, isolated conversation)
- **Fail-fast** on stage failure
- `loop_to` with `target`, `trigger` (min 4 chars), `max_iterations` (1-10)
- Review loops: trigger text in output causes re-execution of target stage

### Models
- `claude-opus-4.6` — complex reasoning (orchestrator, adversarial-pe, adversarial-architect)
- `claude-sonnet-4` — implementation/writing (writer, coder, adversarial-reviewer, quality)
- `claude-haiku-4.5` — fast retrieval (librarian)
- `auto` — server-side selection
- Override: `--model` flag, `/model` command, or per-stage in subagent

### V3-Specific Features
- `permissions` field (capability-based access control)
- `excludedTools` (remove tools from broad tags)
- Markdown agent format (YAML frontmatter + body as prompt)
- `skill://` resource URIs
- `includeMcpJson` (auto-include workspace MCP servers)
- `welcomeMessage` (custom greeting)
- `includePowers` (IDE powers integration)

### Migration Required (existing orchestrator.md)
- ❌ `skills` as top-level array → ✅ `resources` with `skill://` prefix
- ❌ `permissions` as flat array → ✅ `permissions: { rules: [...] }` format
- ❌ `toolsSettings.crew` → ✅ `toolsSettings.subagent`

### Known Risks
| Risk | Mitigation |
|------|------------|
| `permissions` ignored on v2 | Don't give adversarial agents `write` in tools array |
| MD format not validated | Test each agent with `--v3` after creation |
| `excludedTools` v3-only | Use explicit tool lists, not `*` |
| No sub-subagents | All delegation through orchestrator |
| Steering auto-loads on CLI | Explicit `resources:` per agent only |
| `allowedTools` may not work on v3/KAS | Use `trustedAgents` instead |

---

## What Needs To Be Done Next

### Immediate (Phase 2)
1. ~~End-to-end validation with live `kiro-cli chat --agent orchestrator --v3`~~ ✅ (all 8 agents load, skills activate on-demand, permissions communicated)
2. Verify subagent delegation works (orchestrator spawns one sub-agent)
3. Verify permissions enforcement (adversarial agents blocked from writing code)
4. Run a small end-to-end test: create a trivial spec → design → implement → review cycle
5. Create remaining ~20 skills (advanced patterns, optimization-focused)
6. Create `~/workplace/shared/` directory structure (knowledge/, lessons/, templates/, projects/)
7. Non-technical workflow mode validation

### Phase 1 Completed ✅
- ~~Deep research on Kiro CLI v3 agent configuration~~ ✅
- ~~Fix existing orchestrator.md~~ ✅ (rebuilt from scratch in v3 format)
- ~~Create remaining 7 agent `.md` files~~ ✅
- ~~Create skill directories and `SKILL.md` files~~ ✅ (10 skills, Phase 1 set)
- ~~Create deterministic python scripts~~ ✅ (11 scripts)
- ~~Create steering files~~ ✅ (6 files)
- ~~Create install script~~ ✅
- ~~Test suite~~ ✅ (117 tests passing)

### Resolved Questions
- **Model assignments per agent:** opus-4.6 (orchestrator, adversarial-pe, adversarial-architect), sonnet (writer, coder, adversarial-reviewer, quality), haiku (librarian)
- **Orchestrator prompt strategy:** Full decision tree inline
- **Agent format:** Markdown (.md) with YAML frontmatter for v3
- **Subagent config:** `toolsSettings.subagent` with `availableAgents` and `trustedAgents`
- **Permissions strategy:** Dual-layer (tools array primary, permissions.rules secondary)
- **Steering strategy:** Per-agent explicit `resources:` references (no auto-inheritance)

### Open Questions (to decide when resuming)
- Template content for `~/workplace/shared/templates/` — what doc templates do you use?
- Severity classification rubric — what defines critical vs high vs medium vs low for your work?
- Test coverage thresholds — what percentage constitutes "covered" for critical/high paths?
- Whether to start with JSON (validated) or MD (readable) format for initial agent creation
- System prompt content for each agent (the body of each .md file)

---

## Environment

- **OS:** Linux
- **Kiro CLI:** 2.18.0 (`/home/chris/.local/bin/kiro-cli`)
- **Python:** 3.14.4
- **Git:** 2.53.0
- **GitHub CLI:** available (`/usr/bin/gh`)
- **Repository:** `~/workspace/graph-engineering-agents/` → `github.com/chriswessells/graph-engineering-agents`
