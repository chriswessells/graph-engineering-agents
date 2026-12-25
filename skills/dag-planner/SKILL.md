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
- Writes to `.state/dag.json` (or custom path with `--output`)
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

**Output:** JSON with `verdict` (VALID/INVALID), `errors[]`, `warnings[]`, `wave_count`, `total_designs`.

**Exit codes:** 0 = VALID, 1 = INVALID or error.

## DAG Lifecycle

1. Generate DAG → status: `draft`
2. Submit for review → status: `in-review`
3. Architect approves → status: `approved` (frozen)
4. Execution begins → status: `executing`
5. All waves complete → status: `complete`

## Rules

- A DAG is frozen once approved — wave definitions cannot change
- Wave statuses update during execution but structure does not
- If structural changes are needed, the DAG must be regenerated and re-reviewed
- See `steering/dag-format.md` for the full schema
