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

### Capture and Register Named-Wave Evidence

For a named wave that has started, update its changelist to include the
implementation files and every declared deliverable. Prepare the applicable
test files, then capture before quality checks or review begin. Repeat
`--test-file` for all applicable test paths relative to the checkout. For
reviews, choose a role (`pe` or `arch`) and an iteration higher than every
published review for that role.

```bash
python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture --test-file tests/test_session_guide.py

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture --test-file tests/test_session_guide.py \
  --review-role pe --review-iteration 1
```

Give each agent its separate capture. Stage its actual report at a checkout-relative
path outside the canonical evidence locations. The quality JSON and review Markdown
frontmatter both carry the returned `run_id`, numeric `wave`, `dag_digest`, and
`snapshot_id`. Quality JSON also carries the actual `result` and `test_files`.
Review frontmatter also carries `review_role` and numeric `review_iteration`, and
the Markdown body carries the structured verdict. Register the reports separately:

```bash
python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-tests --snapshot "$QUALITY_SNAPSHOT" --report staged-quality.json

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-review --snapshot "$REVIEW_SNAPSHOT" --role pe --iteration 1 \
  --report staged-review.md
```

Set the snapshot variables from the corresponding capture outputs. Keep covered
files stable during checks and review. Registration rechecks live scope and bytes
before it publishes the report. If the scope or a covered file changes, capture
the current files and rerun the affected checks or review before registering.

### Build Provenance

Scans the project directory and assembles `provenance.json`:

```bash
python3 "$SKILL_DIR/scripts/build-provenance.py" \
  --project-root <path> \
  [--run <id>] \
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

With `--run`, build from the selected specs and the run's bound wave evidence.
Declared deliverables can be documentation or other files in the checkout.
The canonical output is `.state/runs/<id>/provenance.json`. Use `--output` only
in legacy mode. See the [named-run workflow](../dag-planner/named-runs.md).

### Validate Provenance

Validates an existing provenance file for completeness:

```bash
python3 "$SKILL_DIR/scripts/validate-provenance.py" \
  --project-root <path> \
  [--run <id>] \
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

Named validation checks the expected acceptance criteria and compares the
registered quality and review snapshots independently with current files for
the requested wave or run. A stale report identifies affected paths. Older
named reports without content registration are unverified. Capture, rerun, and
register fresh evidence before rebuilding and validating. Rebuilds preserve
the existing report bindings. The `--provenance-file` option applies to legacy mode.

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
- A completed named wave can refresh its live provenance without changing its
  status or completion timestamp. Prior canonical provenance and test reports
  are recoverable from the [named-run archives](../dag-planner/named-runs.md#refresh-and-recover-completed-evidence).
  Numbered reviews preserve their original paths.
- See `steering/provenance-rules.md` for the full schema and rules
