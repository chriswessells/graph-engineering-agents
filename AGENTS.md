# AGENTS.md

Multi-agent orchestration system for Codex and Kiro CLI. It coordinates work through eight roles in a hub-and-spoke DAG with adversarial review loops.

## Codex workflow

Use `.agents/skills/graph-orchestrator/SKILL.md` when the user asks to run or
resume the Graph Engineering Agents workflow. The primary Codex session
coordinates the seven custom agents in `.codex/agents/`. Use the skills and
scripts under `.agents/skills/` and the steering references bundled with
`graph-orchestrator`. Subagents inherit the primary session's permissions.

Run `python3 scripts/install-codex.py <target-project> --dry-run` to preview
installing into another project, or `python3 scripts/install-codex.py --global --dry-run`
to preview a user-wide install. Remove `--dry-run` to install.

## Project Structure

```
.codex/agents/   # 7 Codex custom roles (TOML)
.agents/skills/  # Codex orchestration skill and links to shared skills
agents/          # 8 Kiro agent definitions (.md + .json per agent)
skills/          # 10 skills (SKILL.md + scripts/) — on-demand loaded
steering/        # 6 steering files — conventions and standards
scripts/         # Install script
tests/           # Pytest suite (117 tests)
spec/            # Architecture docs (agent-graph-plan.md, session-context.md)
Makefile         # Install and test targets
pyproject.toml   # Python project config
```

## Kiro installation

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
- Use the deterministic scripts for generated state, including wave status, review logs, and provenance. Follow project conventions for wave changelists and test evidence.
- `steering/` files define project-wide standards (coding, reviews, DAG format, provenance, specs)
- Only critical/high review findings block progress; medium/low are documented but don't gate
- Review loops cap at 5 iterations then escalate to human
- Provenance is machine-verifiable: acceptance criteria → spec → design → code → test → review

## Changelog

Update [CHANGELOG.md](CHANGELOG.md) for every completed change before handing
it back. Summarize the outcome under the appropriate UTC date and include the
associated pull request, code review, or implementation commit reference. If
the reference becomes available during publication, add it before closing
out that work. For delegated changes, the primary agent assigns one owner
for the entry and verifies it at completion. Follow the
[shared changelog convention](steering/project-conventions.md#changelog-convention).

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

## Known Kiro limitation

Sub-agent tool provisioning is **not yet supported**. The orchestrator cannot dispatch sub-agents with their declared tool permissions — they always get the default read-only set. Running agents directly works fine. Tracked at [kirodotdev/Kiro#10874](https://github.com/kirodotdev/Kiro/issues/10874).

## Details

- Full architecture: `spec/agent-graph-plan.md`
- Session context: `spec/session-context.md`
- Standards: `steering/` (6 files)
- Skills reference: `skills/*/SKILL.md`
- Full README: `README.md`
