---
name: design-format
description: "Scaffolds and validates design files that map acceptance criteria to components. Use when creating designs from approved specs or validating designs before review."
---

# Design Format

Tools for creating and validating design files.

## When to Use

- When creating a new design from an approved spec
- When validating a design before submitting for review
- When checking if all ACs from the spec are covered in the design

## Scripts

Set `SKILL_DIR` to the directory containing this `SKILL.md` before running
these commands. Run them from the target project root.

### Scaffold Design

Creates a new design file from a referenced spec:

```bash
python3 "$SKILL_DIR/scripts/scaffold-design.py" \
  --spec <path-to-spec-file> \
  --output-dir <path>
```

**Behavior:**
- Reads the spec file and extracts acceptance criteria
- Creates `<output-dir>/design-<spec-id>.md` with correct structure
- Pre-populates the AC mapping table with all ACs from the spec
- Refuses to overwrite existing files

### Validate Design

Checks a design for structural completeness:

```bash
python3 "$SKILL_DIR/scripts/validate-design.py" \
  <design-file> \
  [--specs-dir <path>]
```

**Checks performed:**
1. YAML frontmatter with required fields (id, spec, status)
2. Valid status value (draft, in-review, approved)
3. Required sections exist (Architecture, Component Breakdown, Mapping to Acceptance Criteria)
4. Referenced spec file exists (when `--specs-dir` provided)
5. All ACs from the referenced spec appear in the mapping table

**Output:** JSON with `verdict` (VALID/INVALID), `errors[]`, `warnings[]`.

**Exit codes:** 0 = VALID, 1 = INVALID.

## Required Sections

Every design MUST contain:
- `## Architecture` — High-level system structure
- `## Component Breakdown` — Individual components needed
- `## Mapping to Acceptance Criteria` — Table mapping each AC to a component and approach

## Design Lifecycle

1. Scaffold from approved spec
2. Fill in architecture, components, and AC mapping
3. Validate locally
4. Submit for review (adversarial-pe + adversarial-architect)
5. Iterate until approved

## See Also

- `steering/project-conventions.md` for file naming conventions
