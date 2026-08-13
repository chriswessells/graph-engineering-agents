# Session Context — Graph Engineering Agents

**Last updated:** 2026-08-11
**Resume with:** `kiro-cli chat` then say "read file ~/workplace/graph-engineering-agents/session-context.md and let's continue with the agent specification"

---

## What Exists

- **Plan document:** `~/workplace/graph-engineering-agents/agent-graph-plan.md` — complete architecture covering 13 sections
- **Agent file:** `~/.kiro/agents/orchestrator.md` — created with auto model, subagent tools, routing decision tree, review loop protocol, provenance requirements
- **Remaining agents not yet created** — librarian, writer, coder, adversarial-reviewer, adversarial-pe, quality, adversarial-architect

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

### Permissions Model
- Adversarial agents: read everything, write only to docs/reviews/, design/, .state/, ~/workplace/shared/knowledge/ — cannot touch source code
- Coder: writes src/, infra/, .state/dag.json, .state/iterations/ — cannot write to ~/workplace/shared/
- Writer: writes docs/, specs/, adrs/, design/, project.md, ~/workplace/shared/ — cannot write code
- Quality: writes tests/ only, runs test commands, prunes low-priority tests
- Orchestrator: read + subagent only, cannot write or execute
- Librarian: read + web + write to ~/workplace/shared/knowledge/ and lessons/

### Key Design Decisions
- Only critical/high findings block progress; medium/low are documented but do not block
- Quality agent DELETES medium/low tests that don't cover critical/high paths
- Wave initiation files carry forward lessons from prior waves
- Provenance chain is machine-verifiable via `validate-provenance.py`
- Max loop iterations: 5 per review cycle, then escalate to human

---

## What Needs To Be Done Next

### Immediate (scaffolding)
1. Create all 8 agent `.md` files in `~/.kiro/agents/` with full configs (tools, permissions, prompts, skill references, toolsSettings)
2. Create the skill directories and `SKILL.md` files in `~/.kiro/skills/` (~30 skills)
3. Create the deterministic python scripts inside skill `scripts/` directories (~15 scripts)
4. Create the two global steering files: `~/.kiro/steering/agent-graph-routing.md` and `~/.kiro/steering/workspace-conventions.md`
5. Create `~/workplace/shared/` directory structure (knowledge/, lessons/, templates/, projects/)

### Then (validation)
6. Test orchestrator agent can spawn sub-agents with `kiro-cli chat --agent orchestrator`
7. Verify permissions enforcement (adversarial agents blocked from writing code)
8. Run a small end-to-end test: create a trivial spec → design → implement → review cycle
9. Verify provenance script produces valid output

### Resolved Questions
- **Model assignments per agent:**
  - opus-4.6 (auto): orchestrator, adversarial-pe, adversarial-architect
  - sonnet: adversarial-reviewer, coder, writer, quality
  - haiku: librarian
- **Orchestrator prompt strategy:** Full decision tree inline (already implemented in orchestrator.md)

### Open Questions (to decide when resuming)
- Template content for `~/workplace/shared/templates/` — what doc templates do you use?
- Severity classification rubric — what defines critical vs high vs medium vs low for your work?
- Test coverage thresholds — what percentage constitutes "covered" for critical/high paths?

---

## Kiro CLI Specifics Learned This Session

- `kiro-cli 2.17.0` installed at `/home/chris/.local/bin/kiro-cli`
- Agent configs: `.kiro/agents/<name>.md` (project) or `~/.kiro/agents/<name>.md` (global)
- Skills: `~/.kiro/skills/<name>/SKILL.md` with optional `scripts/` subdirectory
- Orchestrator MUST have `"subagent"` in tools array
- `toolsSettings.subagent.availableAgents` and `trustedAgents` control delegation
- Sub-agents inherit steering/MCP/filesystem but get isolated context windows
- Tool tags: read, write, shell, web, subagent, knowledge, todo_list, @mcp, @builtin, *
- Permissions: deny > ask > allow; capabilities include fs_read, fs_write, shell, web_fetch, web_search, mcp, subagent
- Powers don't work natively in CLI — must be installed as skills instead
- Python 3.14.4 and Git 2.53.0 available on this machine
- DAG stages support `loop_to` with trigger strings and max_iterations (1-10, we'll use 5)
