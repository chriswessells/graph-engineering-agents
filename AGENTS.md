# AGENTS.md

Multi-agent orchestration system for Kiro CLI that automates the software development lifecycle through 8 coordinated AI agents in a hub-and-spoke DAG with adversarial review loops.

## Project Structure

```
agents/          # 8 agent definitions (.md + .json per agent)
skills/          # 10 skills (SKILL.md + scripts/) — on-demand loaded
steering/        # 6 steering files — conventions and standards
scripts/         # Install script
tests/           # Pytest suite (117 tests)
spec/            # Architecture docs (agent-graph-plan.md, session-context.md)
Makefile         # Install and test targets
pyproject.toml   # Python project config
```

## Install

```bash
make install-dry-run   # Preview
make install           # Copy to ~/.kiro/ (no overwrite)
make install-backup    # Backup existing, then install
make install-force     # Overwrite existing
```

Installs `agents/*.md` → `~/.kiro/agents/`, `skills/*/` → `~/.kiro/skills/`, `steering/*.md` → `~/.kiro/steering/`.

## Test

```bash
make test
python3 -m pytest tests/ -v
```

## Key Conventions

- All markdown artifacts require YAML frontmatter (`id`, `title`, `status`, `created_at`)
- `.state/` directory is managed exclusively by deterministic Python scripts — never edit manually
- `steering/` files define project-wide standards (coding, reviews, DAG format, provenance, specs)
- Only critical/high review findings block progress; medium/low are documented but don't gate
- Review loops cap at 5 iterations then escalate to human
- Provenance is machine-verifiable: acceptance criteria → spec → design → code → test → review

## Agent Architecture

| Agent | Role |
|-------|------|
| **orchestrator** | Task decomposition, delegation, provenance tracking |
| **librarian** | Knowledge retrieval, indexing, research |
| **writer** | Specs, docs, ADRs, READMEs |
| **coder** | Implementation, design authoring |
| **adversarial-reviewer** | Document/research quality critique |
| **adversarial-pe** | Code quality, bugs, pattern critique |
| **adversarial-architect** | System design, IaC, cost, security critique |
| **quality** | Test writing, coverage validation, test pruning |

Usage: `kiro-cli chat --agent <name> --v3`

## Known Limitation

Sub-agent tool provisioning is **not yet supported**. The orchestrator cannot dispatch sub-agents with their declared tool permissions — they always get the default read-only set. Running agents directly works fine. Tracked at [kirodotdev/Kiro#10874](https://github.com/kirodotdev/Kiro/issues/10874).

## Details

- Full architecture: `spec/agent-graph-plan.md`
- Session context: `spec/session-context.md`
- Standards: `steering/` (6 files)
- Skills reference: `skills/*/SKILL.md`
- Full README: `README.md`
