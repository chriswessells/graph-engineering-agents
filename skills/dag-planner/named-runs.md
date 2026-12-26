---
id: named-runs
title: Issue-scoped workflow runs
status: complete
created_at: 2026-12-26T00:00:00Z
---

# Issue-scoped workflow runs

Use a named run for each issue when a checkout holds work from several issues. The checkout remains the artifact root for specs, designs, deliverables, and tests. Choose a run ID of 1–64 lowercase letters, digits, or hyphens, beginning with a letter or digit.

## Plan and approve

From the checkout, set `SKILLS_DIR` to the directory that contains the installed `dag-planner`, `wave-coordinator`, `state-update`, and `provenance-builder` skills. In this repository, use `$PWD/skills`.

```bash
CHECKOUT="$PWD"
SKILLS_DIR="$CHECKOUT/skills"
RUN_ID=issue-12

run_step() {
  local script_path="$1"
  shift
  python3 "$SKILLS_DIR/$script_path" --project-root "$CHECKOUT" --run "$RUN_ID" "$@"
}

run_step dag-planner/scripts/generate-dag.py \
  --spec session-guide --design design-session-guide \
  --deliverable design-session-guide=README.md \
  --deliverable design-session-guide=docs/session-restoration-handoff.md
run_step dag-planner/scripts/validate-dag.py
```

Select approved specs and their corresponding approved designs by ID. Repeat `--spec`, `--design`, and `--deliverable` as needed. Each deliverable path is relative to the checkout. The file may be created during execution. To declare a prerequisite in a different named run, pass `--requires issue-11:1` when generating the DAG. That pins wave 1 of the other run to its sealed plan. The dependent run plans only its own work and waits to start until the prerequisite wave records provenance-verified completion.

By default, a matching approved DAG and a verified terminal wave record remain sufficient even when current evidence fails validation. To require current evidence as well, include `--require-current-prerequisites` with the named plan's selectors and `--requires` arguments. This policy is part of the reviewed DAG digest. To change it for an unstarted run, replan and obtain approval for the new digest. When the stricter policy blocks a wave, [refresh the pinned source wave's evidence](#refresh-and-recover-completed-evidence) and try again. Validation checks current saved provenance against live evidence for the pinned wave. Refreshing its evidence preserves its original completion and plan digest.

For a criterion that needs evidence beyond the wave's quality and review, add a single-line JSON `evidence_requirements` field to the spec's frontmatter before approval. The keys are local acceptance criterion IDs, then item IDs. For example, the `session-guide` spec can require a test for AC-1 and a reviewed observation for AC-5:

```yaml
evidence_requirements: {"AC-1":{"protocol":{"type":"test","path":"tests/test_session_guide.py"}},"AC-5":{"before-after":{"type":"observation","path":"evidence/live-before-after.md"}}}
```

Each item declares exactly `type` (`test` or `observation`) and a normalized checkout-relative `path`. An item ID uses 1–64 lowercase letters, digits, or hyphens and begins with a letter or digit. An observation file can be created during execution. Keep it outside the wave's declared deliverables and selected implementation and base test files, including paths that resolve to the same file. A criterion-specific test may use a file already used in wave quality and still needs its own captured result. The approved plan digest covers the spec bytes, including these requirements.

Have the architect review the selected scope, dependencies, and waves, then record the validator's `digest` with the verdict. Use that exact digest after approval:

```bash
REVIEWED_DIGEST='<digest from the architect’s approval>'
run_step dag-planner/scripts/approve-dag.py --expected-digest "$REVIEWED_DIGEST"
```

The digest covers run identity, selection, selected spec and design content, and plan structure. Changes need fresh review and approval. Named commands use their canonical paths. Supply the run ID consistently and omit alternate file or output paths.

## Execute and record evidence

```bash
run_step wave-coordinator/scripts/generate-wave-initiation.py --wave 1
run_step state-update/scripts/update-wave-status.py --wave 1 --status active
```

The DAG is at `.state/runs/issue-12/dag.json`. The commands record the handoff and status under `.state/runs/issue-12/waves/1/`. The handoff lists same-run wave dependencies and external prerequisites separately. Each external entry includes its run ID, wave number, and pinned DAG digest. The handoff identifies currently verified evidence and calls out any prerequisite accepted on historical completion alone, with a link to the refresh procedure. A pending status records the run and wave, with a null `dag_digest` until activation. Once the wave has started, use the same run and wave for review findings:

```bash
run_step state-update/scripts/append-review-log.py --wave 1 --iteration 1 \
  --agent adversarial-pe --severity medium --finding '<actual review finding>'
```

Write the wave's changelist at `.state/runs/issue-12/waves/1/changelist.md`. Keep the normal changelist fields and include `run_id`, numeric `wave`, and the approved `dag_digest` in frontmatter. List actual implementation files and all declared deliverables in backticks, such as `` `README.md` `` and `` `docs/session-restoration-handoff.md` ``.

Prepare the applicable test files, then capture the wave's files separately before quality checks and review begin. Use `--test-file` for every applicable test file. For a review, capture both the role and the numeric iteration. Choose a higher iteration than every published review for that role.

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture --test-file tests/test_session_guide.py
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture --test-file tests/test_session_guide.py \
  --review-role pe --review-iteration 1
```

Give each agent its capture output. Stage actual reports at checkout-relative paths, such as `staged-quality.json` and `staged-review.md`, distinct from their canonical locations. Use the fields returned by the appropriate capture. Record `pass` only after a passing quality verdict.

```json
{
  "run_id": "issue-12",
  "wave": 1,
  "dag_digest": "<reviewed-digest>",
  "snapshot_id": "<quality-snapshot>",
  "result": "pass",
  "test_files": ["tests/test_session_guide.py"]
}
```

In the staged Markdown review, include `run_id`, numeric `wave`, `dag_digest`, `snapshot_id`, `review_role`, and numeric `review_iteration` in the frontmatter. Use the review's own snapshot ID and the usual review verdict section with its actual `**Verdict:**` field.

After the checks finish, set the snapshot variables from their respective capture outputs and register each report:

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  record-tests --snapshot "$QUALITY_SNAPSHOT" --report staged-quality.json
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  record-review --snapshot "$REVIEW_SNAPSHOT" --role pe --iteration 1 \
  --report staged-review.md
```

Registration verifies the captured file set and contents, then publishes the reports to `.state/runs/issue-12/waves/1/test-results.json` and `.state/runs/issue-12/reviews/wave-1-pe-1.md`. Keep covered files stable while agents check them. If registration reports changed paths, capture the current files and rerun the affected checks before recording fresh evidence. The latest review iteration for each role determines its approval evidence.

If a spec declares criterion-specific items, [capture and register each item](../provenance-builder/SKILL.md#capture-and-register-criterion-evidence) in addition to the base wave evidence. Address it by full criterion ID (`session-guide/AC-5`) and item ID (`before-after`). An approved observation can document deviations or incomplete trials. Its review is maintained separately from the observation artifact. Missing, stale, or unsuccessful item evidence appears against its own criterion in live validation, including when validating previously saved provenance without rebuilding.

Build the run's provenance and validate the active wave before recording completion:

```bash
run_step provenance-builder/scripts/build-provenance.py
run_step provenance-builder/scripts/validate-provenance.py --wave 1
run_step state-update/scripts/update-wave-status.py --wave 1 --status complete
```

The provenance file is `.state/runs/issue-12/provenance.json`. Completion checks the wave's current evidence against that file and records `provenance_verified: true` only after validation passes. Documentation-only waves still need passing test and review evidence. After the last wave, validate the full run:

```bash
run_step provenance-builder/scripts/validate-provenance.py
```

### Refresh and recover completed evidence

Current validation reports stale paths when covered files change and reports earlier named records without content registration as unverified. While those gaps remain, a provenance rebuild records them and preserves prior reports and captures. To refresh a completed wave, capture the current files, rerun quality and review with a new review iteration, register both reports, rebuild provenance, and validate again. Its recorded terminal status and completion timestamp stay in place.

Look in `.state/runs/issue-12/evidence/archive/provenance/` for earlier provenance and `.state/runs/issue-12/waves/1/evidence/archive/test-results/` for replaced quality reports. Each archive filename is the SHA-256 digest of the exact saved file bytes. A bound provenance row's `report_digest` locates the corresponding test report. The original review path locates its numbered review. Receipts under `waves/1/evidence/registrations/` link registered reports to captures under `waves/1/evidence/snapshots/` within the run. Inspect the archived JSON to locate earlier path-only evidence.

## Resume an existing run

Set `RUN_ID` to the saved run ID and call generation without selectors:

```bash
run_step dag-planner/scripts/generate-dag.py
```

This command reads the saved digest, `dag_status`, wave states, and current evidence without changing any plan or artifacts. `dag_status` is the stored plan status and can stay `approved` throughout execution. Use `run_status` to check whether a named run is complete. The command evaluates these states in order.

| Run status | Meaning |
| --- | --- |
| `awaiting_approval` | The saved plan has no approval. |
| `complete` | Every declared wave has a provenance-verified terminal status and the saved provenance report validates against current evidence. |
| `incomplete` | Every wave has a provenance-verified terminal status, but the saved provenance report is missing or fails validation against current evidence. |
| `executing` | At least one wave is active. |
| `ready` | A pending, blocked, or escalated wave is eligible to start or resume. |
| `blocked` | No wave is active or eligible to start or resume. See the wave reasons. |

`external_prerequisites` reports the pinned `run_id`, `wave`, and `dag_digest` for each external prerequisite. An `accepted` historical status means the pinned plan and recorded terminal completion matched. Its evidence status is either `current` or `not_current`. An `invalid` historical status leaves the evidence `not_checked` and blocks execution under both policies. Noncurrent or invalid entries include a diagnostic in `reason`. The `require_current_prerequisites` field shows whether a noncurrent prerequisite also blocks eligibility. Resume, handoff generation and activation do not change the source run.

`next_wave` is the lowest eligible pending, blocked, or escalated wave, or `null`. Adding explicit selection flags requests a replan. After a replan, regenerate any handoff that resume identifies as stale. Use a new run ID for a changed plan after execution has started.

## Legacy runs and migration

Omitting `--run` keeps checkout-wide discovery, `.state/dag.json`, `.state/waves/`, `.state/provenance.json`, and `docs/reviews/`. To continue a legacy run, use those commands without a run ID and retain its existing state and approvals. To move work into named execution, leave the legacy files in place, select the intended approved artifacts in a fresh named run, and record new approval and run-bound evidence. Historical state remains available through the legacy workflow.

Named runs without `evidence_requirements` continue to use wave-wide evidence and can validate current saved provenance without rebuilding. In an opted-in wave, criteria without declarations still use that same base evidence.
