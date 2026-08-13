# Multi-Agent Graph Architecture for Kiro CLI v3

## 1. Agent Roster and Role Definitions

| ID | Name | Domain | Primary Action | Disposition |
|----|------|--------|----------------|-------------|
| `orchestrator` | Orchestrator | Task decomposition and routing | Plan, delegate, aggregate | Neutral coordinator |
| `librarian` | Librarian | Knowledge retrieval, context curation, indexing | Search, index, summarize, maintain knowledge base | Supportive/retrieval |
| `writer` | Writer | Documents, specs, ADRs, READMEs | Author, revise prose artifacts | Creative/generative |
| `coder` | Coder | Application development | Write, refactor, debug code | Creative/generative |
| `adversarial-reviewer` | Adversarial Reviewer | Document/research quality | Critique, challenge claims, find gaps | Adversarial/destructive |
| `adversarial-pe` | Adversarial Principal Engineer | Code quality and design | Critique code, find bugs, challenge patterns | Adversarial/destructive |
| `quality` | Quality Agent | Testing and validation | Write tests, run validation, verify correctness | Verification |
| `adversarial-architect` | Adversarial Principal Architect | System design and IaC | Critique architecture, blast radius, cost, security | Adversarial/destructive |

---

## 1b. Workflow Modes and Directory Conventions

The agent graph operates in two distinct modes determined by where work lives on disk.

### Mode: Technical (Spec-Based Development)

**Trigger:** User references code, infrastructure, a project in `~/workplace/<project>/`, or uses terms like "implement", "deploy", "refactor", "IaC".

**Root:** `~/workplace/<project-name>/`

**Directory layout per project:**

```
~/workplace/<project-name>/
├── .kiro/                    # Project-local Kiro config (steering, hooks)
├── .state/                   # Execution state: DAG progress, iteration logs
│   ├── dag.json              # Current execution DAG with stage status
│   ├── iterations/           # Per-iteration state snapshots
│   └── lessons-learned.md    # Accumulated lessons from review loops
├── design/                   # Plans, architecture diagrams, design decisions
│   ├── plan.md               # High-level implementation plan
│   ├── architecture.md       # System architecture document
│   └── decisions/            # Individual decision records
├── specs/                    # Formal specifications (input to coder)
├── adrs/                     # Architecture Decision Records
├── docs/                     # Project documentation
│   ├── reviews/              # Review findings from adversarial agents
│   └── design/               # Design docs produced during review
├── src/                      # Application source code
├── tests/                    # Test files
├── infra/                    # Infrastructure as Code
└── project.md                # Project manifest: goals, status, ownership
```

**Workflow sequence (full development lifecycle — see Section 11 for details):**

**Phase 1: Specification**
1. Writer creates MVP spec (`specs/mvp.md`) with acceptance criteria
2. Writer creates additional feature specs (`specs/feature-<n>.md`) until product is fully defined
3. Adversarial-reviewer reviews all specs in a loop until no critical/high items remain

**Phase 2: Design**
4. Coder creates designs for as many specs as possible with current knowledge (`design/`)
5. Adversarial-pe + adversarial-architect review designs in a loop until no critical/high items remain

**Phase 3: DAG Planning**
6. Orchestrator creates execution DAG (`dag.json`) maximizing parallel development waves
7. Adversarial-architect reviews DAG for correctness, ordering, blast radius
8. Loop until DAG passes with no critical/high items

**Phase 4: Wave Execution (autonomous loop per wave)**
9. Coder implements wave → `src/`, `infra/`
10. Quality writes tests, validates coverage of critical/high paths, prunes medium/low tests
11. Adversarial-pe reviews code until no critical/high items remain
12. State files updated, lessons documented, docs updated, wave initiation file written
13. Next wave starts from its initiation file

**Phase 5: Provenance and Completion**
14. Orchestrator assembles provenance chain proving all acceptance criteria are met
15. Final documentation, lessons learned indexed to shared knowledge

**State files (`.state/`):**
- `dag.json` — execution DAG with wave definitions, stage status, dependencies
- `waves/<n>/initiation.md` — starts each wave; contains inputs, acceptance criteria, agent assignments
- `waves/<n>/status.json` — wave progress: stages complete, review iterations, blockers
- `waves/<n>/review-log.jsonl` — append-only log of review findings and resolutions
- `iterations/<phase>-<n>.json` — snapshot of each review loop iteration per phase
- `lessons-learned.md` — accumulated insights from rejected reviews (persists across sessions)
- `provenance.json` — evidence chain linking acceptance criteria → specs → designs → code → tests → reviews

### Mode: Non-Technical (Research, Writing, Ideation)

**Trigger:** User references writing, research, brainstorming, strategy, content creation, or work targeting `~/workplace/shared/`.

**Root:** `~/workplace/shared/`

**Directory layout:**

```
~/workplace/shared/
├── projects/                 # Active non-technical engagements
│   └── <engagement-name>/
│       ├── project.md        # Engagement manifest: goals, stakeholders, status
│       ├── research/         # Source material, references, raw notes
│       ├── drafts/           # Work-in-progress documents
│       ├── deliverables/     # Final outputs
│       └── .state/           # Engagement state and progress
├── knowledge/                # Long-term memory / second brain / LLM-wiki
│   ├── index.md              # Master index of all knowledge entries
│   ├── topics/               # Topic-organized knowledge files
│   │   ├── <topic>.md        # Individual topic entries
│   │   └── ...
│   ├── references/           # Indexed external references and sources
│   ├── frameworks/           # Reusable mental models, frameworks, templates
│   └── okrs/                 # Objectives and Key Results (Google OKF style)
│       ├── current.md        # Active OKRs
│       └── archive/          # Past OKR cycles
├── lessons/                  # Cross-project lessons learned
│   └── <date>-<topic>.md
└── templates/                # Reusable document templates
    ├── project-template.md
    ├── engagement-template.md
    └── research-template.md
```

**Workflow sequence:**
1. Orchestrator creates engagement folder and `project.md`
2. Librarian searches `knowledge/` for relevant prior work
3. Writer drafts content → writes to `drafts/`, `deliverables/`
4. Adversarial-reviewer critiques → writes to `.state/`, `knowledge/`
5. Approved content promotes to `deliverables/` and indexes in `knowledge/`

**Knowledge system (`~/workplace/shared/knowledge/`):**
- Acts as persistent second brain across all engagements
- Librarian reads from here; writer and adversarial-reviewer write to here
- `index.md` is auto-maintained: every new topic file gets an entry
- Topics use a flat namespace with tags in YAML frontmatter for cross-referencing

### Mode Detection (Orchestrator Logic)

```
Does the request reference ~/workplace/shared/ or non-technical keywords?
  YES → Non-technical mode
         Working root: ~/workplace/shared/
         Primary agents: librarian, writer, adversarial-reviewer
         
Does the request reference a specific project in ~/workplace/<name>/?
  YES → Technical mode
         Working root: ~/workplace/<name>/
         Primary agents: coder, quality, adversarial-pe, adversarial-architect
         
Is it ambiguous?
  → Ask: "Is this for a technical project or research/writing work?"
```

### Cross-Mode Knowledge Flow

```
Technical project lessons   ──►  ~/workplace/shared/knowledge/topics/
                                        │
Non-technical research      ──►         │
                                        ▼
                              Librarian reads from here
                                        │
                                        ▼
                              Feeds into any future project
```

When a technical project completes or learns something reusable, the orchestrator delegates to the librarian to index it in `~/workplace/shared/knowledge/`.

---

## 2. Graph Topology

```
                         ┌──────────────┐
                         │ ORCHESTRATOR │
                         └──────┬───────┘
                                │
        ┌───────────┬───────────┼───────────┬───────────┬───────────┐
        │           │           │           │           │           │
        ▼           ▼           ▼           ▼           ▼           ▼
  ┌──────────┐ ┌────────┐ ┌────────┐ ┌──────────┐ ┌─────────┐ ┌──────────────┐
  │LIBRARIAN │ │ WRITER │ │ CODER  │ │ QUALITY  │ │ADV-REV  │ │  ADV-PE      │
  └──────────┘ └────────┘ └────────┘ └──────────┘ └─────────┘ └──────────────┘
                                                                ┌──────────────┐
                                                                │ADV-ARCHITECT │
                                                                └──────────────┘
```

### Execution Patterns (DAG Stages)

**Pattern A: Research → Create → Review**
```
librarian ──► writer ──► adversarial-reviewer
librarian ──► coder  ──► adversarial-pe
```

**Pattern B: Create → Test → Review (with loop)**
```
coder ──► quality ──► adversarial-pe
              │              │
              └──────────────┘  (loop_to: coder, trigger: "NEEDS_CHANGES")
```

**Pattern C: Architecture Review**
```
coder ──► adversarial-architect
              │
              └──► (loop_to: coder, trigger: "ARCHITECTURE_VIOLATION")
```

**Pattern D: Document Lifecycle**
```
librarian ──► writer ──► adversarial-reviewer
                              │
                              └──► (loop_to: writer, trigger: "NEEDS_REVISION")
```

---

## 3. Role Boundaries and Disambiguation

### The Overlap Problem

Three adversarial agents and two generative agents create potential routing confusion. The orchestrator needs unambiguous selection criteria.

### Disambiguation Matrix

| Signal in User Request | Routes To | NOT To |
|------------------------|-----------|--------|
| "write docs", "draft RFC", "README", "ADR", "specification" | writer | coder |
| "implement", "code", "refactor", "fix bug", "add feature" | coder | writer |
| "review this document", "check claims", "find gaps in spec" | adversarial-reviewer | adversarial-pe |
| "review this code", "find bugs", "code review", "PR review" | adversarial-pe | adversarial-reviewer |
| "review architecture", "blast radius", "IaC review", "cost analysis", "security posture" | adversarial-architect | adversarial-pe |
| "write tests", "run tests", "validate", "verify", "coverage" | quality | coder |
| "find references", "what do we know about", "gather context", "search docs" | librarian | writer |

### Boundary Rules (encoded in orchestrator prompt)

1. **Artifact type determines generative agent:** Prose → writer. Code → coder.
2. **Artifact type determines adversarial agent:** Prose/research → adversarial-reviewer. Application code → adversarial-pe. Infrastructure/system design → adversarial-architect.
3. **adversarial-pe vs adversarial-architect:** PE reviews implementation quality (patterns, bugs, performance). Architect reviews structural decisions (service boundaries, data flow, IaC correctness, cost, security posture).
4. **quality vs adversarial-pe:** Quality *creates* tests and *runs* validation. PE *critiques* existing code without creating new artifacts.
5. **librarian vs writer:** Librarian retrieves/curates existing knowledge. Writer creates new content from that knowledge.

### Disambiguation Decision Tree (for orchestrator prompt)

```
Is the task about finding/retrieving existing information?
  YES → librarian
  NO  → Is the task creating a new artifact?
           YES → Is it prose/documentation?
                   YES → writer
                   NO  → coder
           NO  → Is it reviewing/critiquing an existing artifact?
                   YES → What kind of artifact?
                          Document/research → adversarial-reviewer
                          Application code → adversarial-pe
                          Architecture/IaC/infra → adversarial-architect
                   NO  → Is it testing/validation?
                          YES → quality
                          NO  → orchestrator handles directly
```

---

## 4. Interaction Contracts

### Input/Output Specifications

| Agent | Accepts | Produces |
|-------|---------|----------|
| orchestrator | User request (any) | Delegation plan, aggregated summary |
| librarian | Search query, topic, file paths | Structured context report (sources, summaries, gaps) |
| writer | Topic + context from librarian | Markdown documents, specs, ADRs |
| coder | Feature spec, bug report, refactor request | Code changes (files modified/created) |
| adversarial-reviewer | Document to review | Structured critique: {verdict, issues[], severity, NEEDS_REVISION or APPROVED} |
| adversarial-pe | Code to review | Structured critique: {verdict, issues[], severity, NEEDS_CHANGES or APPROVED} |
| quality | Code to test, validation criteria | Test files, coverage report, {PASS or FAIL with details} |
| adversarial-architect | Design/IaC to review | Structured critique: {verdict, concerns[], risk_level, ARCHITECTURE_VIOLATION or APPROVED} |

### Review Loop Triggers

| Agent | Approval Signal | Rejection Signal | Loop Target |
|--------|----------------|------------------|-------------|
| adversarial-reviewer | `APPROVED` | `NEEDS_REVISION` | writer |
| adversarial-pe | `APPROVED` | `NEEDS_CHANGES` | coder |
| adversarial-architect | `APPROVED` | `ARCHITECTURE_VIOLATION` | coder |
| quality | `PASS` | `FAIL` | coder |

---

## 5. Minimum-Necessary Permissions Model

### Permission Design Principles

1. **Generative agents** (writer, coder) need write access scoped to their artifact type
2. **Adversarial agents** need read access plus scoped write to design files, state files, and local-kb artifacts — they critique AND record findings
3. **Quality agent** needs read + shell (for running tests) but write only to test directories
4. **Librarian** needs read + web (for research) + write to shared knowledge base only
5. **Orchestrator** needs subagent + read (to understand project state) but no write

### Per-Agent Tool Visibility (tags)

| Agent | tools[] |
|-------|---------|
| orchestrator | `["read", "subagent", "todo_list"]` |
| librarian | `["read", "write", "web", "knowledge"]` |
| writer | `["read", "write"]` |
| coder | `["read", "write", "shell"]` |
| adversarial-reviewer | `["read", "write", "knowledge"]` |
| adversarial-pe | `["read", "write", "shell", "knowledge"]` |
| quality | `["read", "write", "shell"]` |
| adversarial-architect | `["read", "write", "shell", "web", "knowledge"]` |

### Per-Agent Permission Rules

#### orchestrator
```yaml
rules:
  - capability: subagent
    effect: allow
  - capability: fs_read
    effect: allow
  - capability: fs_write
    effect: deny    # orchestrator must not modify files directly
  - capability: shell
    effect: deny    # orchestrator delegates, never executes
```

#### librarian
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: web_fetch
    effect: allow
  - capability: web_search
    effect: allow
  - capability: fs_write
    match: ["~/workplace/shared/knowledge/**", "~/workplace/shared/lessons/**", ".state/**"]
    effect: allow   # librarian can index knowledge and update state
  - capability: fs_write
    match: ["src/**", "lib/**", "*.ts", "*.py", "*.js"]
    effect: deny    # cannot modify source code
  - capability: shell
    effect: deny
```

#### writer
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: fs_write
    match: ["docs/**", "*.md", "specs/**", "adrs/**", "README*", "design/**", "drafts/**", "deliverables/**", "~/workplace/shared/projects/**", "~/workplace/shared/knowledge/**", "~/workplace/shared/templates/**", "project.md"]
    effect: allow   # prose artifacts in both technical and non-technical contexts
  - capability: fs_write
    match: ["src/**", "lib/**", "*.ts", "*.py", "*.js", "*.go", "*.rs", "*.tf"]
    effect: deny    # writer cannot modify code or IaC files
  - capability: shell
    effect: deny
```

#### coder
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: fs_write
    match: ["src/**", "lib/**", "pkg/**", "cmd/**", "internal/**", "*.ts", "*.py", "*.js", "*.go", "*.rs", "*.java", "package.json", "tsconfig.json", "Cargo.toml", "go.mod", "pyproject.toml", "Makefile", "Dockerfile*", ".github/**", "infra/**", "*.tf", "*.tfvars", "*.yaml", "*.yml", ".state/dag.json", ".state/iterations/**"]
    effect: allow
  - capability: fs_write
    match: ["~/workplace/shared/**"]
    effect: deny    # coder does not write to the shared knowledge base
  - capability: shell
    match: ["npm *", "yarn *", "pnpm *", "pip *", "cargo *", "go *", "make *", "docker *", "git *", "python *", "node *", "npx *", "pytest *", "jest *", "terraform *", "cdk *", "pulumi *", "sam *"]
    effect: allow
  - capability: shell
    match: ["rm -rf *", "sudo *"]
    effect: deny
```

#### adversarial-reviewer
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: fs_write
    match: ["docs/reviews/**", "docs/design/**", "specs/**", "adrs/**", ".state/**", "design/**", "**/*.review.md", "**/*.findings.md", "~/workplace/shared/knowledge/**", "~/workplace/shared/lessons/**"]
    effect: allow   # review findings, design docs, state, shared knowledge base
  - capability: fs_write
    match: ["src/**", "lib/**", "*.ts", "*.py", "*.js", "*.go", "*.rs", "*.java"]
    effect: deny    # cannot modify source code
  - capability: shell
    effect: deny    # no execution
  - capability: web_fetch
    effect: deny
```

#### adversarial-pe
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: fs_write
    match: ["docs/reviews/**", "docs/design/**", ".state/**", "design/**", "**/*.review.md", "**/*.findings.md", "~/workplace/shared/knowledge/**", "~/workplace/shared/lessons/**"]
    effect: allow   # review findings, design docs, state, shared knowledge base
  - capability: fs_write
    match: ["src/**", "lib/**", "pkg/**", "cmd/**", "internal/**", "*.ts", "*.py", "*.js", "*.go", "*.rs", "*.java"]
    effect: deny    # cannot modify source code it reviews
  - capability: shell
    match: ["git log *", "git diff *", "git blame *", "grep *", "wc *", "find *"]
    effect: allow   # read-only analysis commands
  - capability: shell
    match: ["rm *", "sudo *", "npm *", "pip *"]
    effect: deny
```

#### quality
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: fs_write
    match: ["tests/**", "test/**", "**/*.test.*", "**/*.spec.*", "**/*_test.*", "coverage/**", ".github/workflows/test*"]
    effect: allow
  - capability: fs_write
    match: ["src/**"]
    effect: deny    # quality writes tests, not source
  - capability: shell
    match: ["npm test*", "npm run test*", "jest *", "pytest *", "cargo test*", "go test*", "make test*", "coverage *"]
    effect: allow
  - capability: shell
    match: ["rm *", "sudo *"]
    effect: deny
```

#### adversarial-architect
```yaml
rules:
  - capability: fs_read
    effect: allow
  - capability: fs_write
    match: ["docs/reviews/**", "docs/design/**", "docs/architecture/**", ".state/**", "design/**", "**/*.review.md", "**/*.findings.md", "**/*.architecture-review.md", "~/workplace/shared/knowledge/**", "~/workplace/shared/lessons/**"]
    effect: allow   # review findings, design docs, state, shared knowledge base
  - capability: fs_write
    match: ["src/**", "lib/**", "*.ts", "*.py", "*.js", "*.go", "*.rs", "*.java", "*.tf", "*.tfvars", "infra/**"]
    effect: deny    # cannot modify source or IaC it reviews
  - capability: shell
    match: ["terraform plan*", "terraform validate*", "cdk diff*", "cdk synth*", "pulumi preview*", "aws cloudformation validate*", "git log *", "git diff *"]
    effect: allow   # plan/validate only, never apply
  - capability: shell
    match: ["terraform apply*", "cdk deploy*", "pulumi up*", "rm *", "sudo *"]
    effect: deny
  - capability: web_fetch
    effect: allow   # check AWS docs, pricing
  - capability: web_search
    effect: allow
```

---

## 6. Skill Assignments

| Agent | Skills |
|-------|--------|
| orchestrator | (none — delegates) |
| librarian | `skill://research-methodology`, `skill://source-evaluation` |
| writer | `skill://technical-writing`, `skill://adr-format`, `skill://rfc-format` |
| coder | `skill://coding-standards`, `skill://design-patterns`, `skill://error-handling` |
| adversarial-reviewer | `skill://critique-framework`, `skill://logical-fallacies`, `skill://completeness-checklist` |
| adversarial-pe | `skill://code-smells`, `skill://security-patterns`, `skill://performance-antipatterns` |
| quality | `skill://testing-strategy`, `skill://coverage-goals`, `skill://test-patterns` |
| adversarial-architect | `skill://well-architected`, `skill://threat-modeling`, `skill://cost-optimization`, `skill://blast-radius-analysis` |

---

## 7. File Structure

```
~/workplace/
├── shared/                              # Non-technical: second brain / LLM-wiki
│   ├── projects/                        # Active non-technical engagements
│   │   └── <engagement-name>/
│   │       ├── project.md
│   │       ├── research/
│   │       ├── drafts/
│   │       ├── deliverables/
│   │       └── .state/
│   ├── knowledge/                       # Persistent indexed knowledge base
│   │   ├── index.md
│   │   ├── topics/
│   │   ├── references/
│   │   ├── frameworks/
│   │   └── okrs/
│   ├── lessons/                         # Cross-project lessons learned
│   └── templates/                       # Reusable document templates
│
├── <technical-project>/                 # Technical: spec-based development
│   ├── .kiro/                           # Project-local Kiro config
│   ├── .state/                          # DAG state, iterations, lessons
│   │   ├── dag.json
│   │   ├── waves/
│   │   │   └── <n>/
│   │   │       ├── initiation.md
│   │   │       ├── status.json
│   │   │       ├── test-results.json
│   │   │       └── review-log.jsonl
│   │   ├── iterations/
│   │   ├── provenance.json
│   │   └── lessons-learned.md
│   ├── design/                          # Plans, architecture docs
│   ├── specs/                           # Formal specifications
│   ├── adrs/                            # Architecture Decision Records
│   ├── docs/
│   │   ├── reviews/                     # Adversarial review findings
│   │   └── design/
│   ├── src/                             # Application code
│   ├── tests/                           # Test files
│   ├── infra/                           # Infrastructure as Code
│   └── project.md                       # Project manifest
│
└── graph-engineering-agents/            # This plan and agent scaffolding
    └── agent-graph-plan.md

~/.kiro/
├── agents/
│   ├── orchestrator.md
│   ├── librarian.md
│   ├── writer.md
│   ├── coder.md
│   ├── adversarial-reviewer.md
│   ├── adversarial-pe.md
│   ├── quality.md
│   └── adversarial-architect.md
├── skills/
│   ├── research-methodology/
│   │   └── SKILL.md
│   ├── source-evaluation/
│   │   └── SKILL.md
│   ├── technical-writing/
│   │   └── SKILL.md
│   ├── adr-format/
│   │   └── SKILL.md
│   ├── rfc-format/
│   │   └── SKILL.md
│   ├── coding-standards/
│   │   └── SKILL.md
│   ├── design-patterns/
│   │   └── SKILL.md
│   ├── error-handling/
│   │   └── SKILL.md
│   ├── critique-framework/
│   │   └── SKILL.md
│   ├── logical-fallacies/
│   │   └── SKILL.md
│   ├── completeness-checklist/
│   │   └── SKILL.md
│   ├── code-smells/
│   │   └── SKILL.md
│   ├── security-patterns/
│   │   └── SKILL.md
│   ├── performance-antipatterns/
│   │   └── SKILL.md
│   ├── testing-strategy/
│   │   └── SKILL.md
│   ├── coverage-goals/
│   │   └── SKILL.md
│   ├── test-patterns/
│   │   └── SKILL.md
│   ├── well-architected/
│   │   └── SKILL.md
│   ├── threat-modeling/
│   │   └── SKILL.md
│   ├── cost-optimization/
│   │   └── SKILL.md
│   └── blast-radius-analysis/
│       └── SKILL.md
└── steering/
    ├── agent-graph-routing.md           # Global steering: orchestrator routing rules
    └── workspace-conventions.md         # Global steering: directory conventions for all agents
```

---

## 8. Orchestrator Routing Configuration

```json
{
  "toolsSettings": {
    "subagent": {
      "availableAgents": [
        "librarian",
        "writer",
        "coder",
        "adversarial-reviewer",
        "adversarial-pe",
        "quality",
        "adversarial-architect"
      ],
      "trustedAgents": [
        "librarian",
        "writer",
        "coder",
        "adversarial-reviewer",
        "adversarial-pe",
        "quality",
        "adversarial-architect"
      ]
    }
  }
}
```

---

## 9. Safety and Guardrails

### Prevent Infinite Loops
- All review loops capped at `max_iterations: 5` (sufficient for deep adversarial review)
- Trigger strings are unique per adversarial agent (no collisions)
- If max iterations reached, orchestrator STOPS and escalates to user with full context

### Prevent Privilege Escalation
- No agent can write to `~/.kiro/settings/` (Kiro hardcoded invariant)
- Adversarial agents can write to design docs, state files, and local-kb only — they cannot modify source code, IaC, or config files they review
- Orchestrator has `fs_write: deny` and `shell: deny` — it can only delegate
- Coder cannot write `.md` files; writer cannot write code files

### Prevent Agent Confusion
- Each agent's `description` field uses unique domain keywords
- The orchestrator prompt encodes the decision tree explicitly
- No two agents share the same artifact type in their write permissions

---

## 10. Usage

```bash
# Start with the orchestrator
kiro-cli chat --agent orchestrator

# Or invoke directly for single-agent tasks
kiro-cli chat --agent coder
kiro-cli chat --agent adversarial-architect
```

The orchestrator automatically decomposes tasks and delegates. For simple tasks that clearly belong to one agent, you can invoke that agent directly.


---

## 11. Technical Development Lifecycle (Spec-Based)

The full development lifecycle is phased, looped, and autonomous within each wave. The orchestrator holds the provenance chain.

### Phase 1: Specification

**Agent:** writer
**Reviewer:** adversarial-reviewer
**Output:** `specs/mvp.md`, `specs/feature-<n>.md` (one per feature until full product coverage)

```
┌─────────┐     ┌────────────────────┐     ┌─────────────────────┐
│ writer  │────►│ adversarial-       │────►│ APPROVED? next spec  │
│ (spec)  │◄────│ reviewer           │     │ NEEDS_REVISION? loop │
└─────────┘     └────────────────────┘     └─────────────────────┘
```

**Rules:**
1. Writer creates `specs/mvp.md` first — the minimum viable product spec
2. Writer creates `specs/feature-001.md`, `specs/feature-002.md`, ... until the entire product is defined
3. Every spec file MUST have acceptance criteria (testable, unambiguous)
4. Each spec is reviewed independently by adversarial-reviewer
5. **Loop gate:** Only critical and high severity items block. Medium/low are documented but do not block.
6. Loop continues until adversarial-reviewer returns `APPROVED` (no critical/high items)
7. State written: `.state/iterations/phase1-spec-<name>-<n>.json`

**Spec file format:**
```markdown
---
id: feature-001
title: User Authentication
status: draft | in-review | approved
depends_on: [mvp]
acceptance_criteria_count: <n>
---

## Overview
...

## Acceptance Criteria
- [ ] AC-1: ...
- [ ] AC-2: ...

## Out of Scope
...
```

### Phase 2: Design

**Agent:** coder (design author — knows implementation constraints)
**Reviewers:** adversarial-pe, adversarial-architect
**Output:** `design/<spec-id>.md` for each approved spec

```
┌─────────┐     ┌──────────────┐     ┌───────────────────────┐
│ coder   │────►│ adversarial- │────►│ APPROVED? next design │
│ (design)│◄────│ pe + arch    │     │ NEEDS_CHANGES? loop   │
└─────────┘     └──────────────┘     └───────────────────────┘
```

**Rules:**
1. Coder creates designs for as many specs as current knowledge allows
2. Designs reference specific specs by ID and map acceptance criteria to components
3. adversarial-pe reviews implementation feasibility, patterns, coupling
4. adversarial-architect reviews system boundaries, data flow, IaC approach, cost, security
5. **Loop gate:** Same as Phase 1 — only critical/high block
6. Designs that pass review get status `approved` in their frontmatter
7. State written: `.state/iterations/phase2-design-<spec-id>-<n>.json`

**Design file format:**
```markdown
---
id: design-feature-001
spec: feature-001
status: draft | in-review | approved
components: [auth-service, user-store, token-manager]
---

## Architecture
...

## Component Breakdown
...

## Interface Contracts
...

## Infrastructure Requirements
...

## Mapping to Acceptance Criteria
| AC | Component | Approach |
|----|-----------|----------|
| AC-1 | auth-service | ... |
```

### Phase 3: DAG Planning

**Agent:** orchestrator (creates DAG), coder (validates feasibility)
**Reviewer:** adversarial-architect
**Output:** `.state/dag.json`

```
┌──────────────┐     ┌───────────────────┐     ┌─────────────────────────┐
│ orchestrator │────►│ adversarial-      │────►│ APPROVED? start waves   │
│ (DAG)        │◄────│ architect         │     │ ARCHITECTURE_VIOLATION? │
└──────────────┘     └───────────────────┘     └─────────────────────────┘
```

**Rules:**
1. DAG maximizes parallel development (independent features in same wave)
2. Dependencies between specs/designs determine wave ordering
3. Each wave is a set of designs that can be implemented simultaneously
4. adversarial-architect validates: no circular deps, blast radius per wave is bounded, rollback path exists
5. **Loop gate:** critical/high items block
6. Approved DAG is frozen — modifications require re-review

**DAG format (`.state/dag.json`):**
```json
{
  "version": 1,
  "status": "approved",
  "created_at": "<ISO-8601>",
  "approved_at": "<ISO-8601>",
  "waves": [
    {
      "id": "wave-1",
      "status": "pending | in-progress | complete",
      "designs": ["design-mvp", "design-feature-001"],
      "depends_on": [],
      "initiation_file": ".state/waves/1/initiation.md",
      "parallelizable": true
    },
    {
      "id": "wave-2",
      "status": "pending",
      "designs": ["design-feature-002", "design-feature-003"],
      "depends_on": ["wave-1"],
      "initiation_file": ".state/waves/2/initiation.md",
      "parallelizable": true
    }
  ],
  "provenance": {
    "specs_approved": ["mvp", "feature-001", "feature-002", "feature-003"],
    "designs_approved": ["design-mvp", "design-feature-001", "design-feature-002", "design-feature-003"],
    "dag_review_iterations": 2
  }
}
```

### Phase 4: Wave Execution (Autonomous Loop)

Each wave runs as a self-contained autonomous loop. The orchestrator monitors but does not intervene unless the loop exhausts iterations.

**Wave initiation file (`.state/waves/<n>/initiation.md`):**
```markdown
---
wave: <n>
status: pending | active | complete
designs: [design-feature-001, design-feature-002]
acceptance_criteria: [refs to spec ACs]
created_at: <ISO-8601>
---

## Inputs
- Approved designs: ...
- Dependencies from prior waves: ...
- Lessons from prior waves: ...

## Agent Assignments
- coder: implement designs
- quality: write tests, validate coverage
- adversarial-pe: review code
- adversarial-architect: review IaC/infra changes

## Exit Criteria
- All acceptance criteria passing
- No critical/high review items open
- Test coverage meets threshold for critical/high paths
- State files updated
- Lessons documented
```

**Wave execution loop:**

```
┌────────┐    ┌─────────┐    ┌──────────────┐    ┌──────────────────────┐
│ coder  │───►│ quality │───►│ adversarial- │───►│ All clear?           │
│(implement)  │(test)   │    │ pe + arch    │    │ YES → wave complete  │
│        │◄───│         │◄───│              │    │ NO  → loop to coder  │
└────────┘    └─────────┘    └──────────────┘    └──────────────────────┘
```

**Within each wave iteration:**

| Step | Agent | Action | Writes To |
|------|-------|--------|-----------|
| 1 | coder | Implement designs for this wave | `src/`, `infra/` |
| 2 | quality | Write tests for critical/high paths, validate coverage | `tests/` |
| 3 | quality | Run tests, verify branch coverage | `.state/waves/<n>/test-results.json` |
| 4 | quality | Prune medium/low tests that don't cover critical/high paths | `tests/` (deletions) |
| 5 | adversarial-pe | Review code for critical/high issues | `docs/reviews/wave-<n>-pe-<iter>.md` |
| 6 | adversarial-architect | Review IaC/infra for critical/high issues | `docs/reviews/wave-<n>-arch-<iter>.md` |
| 7 | orchestrator | Check: any critical/high items remaining? | `.state/waves/<n>/status.json` |
| 8 | (if issues) | Loop back to step 1 with review findings as input | `.state/waves/<n>/review-log.jsonl` |
| 9 | (if clear) | Mark wave complete, write lessons, update docs | `.state/`, `docs/`, lessons |

**Quality agent specific rules:**
- Tests MUST cover all critical and high acceptance criteria paths
- Tests MUST cover all critical and high code paths (branch coverage)
- Tests MUST be high quality (no testing implementation details, no brittle assertions)
- Medium and low priority tests that do not contribute to critical/high path coverage are DELETED
- Quality runs tests (does not just write them) and reports pass/fail with evidence

**Wave completion actions:**
1. `.state/waves/<n>/status.json` updated to `complete`
2. `.state/lessons-learned.md` appended with wave-specific lessons
3. `docs/` updated with any documentation changes from the wave
4. Next wave's `initiation.md` is generated (includes lessons from this wave)
5. `dag.json` updated with wave status

### Phase 5: Provenance and Completion

**Agent:** orchestrator
**Output:** `.state/provenance.json`, final `project.md` update

The orchestrator assembles a complete provenance chain proving every acceptance criterion is satisfied:

```json
{
  "project": "<project-name>",
  "completed_at": "<ISO-8601>",
  "acceptance_criteria": [
    {
      "id": "AC-1",
      "spec": "specs/mvp.md",
      "design": "design/design-mvp.md",
      "implementation": {
        "wave": "wave-1",
        "files": ["src/auth/login.ts", "src/auth/session.ts"],
        "commit": "<sha>"
      },
      "tests": {
        "files": ["tests/auth/login.test.ts"],
        "result": "pass",
        "coverage": "97%"
      },
      "reviews": {
        "pe_approved": "docs/reviews/wave-1-pe-final.md",
        "arch_approved": "docs/reviews/wave-1-arch-final.md"
      },
      "status": "satisfied"
    }
  ],
  "total_waves": 3,
  "total_review_iterations": 7,
  "lessons_indexed": true,
  "knowledge_updated": true
}
```

**Completion actions:**
1. Provenance chain validates every AC has: spec → design → code → test → review approval
2. Any AC without full chain is flagged as incomplete
3. Lessons learned indexed to `~/workplace/shared/knowledge/`
4. `project.md` status updated to `complete`

---

## 12. Context Preservation Strategy (Skills-First)

### Principle: Maximize context window for work, minimize for instructions

Skills load on-demand by keyword. Only metadata (name + description) occupies context until activated. This preserves context budget for actual project content.

**Prefer skills over MCP tools because:**
1. Skills are text — no network round-trips, no server lifecycle management
2. Skills load only when relevant keywords appear (progressive disclosure)
3. Skills can embed deterministic scripts that produce consistent outputs
4. Skills unload when no longer relevant, freeing context
5. MCP tools remain permanently in context once their server connects

### Deterministic Skill Pattern

Skills that need consistent outputs embed shell/python scripts that agents execute. The skill provides the script; the agent executes it via allowed shell commands.

**Example: `~/.kiro/skills/state-update/SKILL.md`**
```markdown
---
name: state-update
description: Deterministic state file updates for DAG progress, wave status, and review logs. Use when updating .state/ files during wave execution.
---

# State Update Operations

All state mutations MUST use the scripts below for consistency.

## Update wave status

```bash
python3 ~/.kiro/skills/state-update/scripts/update-wave-status.py \
  --wave <n> \
  --status <pending|active|complete> \
  --project-root <path>
```

## Append review log entry

```bash
python3 ~/.kiro/skills/state-update/scripts/append-review-log.py \
  --wave <n> \
  --agent <agent-id> \
  --severity <critical|high|medium|low> \
  --finding "<description>" \
  --project-root <path>
```

## Generate wave initiation file

```bash
python3 ~/.kiro/skills/state-update/scripts/generate-initiation.py \
  --wave <n> \
  --designs "<comma-separated-design-ids>" \
  --project-root <path>
```
```

**Skill directory structure with scripts:**
```
~/.kiro/skills/<skill-name>/
├── SKILL.md              # Instructions + script invocation patterns
└── scripts/              # Deterministic executables
    ├── <operation>.py
    ├── <operation>.sh
    └── ...
```

### Updated Skill Assignments (with deterministic script skills)

| Agent | Skills (on-demand loaded) |
|-------|--------------------------|
| orchestrator | `skill://dag-planner`, `skill://provenance-builder`, `skill://wave-coordinator` |
| librarian | `skill://research-methodology`, `skill://source-evaluation`, `skill://knowledge-indexer` |
| writer | `skill://technical-writing`, `skill://adr-format`, `skill://rfc-format`, `skill://spec-format` |
| coder | `skill://coding-standards`, `skill://design-patterns`, `skill://error-handling`, `skill://design-format` |
| adversarial-reviewer | `skill://critique-framework`, `skill://logical-fallacies`, `skill://completeness-checklist`, `skill://severity-classification` |
| adversarial-pe | `skill://code-smells`, `skill://security-patterns`, `skill://performance-antipatterns`, `skill://severity-classification` |
| quality | `skill://testing-strategy`, `skill://coverage-goals`, `skill://test-patterns`, `skill://test-pruning` |
| adversarial-architect | `skill://well-architected`, `skill://threat-modeling`, `skill://cost-optimization`, `skill://blast-radius-analysis`, `skill://severity-classification` |

### Deterministic Script Skills (shared)

| Skill | Purpose | Used By |
|-------|---------|---------|
| `skill://state-update` | Update `.state/` files consistently | orchestrator, coder, quality, all adversarial |
| `skill://provenance-builder` | Build and validate provenance chain | orchestrator |
| `skill://dag-planner` | Generate and validate DAG structure | orchestrator |
| `skill://wave-coordinator` | Generate initiation files, track wave progress | orchestrator |
| `skill://knowledge-indexer` | Index findings to `~/workplace/shared/knowledge/` | librarian |
| `skill://severity-classification` | Classify findings as critical/high/medium/low consistently | all adversarial agents |
| `skill://spec-format` | Validate and scaffold spec files with acceptance criteria | writer |
| `skill://design-format` | Validate and scaffold design files with component mapping | coder |
| `skill://test-pruning` | Identify and remove tests that don't cover critical/high paths | quality |

### Updated File Structure (skills with scripts)

```
~/.kiro/skills/
├── state-update/
│   ├── SKILL.md
│   └── scripts/
│       ├── update-wave-status.py
│       ├── append-review-log.py
│       ├── generate-initiation.py
│       └── update-dag-status.py
├── provenance-builder/
│   ├── SKILL.md
│   └── scripts/
│       ├── build-provenance.py
│       └── validate-provenance.py
├── dag-planner/
│   ├── SKILL.md
│   └── scripts/
│       ├── generate-dag.py
│       └── validate-dag.py
├── wave-coordinator/
│   ├── SKILL.md
│   └── scripts/
│       └── generate-wave-initiation.py
├── knowledge-indexer/
│   ├── SKILL.md
│   └── scripts/
│       ├── index-topic.py
│       └── update-index.py
├── severity-classification/
│   ├── SKILL.md
│   └── scripts/
│       └── classify-finding.py
├── spec-format/
│   ├── SKILL.md
│   └── scripts/
│       ├── scaffold-spec.py
│       └── validate-spec.py
├── design-format/
│   ├── SKILL.md
│   └── scripts/
│       ├── scaffold-design.py
│       └── validate-design.py
├── test-pruning/
│   ├── SKILL.md
│   └── scripts/
│       └── analyze-coverage-priority.py
├── research-methodology/
│   └── SKILL.md
├── source-evaluation/
│   └── SKILL.md
├── technical-writing/
│   └── SKILL.md
├── adr-format/
│   └── SKILL.md
├── rfc-format/
│   └── SKILL.md
├── coding-standards/
│   └── SKILL.md
├── design-patterns/
│   └── SKILL.md
├── error-handling/
│   └── SKILL.md
├── critique-framework/
│   └── SKILL.md
├── logical-fallacies/
│   └── SKILL.md
├── completeness-checklist/
│   └── SKILL.md
├── code-smells/
│   └── SKILL.md
├── security-patterns/
│   └── SKILL.md
├── performance-antipatterns/
│   └── SKILL.md
├── testing-strategy/
│   └── SKILL.md
├── coverage-goals/
│   └── SKILL.md
├── test-patterns/
│   └── SKILL.md
├── well-architected/
│   └── SKILL.md
├── threat-modeling/
│   └── SKILL.md
├── cost-optimization/
│   └── SKILL.md
└── blast-radius-analysis/
    └── SKILL.md
```

---

## 13. Orchestrator Provenance and Evidence Requirements

The orchestrator is responsible for proving work is done. It does not take anyone's word — it requires evidence.

### Evidence Chain Per Acceptance Criterion

```
AC defined in spec (file + line reference)
  → Mapped to component in design (file + section reference)
    → Implemented in code (file + function/class reference)
      → Tested (test file + test name + pass result)
        → Reviewed and approved (review file + verdict)
```

### Orchestrator Verification Checklist (run at wave completion)

```bash
python3 ~/.kiro/skills/provenance-builder/scripts/validate-provenance.py \
  --project-root <path> \
  --wave <n>
```

Script outputs:
```json
{
  "wave": 1,
  "total_acs": 12,
  "fully_traced": 12,
  "missing_implementation": [],
  "missing_tests": [],
  "missing_reviews": [],
  "unresolved_critical": [],
  "unresolved_high": [],
  "verdict": "COMPLETE"  // or "INCOMPLETE" with details
}
```

### What Counts as Evidence

| Claim | Required Evidence |
|-------|-------------------|
| "Spec is complete" | All ACs have testable criteria, adversarial-reviewer returned APPROVED |
| "Design is complete" | Every AC maps to a component, adversarial-pe + arch returned APPROVED |
| "Code is done" | Files exist, tests pass, adversarial-pe returned APPROVED |
| "Tests are sufficient" | Coverage report shows critical/high paths covered, quality agent passed |
| "Wave is complete" | All above + `.state/waves/<n>/status.json` shows `complete` |
| "Project is complete" | All waves complete + provenance.json validates + no open critical/high |

### Autonomy Boundaries

- **Within a wave:** Fully autonomous. Loop runs without human intervention.
- **Between waves:** Orchestrator generates next wave's initiation file automatically.
- **Max iterations per loop:** 5 (increased from 3 to accommodate the review depth)
- **Escalation:** If max iterations reached, orchestrator STOPS and reports to user with full context of unresolved items.
- **Human override:** User can mark medium/low items as "accepted risk" to unblock.
