# DAG Format

Schema and rules for the execution DAG that drives wave-based development.

---

## File Location

`.state/dag.json` is the legacy DAG. With `--run <id>`, the DAG is at `.state/runs/<id>/dag.json`. Both are created during planning and consumed during execution.

---

## JSON Schema

```json
{
  "version": 1,
  "status": "draft | in-review | approved | executing | complete",
  "created_at": "<ISO-8601 UTC>",
  "approved_at": "<ISO-8601 UTC or null>",
  "approval_digest": "<digest recorded at approval>",
  "waves": [
    {
      "id": "wave-<n>",
      "status": "pending | active | complete | blocked | escalated",
      "designs": ["<design-id>", "..."],
      "depends_on": ["<wave-id>", "..."],
      "initiation_file": ".state/waves/<n>/initiation.md",
      "parallelizable": true | false
    }
  ],
  "provenance": {
    "specs_approved": ["<spec-id>", "..."],
    "designs_approved": ["<design-id>", "..."],
    "dag_review_iterations": "<integer>"
  }
}
```

Draft plans omit `approval_digest` until approval is recorded.

Named plans also record `run_id`, selected specs and designs with checkout-relative paths and file digests, design-scoped deliverables, and pinned `external_dependencies`. This scope is part of the reviewed plan digest. Each external reference names a run and a wave and records that run's approved DAG digest. External readiness requires the referenced wave's matching, provenance-verified terminal status.

New named plans include `approval_protocol: 1` in the reviewed definition. Approval records `approval_review` with the checkout-relative `path` and exact file `sha256` of the canonical architect review. The review at `.state/runs/<id>/reviews/dag-arch-<digest>.md` must have `review_role: adversarial-architect`, matching `run_id` and `dag_digest` frontmatter, and an `APPROVED` structured verdict. Preserve the bound artifact. Historical named plans keep their original seals and report `historical_unbound` through named resume.

---

## Wave Rules

1. **Wave numbering** is sequential starting at 1: `wave-1`, `wave-2`, etc.
2. **Dependencies** reference other wave IDs. Initiation and activation require the target wave to be declared in an `approved` or `executing` DAG whose current digest matches `approval_digest`. Every dependency must have a matching wave identity, `complete` status, and matching `dag_digest` in its `.state/waves/<n>/status.json`. Those files are authoritative for progress.
3. **Parallel execution:** Waves without mutual dependencies CAN run simultaneously. The orchestrator may issue multiple crew calls for independent waves.
4. **Blocked waves:** If a wave is blocked (escalated, waiting on human), independent later waves continue. Only dependent waves wait.
5. **Design grouping:** Designs in the same wave should be independent of each other (can be implemented in parallel within the wave).

---

## Status Transitions

```
pending ──► active ──► complete
                  │
                  ├──► blocked ──► active (after resolution)
                  │
                  └──► escalated ──► active (after human decision)
                                 └──► complete (if human accepts risk)
```

**Valid transitions:**
- `pending → active` — Wave execution begins
- `active → complete` — All acceptance criteria satisfied, reviews approved
- `active → blocked` — Unresolved dependency or external blocker
- `active → escalated` — Max review iterations reached
- `blocked → active` — Blocker resolved
- `escalated → active` — Human provides guidance, iteration continues
- `escalated → complete` — Human accepts risk on remaining findings

**Invalid transitions (rejected by scripts):**
- `complete → *` — Completed waves are immutable
- `pending → complete` — Cannot skip execution
- `pending → blocked` — Can only block during active execution

---

## DAG Validation Rules

The `validate-dag.py` script checks:

1. **No circular dependencies** — Following `depends_on` chains never returns to the same wave
2. **All designs exist** — Every design ID in every wave references a file in `design/`
3. **All designs are approved** — Referenced design files have `status: approved` in frontmatter
4. **Wave ordering respects dependencies** — If wave-2 depends on wave-1, wave-1's index is lower
5. **No orphan designs** — Every approved design appears in exactly one wave
6. **At least one wave** — DAG cannot be empty
7. **Initiation files referenced** — Path format is correct

---

## DAG Lifecycle

1. **draft** — Orchestrator creates initial DAG from approved designs
2. **in-review** — Adversarial-architect reviewing for correctness
3. **approved** — Orchestrator uses `approve-dag.py --project-root <path> --expected-digest <reviewed-digest>` after architect review clears critical and high findings
4. **executing** — At least one wave is active
5. **complete** — All waves are complete

`validate-dag.py` reports the structural `digest` for a valid plan. The architect reviews that plan and records the digest with the approval verdict. `approve-dag.py` checks the reviewed digest against `.state/dag.json` and records `approval_digest` and `approved_at`. The digest covers the plan except for top-level `status`, `approved_at`, `approval_digest`, and per-wave `status`. Each activated wave records that digest as `dag_digest` in its status file.

Before execution, prepare and re-review any changed plan before recording fresh approval. An unstarted legacy plan can be reviewed and approved in place. After any wave has started, preserve its run state and use a separate project root with fresh state for changed plans or progressed legacy plans without a verifiable DAG digest.

The wave handoff records the approved plan's `dag_digest` in `initiation.md` frontmatter. Activation can proceed without a handoff. When one exists, regenerate it before activation if it lacks the current digest.

---

## DAG Generation Logic

The `generate-dag.py` script creates a DAG by:

1. Reading all approved design files from `design/`
2. Extracting `depends_on` from each design's frontmatter (references to other spec/design IDs)
3. Grouping independent designs into waves (designs with no mutual dependencies)
4. Ordering waves by dependency chain depth (deepest dependencies first)
5. Setting all wave statuses to `pending`
6. Writing initial `dag.json`

Use `--output` to write a candidate plan to a separate path. Destinations that resolve to another run's canonical DAG or to canonical wave artifacts are rejected.

---

## Parallelism Rules

- **Between waves:** Independent waves (no `depends_on` relationship) can execute simultaneously
- **Within a wave:** Designs listed in a wave are independent of each other by construction
- **Orchestrator decision:** The orchestrator decides whether to parallelize based on complexity and context window constraints
- **Failure isolation:** If one wave fails/blocks, it does NOT cancel other independent waves already in progress
