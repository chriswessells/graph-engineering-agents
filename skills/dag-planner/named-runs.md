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

The DAG is at `.state/runs/issue-12/dag.json`. The commands record the handoff and status under `.state/runs/issue-12/waves/1/`. The handoff lists same-run wave dependencies and external prerequisites separately. Each external entry includes its run ID, wave number, and pinned DAG digest. A pending status records the run and wave, with a null `dag_digest` until activation. Once the wave has started, use the same run and wave for review findings:

```bash
run_step state-update/scripts/append-review-log.py --wave 1 --iteration 1 \
  --agent adversarial-pe --severity medium --finding '<actual review finding>'
```

Pass `run_id`, `wave`, and approved `dag_digest` to the agents. Use those fields in the changelist and structured review frontmatter and in the test-results JSON. The scripts populate identity fields for the initiation, status, and review log.

- **Changelist** at `.state/runs/issue-12/waves/1/changelist.md`. Keep the normal changelist fields and add the run identity in frontmatter. List actual implementation paths in backticks under the file list. Include each declared deliverable, for example `` `README.md` `` and `` `docs/session-restoration-handoff.md` ``.
- **Structured review** at `.state/runs/issue-12/reviews/wave-1-pe-1.md` or `wave-1-arch-1.md`. Add `run_id: issue-12`, `wave: 1`, and `dag_digest: <reviewed-digest>` to the normal frontmatter. Include the review verdict section and actual `**Verdict:**` field. The latest iteration for each role determines its approval evidence.
- **Test results** at `.state/runs/issue-12/waves/1/test-results.json`. Use actual test files relative to the checkout and record `pass` only after a passing quality verdict.

```json
{
  "run_id": "issue-12",
  "wave": 1,
  "dag_digest": "<reviewed-digest>",
  "result": "pass",
  "test_files": ["tests/test_session_guide.py"]
}
```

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

`next_wave` is the lowest eligible pending, blocked, or escalated wave, or `null`. Adding explicit selection flags requests a replan. After a replan, regenerate any handoff that resume identifies as stale. Use a new run ID for a changed plan after execution has started.

## Legacy runs and migration

Omitting `--run` keeps checkout-wide discovery, `.state/dag.json`, `.state/waves/`, `.state/provenance.json`, and `docs/reviews/`. To continue a legacy run, use those commands without a run ID and retain its existing state and approvals. To move work into named execution, leave the legacy files in place, select the intended approved artifacts in a fresh named run, and record new approval and run-bound evidence. Historical state remains available through the legacy workflow.
