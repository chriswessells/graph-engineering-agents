# DAG Format

Schema and rules for the execution DAG that drives wave-based development.

---

## File Location

`.state/dag.json` — Created during Phase 3 (DAG Planning), consumed during Phase 4 (Wave Execution).

---

## JSON Schema

```json
{
  "version": 1,
  "status": "draft | in-review | approved | executing | complete",
  "created_at": "<ISO-8601 UTC>",
  "approved_at": "<ISO-8601 UTC or null>",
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

---

## Wave Rules

1. **Wave numbering** is sequential starting at 1: `wave-1`, `wave-2`, etc.
2. **Dependencies** reference other wave IDs. A wave cannot start until all dependencies are `complete`.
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
7. **Initiation files referenced** — Path format is correct (existence checked at execution time)

---

## DAG Lifecycle

1. **draft** — Orchestrator creates initial DAG from approved designs
2. **in-review** — Adversarial-architect reviewing for correctness
3. **approved** — No critical/high issues; DAG is frozen
4. **executing** — At least one wave is active
5. **complete** — All waves are complete

Once approved, the DAG structure is frozen. Wave statuses update during execution, but the wave definitions (designs, dependencies) do not change. If a structural change is needed, the DAG must be re-reviewed.

---

## DAG Generation Logic

The `generate-dag.py` script creates a DAG by:

1. Reading all approved design files from `design/`
2. Extracting `depends_on` from each design's frontmatter (references to other spec/design IDs)
3. Grouping independent designs into waves (designs with no mutual dependencies)
4. Ordering waves by dependency chain depth (deepest dependencies first)
5. Setting all wave statuses to `pending`
6. Writing initial `dag.json`

---

## Parallelism Rules

- **Between waves:** Independent waves (no `depends_on` relationship) can execute simultaneously
- **Within a wave:** Designs listed in a wave are independent of each other by construction
- **Orchestrator decision:** The orchestrator decides whether to parallelize based on complexity and context window constraints
- **Failure isolation:** If one wave fails/blocks, it does NOT cancel other independent waves already in progress
