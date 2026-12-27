# Project Conventions

Standards for directory layout, file naming, and state management across all agents.

## Workflow Modes

### Technical Mode (Spec-Based Development)

**Trigger:** User references code, infrastructure, a project in `~/workplace/<project>/`, or uses terms like "implement", "deploy", "refactor", "IaC".

**Working root:** `~/workplace/<project-name>/`

### Non-Technical Mode (Research, Writing, Ideation)

**Trigger:** User references writing, research, brainstorming, strategy, content creation, or work targeting `~/workplace/shared/`.

**Working root:** `~/workplace/shared/`

### Ambiguous Requests

Ask: "Is this for a technical project or research/writing work?"

---

## Directory Layout (Technical Projects)

```
~/workplace/<project-name>/
├── .state/                   # Execution state (never edit manually)
│   ├── dag.json              # Current execution DAG
│   ├── waves/<n>/
│   │   ├── initiation.md    # Wave start context
│   │   ├── status.json      # Wave progress
│   │   ├── changelist.md    # Files modified in current iteration
│   │   ├── test-results.json
│   │   └── review-log.jsonl # Append-only review findings
│   ├── iterations/          # Per-iteration snapshots
│   ├── escalations/         # Human escalation reports
│   ├── provenance.json      # Evidence chain
│   └── lessons-learned.md   # Accumulated lessons
├── design/                   # Designs (one per spec)
├── specs/                    # Formal specifications
├── adrs/                     # Architecture Decision Records
├── docs/
│   ├── reviews/             # Adversarial review findings
│   └── design/              # Design documents
├── src/                      # Application source code
├── tests/                    # Test files
├── infra/                    # Infrastructure as Code
└── project.md                # Project manifest
```

---

## File Naming

- **Specs:** `specs/mvp.md`, `specs/feature-001.md`, `specs/feature-002.md`
- **Designs:** `design/design-mvp.md`, `design/design-feature-001.md`
- **Reviews:** `docs/reviews/wave-<n>-<agent>-<iteration>.md` (e.g., `wave-1-pe-2.md`)
- **ADRs:** `adrs/adr-001-<slug>.md`
- **Escalations:** `.state/escalations/<wave>-<phase>-<iteration>.md`
- **Wave status:** `.state/waves/<n>/status.json`
- **Review logs:** `.state/waves/<n>/review-log.jsonl`

For `--run <id>`, keep specs and designs in the checkout. Place DAG and provenance files under `.state/runs/<id>/`, wave state and evidence under `waves/<n>/`, and structured wave reviews under `reviews/` in that same run directory. The wave changelist and structured review frontmatter and the test-results JSON include `run_id`, numeric `wave`, and `dag_digest`.

---

## YAML Frontmatter Requirements

All markdown artifacts MUST have YAML frontmatter with at minimum:

```yaml
---
id: <unique-identifier>
title: <human-readable-title>
status: <draft | in-review | approved | complete>
created_at: <ISO-8601 UTC>
---
```

Additional fields are defined per artifact type (see spec-format, dag-format steering).

---

## project.md Format

Every project starts with a `project.md` manifest:

```yaml
---
name: <project-name>
type: technical | research
status: active | paused | complete
created_at: <ISO-8601 UTC>
goals:
  - "Primary objective"
---
```

Body contains free-form project description, scope, and context.

---

## State File Rules

1. **Never edit `.state/` files manually** — use deterministic scripts from the `state-update` skill
2. **State transitions are one-directional:** `pending → active → complete | blocked | escalated`
3. **Review logs are append-only** — never modify or delete entries
4. **Provenance is assembled, not edited** — use `build-provenance.py`
5. **Lessons learned accumulate** — append, never overwrite

---

## Changelist Convention

Assign prose-only deliverables to `writer` and source, infrastructure, or configuration to `coder`. Split mixed work into disjoint paths and sequence dependent edits. Implementers report added and modified checkout-relative paths, their purposes, supported criteria, and verification performed.

The primary session assembles the canonical changelist from those reports after each implementation iteration and before evidence capture. Use `.state/runs/<run>/waves/<n>/changelist.md` for named runs and `.state/waves/<n>/changelist.md` for legacy runs. Named frontmatter also includes `run_id` and the approved `dag_digest`. For example:

```markdown
---
wave: <n>
iteration: <i>
agent: orchestrator
timestamp: <ISO-8601 UTC>
---

## Files Modified
- `src/auth/login.ts` — Created login handler
- `src/auth/session.ts` — Added session management

## Files Created
- `src/auth/types.ts` — Type definitions for auth module

## Summary
Brief description of what was implemented and why.
```

This file is the primary handoff mechanism between agents within a wave.

## Changelog Convention

For projects that maintain a changelog, update it for each completed change.
Summarize the outcome in the existing format. Link the pull request when
available, or use a stable code review reference or the implementation commit
SHA. Include related issue links when available. Use one entry per distinct
change and update it as references become available.

For delegated work, the primary session assigns one changelog owner for the
change, coordinates edits when waves share the file, and checks the entry
before handing back the work. When a wave covers the changelog, list it in the
wave changelist and capture the updated file before quality checks and review.
If a later reference changes captured contents, refresh affected evidence
using the normal workflow.

If work ends locally before a review or commit exists, record the summary at
handoff and add the reference during the next authorized review or publication
step. When the first available reference is the implementation commit SHA,
record it in a follow-up changelog commit if authorized. Updating references
belongs to the original entry.
