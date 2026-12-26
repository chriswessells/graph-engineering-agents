---
name: state-update
description: "Deterministic state file updates for DAG progress, wave status, and review logs. Use when updating .state/ files during wave execution to ensure consistency and valid transitions."
---

# State Update Operations

All state mutations in `.state/` MUST use these scripts for consistency. Never edit state files manually.

## When to Use

- When a wave changes status (pending → active → complete)
- When recording a review finding
- When a wave is blocked or escalated
- When resuming a blocked/escalated wave

## Scripts

Set `SKILL_DIR` to the directory containing this `SKILL.md` before running
these commands. Run them from the target project root.

### Update Wave Status

Transitions wave status with validation:

```bash
python3 "$SKILL_DIR/scripts/update-wave-status.py" \
  --wave <n> \
  --status <pending|active|complete|blocked|escalated> \
  --project-root <path> \
  [--run <id>] \
  [--designs "design-a,design-b"] \
  [--blocker "description"] \
  [--blocker-type external-wait | --resolve-blocker]
```

**Valid transitions:**
- `pending → active` (wave execution begins)
- `active → complete` (all ACs satisfied, reviews approved)
- `active → blocked` (requires `--blocker`)
- `active → escalated` (max iterations reached)
- `blocked → active` (blocker resolved)
- `escalated → active` (human provides guidance)
- `escalated → complete` (human accepts risk)

**Invalid transitions are rejected with exit code 1.**

Every transition to `active`, including direct activation and resumption, checks the current DAG's approval and the declared prerequisite wave status files. A readiness failure exits nonzero and leaves the status artifact untouched. Activation records the approved DAG's `dag_digest` in the wave status and uses the approved design assignments.

Direct activation is supported when no initiation file exists. If one exists, its frontmatter must carry the current plan's `dag_digest`. Regenerate the initiation file before activating if its digest is missing or differs.

With `--run`, status lives under `.state/runs/<id>/waves/<n>/`. Every transition to `complete` verifies the wave's current provenance and records `provenance_verified: true` in the same status update. See the [named-run workflow](../dag-planner/named-runs.md) for the evidence commands.

Use `--blocker-type external-wait` with `--run`, `--status blocked`, and a nonblank `--blocker` description when work depends on an outside action. The wave stays blocked until an operator explicitly acknowledges resolution. Omit the blocker type for ordinary retryable blockers, which the status command resolves during ordinary activation.

Before acknowledging resolution, refresh the named resume output, check the current wait for the selected run and wave, and confirm the outside action is complete. Use `--resolve-blocker` with `--run` and `--status active` to acknowledge that wait. The command requires an outstanding external wait and applies the usual readiness checks. Successful activation records the blocker resolution and the active status together. A failed activation leaves the wait outstanding. See the [external wait example](../dag-planner/named-runs.md#wait-for-outside-action).

**Output:** JSON with `success`, `wave`, `previous_status`, `new_status`, `timestamp`.

### Append Review Log

Records a review finding:

```bash
python3 "$SKILL_DIR/scripts/append-review-log.py" \
  --wave <n> \
  --agent <adversarial-reviewer|adversarial-pe|adversarial-architect|quality> \
  --severity <critical|high|medium|low> \
  --finding "description" \
  --project-root <path> \
  [--run <id>] \
  [--status <open|resolved|accepted_risk|wont_fix>] \
  [--location "file:line"] \
  [--category "security"] \
  [--recommendation "how to fix"] \
  [--iteration <n>]
```

**Behavior:**
- Appends a JSON line to `.state/waves/<n>/review-log.jsonl`
- With `--run`, appends to `.state/runs/<id>/waves/<n>/review-log.jsonl` and records the run, wave, and approved DAG digest.
- Never overwrites existing entries (append-only)
- Creates the wave directory if it doesn't exist
- Validates required fields

**Output:** JSON with `success`, `wave`, `agent`, `severity`, `log_file`, `timestamp`.

## Rules

1. Always use these scripts — never write to `.state/` directly
2. State transitions are one-directional (no backwards movement)
3. Review logs are append-only
4. `--designs` is only used when creating a new wave for the first time
5. `--blocker` should always be provided when transitioning to `blocked`
