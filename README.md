# Graph Engineering Agents

A multi-agent orchestration system for [Kiro CLI](https://github.com/aws/kiro-cli) that automates the full software development lifecycle through coordinated AI agents arranged in a hub-and-spoke DAG (Directed Acyclic Graph).

## Overview

This project defines an 8-agent architecture where a central orchestrator delegates work to specialized agents, each with strict role boundaries, permissions, and adversarial review loops. The system operates autonomously within defined guardrails, escalating to a human only when review loops exhaust their iteration budget.

## Agents

| Agent | Role | Model |
|-------|------|-------|
| **Orchestrator** | Task decomposition, delegation, provenance tracking | opus-4.6 (auto) |
| **Librarian** | Knowledge retrieval, indexing, research | haiku |
| **Writer** | Specs, docs, ADRs, READMEs | sonnet |
| **Coder** | Implementation, design authoring | sonnet |
| **Adversarial Reviewer** | Document/research quality critique | sonnet |
| **Adversarial PE** | Code quality, bugs, pattern critique | opus-4.6 (auto) |
| **Adversarial Architect** | System design, IaC, cost, security critique | opus-4.6 (auto) |
| **Quality** | Test writing, coverage validation, test pruning | sonnet |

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
- **Strict permissions** — adversarial agents can't touch source code, coder can't write docs, orchestrator can't write or execute

## Project Structure

```
graph-engineering-agents/
├── README.md
└── spec/
    ├── agent-graph-plan.md      # Complete architecture (13 sections)
    └── session-context.md       # Session state and decisions log
```

## Implementation Status

- [x] Architecture plan (13 sections, fully detailed)
- [x] Orchestrator agent file (`~/.kiro/agents/orchestrator.md`)
- [ ] Remaining 7 agent `.md` files
- [ ] ~30 skill `SKILL.md` files
- [ ] ~15 deterministic Python scripts (state mutations, provenance validation)
- [ ] 2 global steering files
- [ ] `~/workplace/shared/` directory structure
- [ ] End-to-end validation

## Usage

```bash
# Start with the orchestrator (full delegation)
kiro-cli chat --agent orchestrator

# Or invoke a single agent directly
kiro-cli chat --agent coder
kiro-cli chat --agent adversarial-architect
```

## Requirements

- [Kiro CLI](https://github.com/aws/kiro-cli) v2.17.0+
- Python 3.14+
- Git 2.53+

## License

[MIT](LICENSE)
