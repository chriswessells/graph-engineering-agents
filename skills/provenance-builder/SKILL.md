---
name: provenance-builder
description: "Builds and validates machine-verifiable provenance chains proving every acceptance criterion is satisfied through spec → design → code → test → review. Use at wave completion and project completion."
---

# Provenance Builder

Assembles and validates evidence chains that prove acceptance criteria are satisfied.

## When to Use

- At wave completion to verify all ACs for that wave are satisfied
- At project completion to validate the full provenance chain
- When the orchestrator needs to check if a project is done
- When debugging gaps in the evidence chain

## Scripts

Set `SKILL_DIR` to the directory containing this `SKILL.md` before running
these commands. Run them from the target project root.

### Build Provenance

Scans the project directory and assembles `provenance.json`:

```bash
python3 "$SKILL_DIR/scripts/build-provenance.py" \
  --project-root <path> \
  [--output <path>] \
  [--dry-run]
```

**Behavior:**
- Scans `specs/` for acceptance criteria
- Scans `design/` for AC-to-component mappings
- Scans `src/`, `infra/` for implementation files (via changelists)
- Scans `tests/` and `.state/waves/<n>/test-results.json` for test evidence
- Scans `docs/reviews/` for approval verdicts
- Assembles the chain and marks each AC as satisfied/partial/unsatisfied

**Output:** JSON with `success`, `output` path, `total_acs`, `satisfied` count, `verdict`.

### Validate Provenance

Validates an existing provenance file for completeness:

```bash
python3 "$SKILL_DIR/scripts/validate-provenance.py" \
  --project-root <path> \
  [--provenance-file <path>] \
  [--wave <n>]
```

**Checks performed:**
- Every AC has a spec file reference that exists
- Every AC has a design file reference that exists
- Every AC has implementation files that exist
- Every AC has test files that exist and tests are passing
- Every AC has at least one review approval file that exists

**Output:** JSON with `verdict` (COMPLETE/INCOMPLETE), `total_acs`, `fully_traced`, `partial`, `unsatisfied`, `missing_*` arrays, `details[]`.

**Exit codes:** 0 = COMPLETE, 1 = INCOMPLETE or error.

**Wave filtering:** Use `--wave <n>` to validate only ACs from a specific wave.

## Evidence Chain

```
AC defined in spec (file exists)
  → Mapped in design (file exists, AC in mapping table)
    → Implemented (source files exist, referenced in changelist)
      → Tested (test files exist, result = pass)
        → Reviewed (review file exists, contains APPROVED)
```

## Rules

- Provenance is assembled, never manually edited
- Once built for a completed wave, that wave's entries are immutable
- See `steering/provenance-rules.md` for the full schema and rules
