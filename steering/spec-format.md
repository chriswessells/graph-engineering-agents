# Spec Format

Standards for specification files created by the writer agent.

---

## File Location

All specs live in `specs/` at the project root:
- `specs/mvp.md` — Always the first spec (minimum viable product)
- `specs/feature-001.md`, `specs/feature-002.md`, ... — Additional feature specs

---

## Required Frontmatter

```yaml
---
id: <unique-identifier>  # e.g., "mvp", "feature-001"
title: <human-readable title>
status: draft | in-review | approved
created_at: <ISO-8601 UTC>
updated_at: <ISO-8601 UTC>
depends_on: []  # List of spec IDs this spec requires
acceptance_criteria_count: <integer>
---
```

---

## Required Sections

Every spec MUST contain these sections in order:

### 1. Overview

Brief description of what this spec covers and why it exists. 2-4 paragraphs maximum.

### 2. Goals

Bulleted list of what this spec aims to achieve. Each goal is a high-level outcome.

### 3. Acceptance Criteria

The most critical section. Each criterion MUST be:
- **Testable** — A test can be written to verify it passes or fails
- **Unambiguous** — No interpretation required; two people would agree on pass/fail
- **Atomic** — Tests one thing, not a compound statement
- **Unique** — Not duplicated or overlapping with another AC

Format:
```markdown
- [ ] AC-1: <description>
- [ ] AC-2: <description>
```

Example of GOOD acceptance criteria:
```markdown
- [ ] AC-1: Given a valid email and password, POST /auth/login returns 200 with a JWT token
- [ ] AC-2: Given an invalid password, POST /auth/login returns 401 with error message
- [ ] AC-3: JWT tokens expire after 1 hour and cannot be used after expiration
```

Example of BAD acceptance criteria:
```markdown
- [ ] AC-1: The auth system works correctly (not testable, not specific)
- [ ] AC-2: Users can log in (ambiguous — what constitutes "can log in"?)
- [ ] AC-3: The system is secure and performs well (compound, unmeasurable)
```

### 4. Out of Scope

Explicit list of what this spec does NOT cover. Prevents scope creep and clarifies boundaries.

### 5. Dependencies (optional)

External systems, services, or other specs that this work depends on.

### 6. Open Questions (optional)

Unresolved questions that may affect implementation. These should be resolved before the spec moves to `approved` status.

---

## Spec Lifecycle

1. **draft** — Writer creates initial version
2. **in-review** — Adversarial-reviewer is examining the spec
3. **approved** — No critical/high issues remain; ready for design phase

---

## Quality Gates

A spec CANNOT be approved if:
- It has no acceptance criteria
- Any acceptance criteria are untestable or ambiguous
- It references undefined dependencies without acknowledging them as open questions
- It has no "Out of Scope" section (everything has boundaries)

---

## Numbering Convention

- MVP spec is always `id: mvp`
- Feature specs are numbered sequentially: `feature-001`, `feature-002`, etc.
- The number has no priority meaning — it's just ordering
- Acceptance criteria within a spec: `AC-1`, `AC-2`, etc. (sequential within the spec)
- Global AC reference format: `<spec-id>/AC-<n>` (e.g., `feature-001/AC-3`)
