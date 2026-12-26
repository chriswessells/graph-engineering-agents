---
name: dag-planner
description: "Creates and validates execution DAGs from approved design documents. Use when transitioning from design phase to wave execution planning, or when validating an existing DAG structure."
---

# DAG Planner

Creates parallel execution plans (DAGs) from approved designs and validates them for structural correctness.

## When to Use

- After all designs are approved and ready for implementation
- When the orchestrator needs to plan wave execution order
- When validating an existing DAG after modifications
- When checking if a DAG is ready for execution

## Scripts

Set `SKILL_DIR` to the directory containing this `SKILL.md` before running
these commands. Run them from the target project root.

For one issue in an existing checkout, use `--run <id>` on planner commands and
explicit `--spec` and `--design` selection at creation. Before planning a new
named run, [record the spec and design verdicts](artifact-approvals.md) for the
reviewed content. See the
[named-run workflow](named-runs.md) for selectors, approval, and read-only resume.

### Generate DAG

Creates a new DAG from approved designs in `design/`:

```bash
python3 "$SKILL_DIR/scripts/generate-dag.py" \
  --project-root <path> \
  [--output <path>] \
  [--dry-run]
```

**Behavior:**
- Reads all `*.md` files in `design/` with `status: approved` in frontmatter
- Groups independent designs into waves using topological sort
- Respects `depends_on` fields in design frontmatter
- Writes to `.state/dag.json`. Use `--output` to save a candidate at a separate path. The generator rejects destinations that resolve to another run's canonical DAG or to canonical wave artifacts.
- `--dry-run` prints to stdout without writing

**Output:** JSON with `success`, `output` path, `waves` count, `designs` count.

### Validate DAG

Validates an existing DAG for structural correctness:

```bash
python3 "$SKILL_DIR/scripts/validate-dag.py" \
  --project-root <path> \
  [--dag-file <path>]
```

**Checks performed:**
1. No circular dependencies between waves
2. All referenced designs exist as files in `design/`
3. Wave ordering respects `depends_on` (dependencies have lower index)
4. No design appears in multiple waves
5. At least one wave exists
6. Initiation file paths are correctly formatted

**Output:** JSON with `verdict` (VALID/INVALID), `errors[]`, `warnings[]`, `wave_count`, `total_designs`, and `digest` for a valid plan.

**Exit codes:** 0 = VALID, 1 = INVALID or error.

### Record DAG Approval

Give the architect the validated DAG and its `digest`. After the architect returns an `APPROVED` verdict for that digest, use the reviewed digest to approve the plan:

```bash
python3 "$SKILL_DIR/scripts/approve-dag.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" \
  --expected-digest "$REVIEWED_DIGEST"
```

The script validates the current plan again and exits nonzero if its digest differs from the reviewed digest. It records `approval_digest`, `approved_at`, and the `approved` status together. Repeating approval for the same already-approved plan preserves its existing approval.

**Output:** JSON with `success`, `digest`, `approved_at`, and `output`.

New named plans use `approval_protocol: 1`. The named approver requires the architect's structured Markdown review at `.state/runs/<id>/reviews/dag-arch-<digest>.md`. Its frontmatter identifies `review_role: adversarial-architect`, `run_id`, and the exact `dag_digest`. The first two nonblank body lines must be `## Review Verdict` and `**Verdict:** APPROVED`. See the [named-run approval example](named-runs.md#plan-and-approve).

The named result and resume output include `approval_review_status` and `approval_review`. A current binding reports `bound` and includes the review path and exact file SHA-256. An unsealed plan reports `not_approved`. An existing seal created before review binding reports `historical_unbound` and retains its original approval. Regenerate an older unsealed named draft using its selectors before review. Omit `--run` to use the legacy approval interface.

New named plans also bind the spec and design approval reports into the plan
digest. Preserve those reports after sealing. Historical named seals keep the
approval rules under which they were created.

## DAG Lifecycle

1. Generate DAG → status: `draft`
2. Submit for review → status: `in-review`
3. Record the architect's approval with `approve-dag.py` → status: `approved` (frozen)
4. Execution begins → status: `executing`
5. All waves complete → status: `complete`

Named-run scripts can leave the saved plan status at `approved` throughout execution. To report execution or completion, read `run_status` in the read-only named resume output. See [named-run lifecycle states](named-runs.md#resume-an-existing-run) for the evidence requirements. Legacy mode retains its existing plan and output format.

## Rules

- Initiation and activation accept `approved` or `executing` plans with a matching approval digest.
- Before any wave has started, a changed plan requires validation and fresh architect approval. A draft using the current approval rules can receive its first approval in place.
- If any wave has started, use a new run ID for a changed named plan. For a changed legacy plan or a legacy run whose status records lack a DAG digest, use a separate project root with fresh run state. Preserve the existing run and its evidence.
- See `steering/dag-format.md` for the full schema
