---
id: named-runs
title: Issue-scoped workflow runs
status: complete
created_at: 2026-12-26T00:00:00Z
---

# Issue-scoped workflow runs

Use a named run for each issue when a checkout holds work from several issues. The checkout remains the artifact root for specs, designs, deliverables, and tests. Choose a run ID of 1–64 lowercase letters, digits, or hyphens, beginning with a letter or digit.

## Select a Python interpreter

Named workflow commands require Python 3.12 or later. Check the interpreter in
the same shell that will run the commands. If it reports an older version, set
`WORKFLOW_PYTHON` to the absolute path of a supported interpreter and check again.

```bash
WORKFLOW_PYTHON="${WORKFLOW_PYTHON:-python3}"
# If needed, set WORKFLOW_PYTHON='/path/to/python3.12' and check again.
"$WORKFLOW_PYTHON" --version
```

## Plan and approve

From the checkout, set `SKILLS_DIR` to the directory that contains the installed `dag-planner`, `wave-coordinator`, `state-update`, and `provenance-builder` skills. In this repository, use `$PWD/skills`. For a new run, [record the approvals for the selected spec and design versions](artifact-approvals.md) before generating the DAG.

```bash
CHECKOUT="$PWD"
SKILLS_DIR="$CHECKOUT/skills"
RUN_ID=issue-12

run_step() {
  local script_path="$1"
  shift
  "$WORKFLOW_PYTHON" "$SKILLS_DIR/$script_path" --project-root "$CHECKOUT" --run "$RUN_ID" "$@"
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

Each item declares `type` (`test` or `observation`) and a normalized checkout-relative `path`. An observation may also declare an opt-in `publication` target. See the [publication evidence guide](publication-evidence.md) for releasing to a separate remote, registering the verified publication, and supplying later checks. An item ID uses 1–64 lowercase letters, digits, or hyphens and begins with a letter or digit. An observation file can be created during execution. Keep it outside the wave's declared deliverables and selected implementation and base test files, including paths that resolve to the same file. A criterion-specific test may use a file already used in wave quality and still needs its own captured result. The approved plan digest covers the spec bytes, including these requirements.

Have `adversarial-architect` review the selected scope, dependencies, and waves for the validator's exact `digest`. Persist the architect's returned review at `.state/runs/<run>/reviews/dag-arch-<digest>.md`, substituting the run ID and reviewed digest. Put the title in frontmatter. The first nonblank body line must be `## Review Verdict`, followed by `**Verdict:** APPROVED` as the next nonblank line. Put findings and summary after the verdict:

```markdown
---
id: issue-12-dag-architect-review
title: Architect review of issue-12 DAG
status: approved
created_at: <ISO-8601 UTC>
review_role: adversarial-architect
run_id: issue-12
dag_digest: <reviewed-digest>
---

## Review Verdict

**Verdict:** APPROVED
```

Use the digest recorded in the architect's actual approval:

```bash
REVIEWED_DIGEST='<digest from the architect’s approval>'
run_step dag-planner/scripts/approve-dag.py --expected-digest "$REVIEWED_DIGEST"
```

The named approver reads the canonical review and checks the role, run, digest, and structured verdict. It records the review's checkout-relative path and SHA-256 of its exact bytes in `approval_review`. Preserve that file after sealing. The plan digest covers run identity, selection, selected spec and design content, and plan structure. Changes need fresh review and approval. Named commands use their canonical paths. Supply the run ID consistently and omit alternate file or output paths.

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

Assign prose to `writer` and source, infrastructure, or configuration to `coder`. For a mixed wave, assign disjoint paths and sequence dependent edits. Ask each implementer to report added and modified files and the criteria they address. The primary session alone assembles the canonical changelist at `.state/runs/issue-12/waves/1/changelist.md`. Keep the normal changelist fields and include `run_id`, numeric `wave`, and the approved `dag_digest` in frontmatter. List actual implementation files and all declared deliverables in backticks.

### Worked example: a prose-only technical wave

The plan above can deliver a session restoration guide without production code changes. Use an approved `session-guide` spec with a criterion requiring the README to link to the guide and the guide to explain the handoff after session restoration. Approve a corresponding `design-session-guide` design that assigns both paths to wave 1. Then follow the same planning commands and architect approval before starting the wave.

Give `writer` the criterion and ownership of `README.md` and `docs/session-restoration-handoff.md`. Ask for a README link to `docs/session-restoration-handoff.md` and a guide headed `Session restoration handoff` that explains what to recover and how to continue. The writer reports the two changed files and the criterion addressed. The primary session uses that report to list both paths in backticks in the canonical changelist.

Ask `quality` to prepare `tests/test_session_guide.py` for deterministic checks of the README link and its target. For example:

```python
from pathlib import Path


def test_session_guide():
    checkout = Path(__file__).resolve().parents[1]
    guide_path = Path("docs/session-restoration-handoff.md")
    readme = (checkout / "README.md").read_text(encoding="utf-8")
    guide = (checkout / guide_path).read_text(encoding="utf-8")
    assert f"]({guide_path.as_posix()})" in readme
    assert "# Session restoration handoff" in guide.splitlines()


if __name__ == "__main__":
    test_session_guide()
```

Capture the test and review snapshots with the commands below before quality runs `"$WORKFLOW_PYTHON" tests/test_session_guide.py` and reviewers start their checks. Ask `adversarial-reviewer` to verify that the guide meets the prose criterion and obtain a separate structured wave review from `adversarial-pe` for named provenance. Register the actual quality, prose, and PE reports, then build, validate, and complete the wave with the normal commands below. A mixed wave uses the same separate captures and reports alongside any other reviews its changes require.

### Capture, register, and complete

Prepare the applicable test files, then capture the wave's files separately before quality checks and review begin. Use `--test-file` for every applicable test file. For a review, capture both the role and the numeric iteration. Choose a higher iteration than every published review for that role. Use `prose` for `adversarial-reviewer`, `pe` for `adversarial-pe`, and `arch` for `adversarial-architect`.

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture --test-file tests/test_session_guide.py
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture --test-file tests/test_session_guide.py \
  --review-role pe --review-iteration 1
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture --test-file tests/test_session_guide.py \
  --review-role prose --review-iteration 1
```

From the checkout root, create a temporary staging directory for the actual reports.

```bash
cd "$CHECKOUT"
stage="$(mktemp -d .graph-reports.XXXXXX)"
```

Give the quality agent its capture output and the staged test report path `$stage/quality.json`. Give each read-only reviewer its own capture output and ask it to return the capture identity and the full structured review in its response. The parent stages the returned reviews at `$stage/pe.md` and `$stage/prose.md`. Registration requires checkout-relative paths inside the checkout and outside `.state/` and `.git/`. If registration rejects a report path, copy the report into the temporary directory and pass the new checkout-relative path. Record `pass` only after a passing quality verdict.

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

The parent checks the identity returned by each reviewer against its capture. In each staged Markdown review, the parent copies `run_id`, numeric `wave`, `dag_digest`, `snapshot_id`, `review_role`, and numeric `review_iteration` from the capture into the frontmatter. The parent then copies the reviewer-written body verbatim, including verdict and findings. Ask the prose reviewer to start that body with `## Review Verdict`, followed by its actual `**Verdict:** APPROVED` or `**Verdict:** NEEDS_REVISION` as the next nonblank line. Address blocking prose findings in the review loop.

After the checks finish, set the snapshot variables from their respective capture outputs and register each report:

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  record-tests --snapshot "$QUALITY_SNAPSHOT" --report "$stage/quality.json"
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  record-review --snapshot "$PE_SNAPSHOT" --role pe --iteration 1 \
  --report "$stage/pe.md"
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  record-review --snapshot "$PROSE_SNAPSHOT" --role prose --iteration 1 \
  --report "$stage/prose.md"
```

Registration verifies the captured file set and contents, then publishes `test-results.json` under `.state/runs/issue-12/waves/1/` and `wave-1-pe-1.md` and `wave-1-prose-1.md` under `.state/runs/issue-12/reviews/`. Keep covered files stable while agents check them. If registration reports changed paths, capture the current files and rerun the affected checks before recording fresh evidence. Prose review evidence is supplemental. Wave completion requires registered PE or architect approval, including for a documentation-only wave. The latest review iteration for each technical role determines its approval evidence.

If a spec declares criterion-specific items, [capture and register each item](../provenance-builder/SKILL.md#capture-and-register-criterion-evidence) in addition to the base wave evidence. Address it by full criterion ID (`session-guide/AC-5`) and item ID (`before-after`). An approved observation can document deviations or an incomplete trial when the criterion calls for documenting that outcome. For observation reviews, the parent stages and registers the returned review separately from the observation artifact, using the item's capture identity and attempt number. Missing, stale, or unsuccessful item evidence appears against its own criterion in live validation, including when validating previously saved provenance without rebuilding.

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

Resume also reports `approval_review_status`. `bound` includes the saved `approval_review` path and SHA-256, `not_approved` describes an unsealed plan, and `historical_unbound` identifies a named seal created before review binding. Historical seals remain valid under their original digest and stay unbound on identical retries. For an older unsealed draft, regenerate using its selectors, review the new digest, then run approval. Legacy invocations without a run ID keep the existing approval interface.

### Wait for outside action

When an active wave needs an outside action, such as an account holder signing in, record what must happen before the wave can continue.

```bash
run_step state-update/scripts/update-wave-status.py --wave 1 --status blocked \
  --blocker-type external-wait --blocker 'Wait for the account holder to sign in'
run_step dag-planner/scripts/generate-dag.py
```

In `wave_states`, the waiting wave has `status: blocked`, `eligible: false`, and a `reason` prefixed with `External wait:`. Resume skips it when selecting `next_wave` and can still select a ready independent wave. If no wave is active or eligible, `run_status` is `blocked` and `next_wave` is `null`.

When the outside action is complete, rerun `generate-dag.py` to refresh the displayed wait. Confirm the current reason for the selected run and wave has been addressed before acknowledging it.

```bash
run_step state-update/scripts/update-wave-status.py --wave 1 --status active \
  --resolve-blocker
```

The status command applies the existing readiness checks and records resolution when activation succeeds. Activation of a waiting wave requires this acknowledgement. Ordinary retryable blockers, including older records without a blocker type, can resume through the existing activation command when ready.

See the [provider readiness example](provider-readiness.md) for an authenticated wave that repeats a capability probe before clearing the wait.

## Legacy runs and migration

Omitting `--run` keeps checkout-wide discovery, `.state/dag.json`, `.state/waves/`, `.state/provenance.json`, and `docs/reviews/`. To continue a legacy run, use those commands without a run ID and retain its existing state and approvals. To move work into named execution, leave the legacy files in place, select the intended approved artifacts in a fresh named run, and record new approval and run-bound evidence. Historical state remains available through the legacy workflow.

Named runs without `evidence_requirements` continue to use wave-wide evidence and can validate current saved provenance without rebuilding. In an opted-in wave, criteria without declarations still use that same base evidence.
