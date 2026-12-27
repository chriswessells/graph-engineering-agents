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
reviews, choose `pe` for `adversarial-pe`, `arch` for `adversarial-architect`,
or `prose` for `adversarial-reviewer`. Use an iteration higher than every
published review for that role. For a prose or mixed wave, capture the prose
review separately from the technical reviews.

```bash
python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture --test-file tests/test_session_guide.py

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture --test-file tests/test_session_guide.py \
  --review-role pe --review-iteration 1

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture --test-file tests/test_session_guide.py \
  --review-role prose --review-iteration 1
```

#### Stage reports

From the checkout root, create a temporary directory for the actual reports.

```bash
cd "$CHECKOUT"
stage="$(mktemp -d .graph-reports.XXXXXX)"
```

Give quality its capture and the staged JSON report path under `"$stage"`.
Give each read-only reviewer its separate capture and ask it to return the
capture identity and complete structured review in its response. The parent
stages the review. Registration accepts checkout-relative report paths inside
the checkout and outside `.state/` and `.git/`. If a staging path is rejected,
use the temporary directory and pass the new checkout-relative path.

The quality agent includes `run_id`, numeric `wave`, `dag_digest`, and
`snapshot_id` from its capture, plus the actual `result` and `test_files`.
For each review, the parent checks the returned identity and copies
`run_id`, numeric `wave`, `dag_digest`, `snapshot_id`, `review_role`, and
numeric `review_iteration` from the corresponding capture into the Markdown
frontmatter. The parent copies the whole reviewer-written body verbatim after
the frontmatter. Ask the prose reviewer to start the body with
`## Review Verdict`, followed by its actual `**Verdict:** APPROVED` or
`**Verdict:** NEEDS_REVISION` as the next nonblank line. Set the snapshot
variables from the corresponding captures and register the reports separately.

```bash
python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-tests --snapshot "$QUALITY_SNAPSHOT" --report "$stage/quality.json"

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-review --snapshot "$PE_SNAPSHOT" --role pe --iteration 1 \
  --report "$stage/pe.md"

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-review --snapshot "$PROSE_SNAPSHOT" --role prose --iteration 1 \
  --report "$stage/prose.md"
```

Keep covered files stable during checks and review. Registration rechecks live
scope and bytes before it publishes the report. If the scope or a covered file
changes, capture the current files and rerun the affected checks or review before
registering. The prose report is published at
`.state/runs/<id>/reviews/wave-<n>-prose-<iteration>.md` as supplemental evidence.
Address blocking prose findings in the review loop. Technical approval from PE
or architect is still required for completion, including for prose-only waves.

### Capture and Register Criterion Evidence

A named spec can declare additional requirements for selected acceptance
criteria in its sealed `evidence_requirements` field. See the [named-run
example](../dag-planner/named-runs.md#plan-and-approve). Keep recording the
base wave quality and review. On a started wave, capture each criterion item
before its test or observation review begins. Use the full criterion ID and an
attempt number higher than the last registered attempt for that item. Pass
`--review-role pe` or `--review-role arch` for an observation.

```bash
python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture-item --criterion session-guide/AC-1 --item protocol --attempt 1

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  capture-item --criterion session-guide/AC-5 --item before-after --attempt 1 \
  --review-role pe
```

Use the same [temporary report staging procedure](#stage-reports) for criterion
reports. The criterion test agent stages JSON with the capture's `run_id`,
numeric `wave`, `dag_digest`, `criterion_id`, `item_id`, `evidence_type`,
`artifact_path`, numeric `attempt`, and `snapshot_id`, plus the actual
`result` (`pass` or `fail`).

Give the read-only observation reviewer the captured artifact and its
identity. Ask for that identity and the complete structured review in the
response. The parent checks the identity against the capture, copies the item
fields listed above and captured `review_role` into Markdown frontmatter, and
preserves the returned review body verbatim. Use the capture's `attempt`
for this item review. Keep the staged review separate from the declared
observation artifact. An approved observation can document an incomplete trial
when the criterion calls for documenting the trial's outcome.

Set the snapshot variables to the corresponding capture IDs and register the
staged reports:

```bash
python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-item --criterion session-guide/AC-1 --item protocol --attempt 1 \
  --snapshot "$PROTOCOL_SNAPSHOT" --report "$stage/protocol.json"

python3 "$SKILL_DIR/scripts/record-evidence.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --wave 1 \
  record-item --criterion session-guide/AC-5 --item before-after --attempt 1 \
  --snapshot "$OBSERVATION_SNAPSHOT" --report "$stage/observation-review.md"
```

Registration checks the captured paths and contents and publishes the item's
current `binding.json`. When an item needs fresh evidence, capture again with a
higher attempt, rerun the test or review, then register the new report and rebuild
provenance. A different observation reviewer role still uses the next attempt
number for the same item. Earlier attempts remain available in item history.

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

For each opted-in criterion, validation also checks every declared evidence item
and reports gaps against that criterion. Missing observations or item bindings
are detected against saved provenance without rebuilding. Other criteria remain
traceable when their own evidence and the shared base evidence are valid.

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
