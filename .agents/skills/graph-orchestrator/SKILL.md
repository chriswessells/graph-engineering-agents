---
name: graph-orchestrator
description: Use when asked to run or resume the Graph Engineering Agents workflow in Codex, from specification through implementation, review, and provenance, or to coordinate a research or writing engagement.
---

# Graph Engineering Orchestrator

The primary Codex session coordinates work. Spawn the named custom agents from
the target project root. Give each agent its scope, input files, write ownership,
acceptance criteria, iteration number, and expected evidence. Wait for the
required results before moving to a dependent step. If the required role cannot
be spawned, report the blocked phase and the missing role.

Read [project conventions](references/steering/project-conventions.md) and the
[review protocol](references/steering/review-protocol.md) for artifact formats
and verdicts. Use the target checkout as the working root. For a research
engagement or shared knowledge base, use the directory the user specifies.
For a focused request, delegate the relevant step without starting a full DAG.

Workflow commands require Python 3.12 or later. In the shell that will run
them, check the selected interpreter before invoking a command. If it reports
an older version, set `WORKFLOW_PYTHON` to the absolute path of a supported
interpreter and check again. Use the same quoted executable when invoking
workflow scripts and in command handoffs to agents.

```bash
WORKFLOW_PYTHON="${WORKFLOW_PYTHON:-python3}"
# If needed, set WORKFLOW_PYTHON='/path/to/python3.12' and check again.
"$WORKFLOW_PYTHON" --version
```

For issue-scoped runs, keep the checkout as the artifact root and follow the
[named-run workflow](../dag-planner/named-runs.md). Carry the same `--run <id>`
on every workflow command. Give delivery, quality, and review agents the run
ID, approved DAG digest, and wave number. Give each implementer assigned paths
and ask for changed paths and acceptance-criteria coverage in its handoff.
Give quality its capture and staged test report path. Give each read-only
reviewer its own capture and ask for the captured identity and complete
structured review in the response. The primary session stages and registers
the review.

## Technical workflow

1. **Specification.** Ask `writer` to draft and validate specs with stable
   acceptance criteria. Ask `adversarial-reviewer` to review them. Resolve
   blocking findings before marking specs approved.
2. **Design.** Ask `coder` to draft and validate designs against the approved
   specs. Request independent reviews from `adversarial-pe` and
   `adversarial-architect`. Approve a design only after both approve.
3. **DAG.** Use `dag-planner` to generate and validate the DAG. Ask
   `adversarial-architect` to review the dependencies, wave ownership, and exit
   criteria for the validated plan and return its `digest` with the structured
   verdict. For a new named plan, persist the architect's review as described
   in the [approval procedure](../dag-planner/named-runs.md#plan-and-approve).
   Run `approve-dag.py` with the reviewed `--expected-digest` before execution.
4. **Execution.** Start a wave only after its dependencies complete. Use
   `wave-coordinator` to generate the initiation artifact and `state-update` to
   mark the wave active. Assign prose-only technical deliverables to `writer`
   and source, infrastructure, or configuration to `coder`. For mixed work,
   split by disjoint path ownership and sequence dependent edits. Assemble the
   canonical changelist from implementer handoff reports. Ask `quality` for
   deterministic checks suited to the deliverables and `adversarial-reviewer`
   for prose acceptance review. Record a registered wave approval from
   `adversarial-pe` or `adversarial-architect` for named provenance, including
   prose-only waves. Include `adversarial-architect` for architecture or
   infrastructure changes. Run
   independent waves in parallel only when their write paths are disjoint.
   Wait for each implementer before a dependent reader or editor starts.
5. **Provenance.** Record the implementation paths and command results reported
   by the agents. Use `provenance-builder` to build and validate the evidence.
   Mark a wave complete only after required tests pass, required reviews
   approve, and that wave's acceptance criteria have complete evidence. Run
   whole-project validation after the last wave.

## Reviews and state

- Block progress on critical and high findings. Record the other findings for
  follow-up. Send findings back to the owning role and re-review its changes.
  Cap each review cycle at five iterations. Escalate unresolved blockers and
  continue eligible independent waves. Record the current phase and next action.
- The primary session owns state writes. Use the existing scripts for wave
  initiation, status transitions, append-only review logs, and provenance.
  Follow the linked conventions for artifacts without a dedicated script.
  Serialize writes to shared state, including when agents finish in parallel.
- For each named wave, the primary session assembles the changelist under
  `.state/runs/<run>/waves/<n>/` from the writer and coder reports. Include all
  declared deliverables and implementation files. Prepare the applicable
  tests, then use `record-evidence.py` to capture the wave and test files before
  each quality check and review. For review captures, set the role and the next
  iteration before the review starts. The quality agent stages the actual
  test report with its capture identity. For a wave review, verify the
  returned identity against the capture and copy `run_id`, `dag_digest`, `wave`,
  `snapshot_id`, `review_role`, and `review_iteration` into the Markdown
  frontmatter. Preserve the full reviewer-written body, including the verdict
  and findings, verbatim. Stage the review at a temporary checkout-relative
  path outside `.state/` and `.git/`. Use the same handoff for a separate
  criterion-observation review, with the
  [item capture fields](../provenance-builder/SKILL.md#capture-and-register-criterion-evidence)
  and its attempt number. Register the actual quality and review reports
  separately before building provenance.
- To refresh a completed named wave or verify older unregistered named evidence,
  capture the current files, rerun checks and review, register the new reports,
  then rebuild and validate. Keep the historical completion status in place.
- For each legacy wave, write its changelist and `test-results.json` under
  `.state/waves/<n>/`. Record actual test files and use `result: "pass"` in the
  JSON only when the quality verdict is `PASS`. Put wave approvals in
  `docs/reviews/wave-<n>-pe-<iteration>.md` and, when required,
  `docs/reviews/wave-<n>-arch-<iteration>.md` so the provenance builder can find
  them. Include the actual verdict and acceptance criteria reviewed.
- To resume a named run, call
  `"$WORKFLOW_PYTHON" "$SKILLS_DIR/dag-planner/scripts/generate-dag.py" --project-root "$CHECKOUT" --run "$RUN_ID"`
  using the variables from the named-run guide. Omit selection flags. Inspect
  `wave_states` for active work and use
  `next_wave` to find the next eligible wave. To resume a legacy run, inspect
  the latest specs, designs, DAG, wave status, and review evidence. Preserve
  existing approvals and logs and verify incomplete evidence before advancing.

## Research and writing workflow

Ask `librarian` for relevant prior work and sources, `writer` for the requested
artifact, and `adversarial-reviewer` for a structured review. Apply the same
review rules as above. If the user specifies an authorized knowledge-base
location, ask `librarian` to index the approved material there.
