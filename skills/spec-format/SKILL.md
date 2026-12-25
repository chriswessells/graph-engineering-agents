---
name: spec-format
description: "Scaffolds and validates specification files with acceptance criteria. Use when creating new specs or validating existing ones for completeness before review."
---

# Spec Format

Tools for creating and validating specification files.

## When to Use

- When creating a new specification (MVP or feature spec)
- When validating a spec before submitting for review
- When checking if a spec meets quality gates for approval

## Scripts

Set `SKILL_DIR` to the directory containing this `SKILL.md` before running
these commands. Run them from the target project root.

### Scaffold Spec

Creates a new spec file with correct structure:

```bash
python3 "$SKILL_DIR/scripts/scaffold-spec.py" \
  --id <spec-id> \
  --title "<title>" \
  --output-dir <path>
```

**Behavior:**
- Creates `<output-dir>/<id>.md` with correct frontmatter and section stubs
- Includes placeholder acceptance criteria
- Refuses to overwrite existing files

**Naming convention:**
- MVP: `--id mvp`
- Features: `--id feature-001`, `--id feature-002`, etc.

### Validate Spec

Checks a spec for structural completeness:

```bash
python3 "$SKILL_DIR/scripts/validate-spec.py" <spec-file>
```

**Checks performed:**
1. YAML frontmatter with required fields (id, title, status)
2. Valid status value (draft, in-review, approved)
3. Acceptance Criteria section exists with at least one AC
4. AC format follows `- [ ] AC-N: <description>` pattern
5. AC numbering is sequential
6. Out of Scope section exists
7. No empty AC descriptions

**Output:** JSON with `verdict` (VALID/INVALID), `errors[]`, `warnings[]`, `acceptance_criteria_count`.

**Exit codes:** 0 = VALID, 1 = INVALID.

## Quality Gates

A spec CANNOT be approved if:
- It has no acceptance criteria
- Any AC is untestable or ambiguous
- It has no Out of Scope section
- Frontmatter is missing or incomplete

## Acceptance Criteria Format

Good:
```
- [ ] AC-1: Given valid credentials, POST /login returns 200 with JWT
- [ ] AC-2: Given invalid password, POST /login returns 401
```

Bad:
```
- [ ] AC-1: Login works (not testable)
- [ ] AC-2: System is secure (ambiguous, compound)
```

## See Also

- `steering/spec-format.md` for the full specification standard
