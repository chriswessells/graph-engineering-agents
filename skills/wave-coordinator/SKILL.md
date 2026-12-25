---
name: wave-coordinator
description: "Manages wave lifecycle: generates initiation files, tracks wave progress, and coordinates transitions between waves. Use when starting a new wave or checking wave readiness."
---

# Wave Coordinator

Manages the lifecycle of execution waves within the DAG.

## When to Use

- When starting a new wave (generate initiation file)
- When checking if a wave is ready to start (all dependencies complete)
- When transitioning between waves
- When a wave completes and the next one needs to be prepared

## Scripts

Set `SKILL_DIR` to the directory containing this `SKILL.md` before running
these commands. Run them from the target project root.

### Generate Wave Initiation

Creates the initiation file that starts a wave:

```bash
python3 "$SKILL_DIR/scripts/generate-wave-initiation.py" \
  --wave <n> \
  --project-root <path> \
  [--dry-run]
```

**Behavior:**
- Reads the DAG to find the wave definition
- Collects approved designs assigned to this wave
- Gathers lessons from prior waves (critical/high findings from review logs)
- Generates `.state/waves/<n>/initiation.md` with full context

**Output:** JSON with `success`, `output` path, `wave` number.

**The initiation file contains:**
- Frontmatter with wave metadata
- List of approved designs to implement
- Dependencies from prior waves
- Lessons learned from prior waves
- Agent assignments
- Exit criteria

## Wave Lifecycle

```
1. Check dependencies → all prior waves complete?
2. Generate initiation file
3. Update wave status to "active"
4. Execute: implement → test → review (loop)
5. On completion: update status, document lessons, prepare next wave
```

## Coordination Rules

- A wave cannot start until all waves in its `depends_on` list are `complete`
- Independent waves (no mutual dependencies) may run in parallel
- If a wave is blocked/escalated, independent waves continue
- Each wave's initiation file carries forward lessons from ALL prior waves
- Use the `state-update` skill for status transitions

## Integration with Other Skills

- **state-update:** Use `update-wave-status.py` for status transitions
- **dag-planner:** DAG defines which designs belong to each wave
- **provenance-builder:** Run at wave completion to verify AC satisfaction
