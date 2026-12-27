# Graph Engineering Agents

A multi-agent orchestration system for Codex and [Kiro CLI](https://github.com/aws/kiro-cli). It coordinates the software development lifecycle through specialized agents arranged in a hub-and-spoke DAG (Directed Acyclic Graph).

## Use with Codex

For this checkout, open the repository in the Codex desktop app or start
`codex` from its root. The primary session is the orchestrator when you invoke
`$graph-orchestrator`. It can delegate to seven custom roles under
`.codex/agents/`. The roles inherit the session model by default. Codex discovers
the orchestration skill and the ten shared skills under `.agents/skills/`.
Use a trusted local project so Codex loads the project configuration.

To use the workflow in another project, run these commands from this checkout,
then open a fresh Codex session in the target project:

```bash
python3 scripts/install-codex.py /path/to/target-project --dry-run
python3 scripts/install-codex.py /path/to/target-project
```

To make the workflow available across your local Codex projects, install it
once for your user account:

```bash
python3 scripts/install-codex.py --global --dry-run
python3 scripts/install-codex.py --global
```

Global mode copies roles to `~/.codex/agents/` and skills, scripts, and steering
references to `~/.agents/skills/`. Open a fresh Codex session in the project
where you want to use `$graph-orchestrator`. Rerun either install command to
add missing bundle files and overwrite changed bundle files, including local
edits to those files. By default, the installer skips identical files. Add
`--force` to either install command to reinstall every bundled file, including
identical copies. Both modes reject symlinks and incompatible path types
before copying. Combine `--force` with `--dry-run` to preview a full reinstall.

Try a delegation smoke test:

> Use $graph-orchestrator for a focused documentation review. Spawn the
> adversarial-reviewer custom agent to review README.md. Return its verdict and
> findings. Leave files untouched.

For an implementation, ask Codex to use `$graph-orchestrator` for the full
specification, design, DAG, implementation, review, and provenance workflow.
Use a parent session with workspace write access for implementation. If a
review needs an enforced read-only boundary, run it in a separate read-only
session. Codex subagents inherit the parent's sandbox and approvals. The role
files define editing boundaries as instructions. See the official
[Codex subagent guide](https://developers.openai.com/codex/subagents).

## Run one issue in an existing checkout

Give each issue a run ID and select the approved specs and designs for that issue. Pass `--run <id>` throughout planning, execution, and evidence validation. To resume, use the same ID with the planner and omit the selection flags. [Issue-scoped workflow guide](skills/dag-planner/named-runs.md)

For an opt-in live verification wave, check the intended provider session before collecting evidence. [Provider readiness guide](skills/dag-planner/provider-readiness.md)

## Overview

This project defines an 8-agent architecture where a central orchestrator delegates work to specialized agents, each with strict role boundaries, permissions, and adversarial review loops. The system operates autonomously within defined guardrails, escalating to a human only when review loops exhaust their iteration budget.

## Agents and Kiro models

| Agent | Role | Model |
|-------|------|-------|
| **Orchestrator** | Task decomposition, delegation, provenance tracking | opus-4.6 |
| **Librarian** | Knowledge retrieval, indexing, research | haiku-4.5 |
| **Writer** | Specs, docs, ADRs, READMEs | sonnet-4 |
| **Coder** | Implementation, design authoring | sonnet-4 |
| **Adversarial Reviewer** | Document/research quality critique | sonnet-4 |
| **Adversarial PE** | Code quality, bugs, pattern critique | opus-4.6 |
| **Adversarial Architect** | System design, IaC, cost, security critique | opus-4.6 |
| **Quality** | Test writing, coverage validation, test pruning | sonnet-4 |

## Operating Modes

### Technical (Spec-Based Development)

A 5-phase lifecycle for projects in `~/workplace/<project>/`:

1. **Specification** — Writer creates specs with acceptance criteria; adversarial-reviewer loops until approved
2. **Design** — Coder creates designs from approved specs; adversarial-pe + architect review
3. **DAG Planning** — Orchestrator creates parallel wave plan; architect validates
4. **Wave Execution** — Autonomous loop per wave: implement → test → review → resolve (max 5 iterations)
5. **Provenance** — Machine-verifiable chain proving every acceptance criterion traces through spec → design → code → test → review

### Non-Technical (Research & Writing)

For research, writing, and ideation work in `~/workplace/shared/`:

1. Orchestrator creates engagement
2. Librarian searches knowledge base for prior work
3. Writer drafts content
4. Adversarial-reviewer critiques
5. Approved content indexed to persistent knowledge base

## Key Design Principles

- **Only critical/high findings block progress** — medium/low are documented but don't gate
- **Review loops cap at 5 iterations** then escalate to human
- **Provenance is machine-verifiable** via deterministic Python scripts
- **Skills-first context strategy** — on-demand loaded, freeing context window for actual work
- **Role separation** — writers own specs and docs, coders own implementation, quality owns tests, and reviewers report findings

## Project Structure

```
graph-engineering-agents/
├── .agents/skills/            # Codex orchestration skill and links to shared skills
├── .codex/agents/             # Seven custom Codex subagent roles
├── agents/                    # Agent .md files (8 agents)
│   ├── orchestrator.md
│   ├── librarian.md
│   ├── writer.md
│   ├── coder.md
│   ├── adversarial-reviewer.md
│   ├── adversarial-pe.md
│   ├── adversarial-architect.md
│   └── quality.md
├── skills/                    # Skills with SKILL.md + scripts/ (10 skills)
│   ├── coding-standards/
│   ├── critique-framework/
│   ├── dag-planner/
│   ├── design-format/
│   ├── provenance-builder/
│   ├── severity-classification/
│   ├── spec-format/
│   ├── state-update/
│   ├── testing-strategy/
│   └── wave-coordinator/
├── steering/                  # Steering files (6 files)
│   ├── coding-standards.md
│   ├── dag-format.md
│   ├── project-conventions.md
│   ├── provenance-rules.md
│   ├── review-protocol.md
│   └── spec-format.md
├── scripts/                   # Install and utility scripts
│   └── install.sh
├── tests/                     # Pytest test suite
├── spec/                      # Architecture documentation
│   ├── agent-graph-plan.md
│   └── session-context.md
├── Makefile
├── pyproject.toml
└── README.md
```

## Kiro installation

```bash
# Clone the repository
git clone https://github.com/chriswessells/graph-engineering-agents.git
cd graph-engineering-agents

# Preview what will be installed
make install-dry-run

# Install to ~/.kiro/ (refuses to overwrite existing files)
make install

# Install with backup of existing files
make install-backup

# Force overwrite existing files
make install-force
```

The install script copies:
- `agents/*.md` → `~/.kiro/agents/`
- `skills/*/` → `~/.kiro/skills/`
- `steering/*.md` → `~/.kiro/steering/`

## Known Kiro limitations

**Sub-agent tool provisioning is not yet supported by the platform.** ([kirodotdev/Kiro#10874](https://github.com/kirodotdev/Kiro/issues/10874) — Subagents don't load custom agent tool configurations)

As of kiro-cli 2.18.0 (and the equivalent IDE version), the `toolsSettings.subagent` configuration validates which agent names can be dispatched but does **not** resolve those names to their `.json` config files for tool provisioning. Sub-agents always receive a fixed default read-only tool set (`file_search`, `grep_search`, `list_directory`, `read_file`, `kiro_powers`, `subagent_response`) regardless of what their agent config declares.

This means the orchestrator's multi-agent delegation workflow — where the coder gets `shell` access, the writer gets `write` access, etc. — **will not function as designed until the platform releases custom agent resolution for sub-agent dispatch**.

**What works today:**
- Running any agent directly (`kiro-cli chat --agent coder`) — the agent gets its declared tools
- The v2 default agent's built-in sub-agent mechanism (uses the default tool set for everything)
- Agent configs are correctly authored and validated

**What doesn't work:**
- Orchestrator dispatching a sub-agent that inherits its own config's tool permissions
- Sub-agents having `shell`, `write`, or any tool beyond the default read-only set

The agent configurations in this repo are forward-compatible — once the platform supports custom agent resolution in sub-agent dispatch, the system will work as designed without config changes.

## Kiro usage

```bash
# Start with the orchestrator (full delegation)
kiro-cli chat --agent orchestrator --v3

# Or invoke a single agent directly
kiro-cli chat --agent coder --v3
kiro-cli chat --agent adversarial-architect --v3
```

## Testing

```bash
# Run the full test suite
make test

# Run specific test files
python3 -m pytest tests/test_validate_dag.py -v
python3 -m pytest tests/test_agent_frontmatter.py -v
```

## Implementation Status

- [x] Architecture plan (14 sections, fully detailed)
- [x] 8 agent `.md` files with lean prompts and v3 configuration
- [x] 10 skill `SKILL.md` files (Phase 1 set)
- [x] 11 deterministic Python scripts (state mutations, provenance, DAG, scaffolding)
- [x] 6 steering files (language-agnostic conventions)
- [x] Install script with --dry-run, --backup, --force
- [x] Pytest test suite (117 tests passing)
- [ ] End-to-end validation with live Kiro CLI v3
- [ ] Remaining ~20 skills (Phase 2: advanced patterns, optimization)
- [ ] `~/workplace/shared/` directory structure and templates
- [ ] Non-technical workflow mode validation

## Requirements

- A local Codex client with custom subagent support, or [Kiro CLI](https://github.com/aws/kiro-cli) v2.18.0+ with the `--v3` flag
- Python 3.12+
- Git 2.40+

## License

[MIT](LICENSE)
