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
  [--run <id>] \
  [--dry-run]
```

**Behavior:**
- Checks the recorded approval of the current DAG and resolves the declared wave
- Verifies that all declared prerequisites are complete in their authoritative wave status files for this DAG
- Collects approved designs assigned to this wave
- Gathers lessons from prior waves (critical/high findings from review logs)
- Generates `.state/waves/<n>/initiation.md` or, with `--run`, `.state/runs/<id>/waves/<n>/initiation.md` with full context

**Output:** JSON with `success`, `output` path, `wave` number.

**The initiation file contains:**
- Frontmatter with wave metadata and the approved plan's `dag_digest`
- List of approved designs to implement
- Dependencies from prior waves
- Lessons learned from prior waves
- Role routing, implementer handoff, and review requirements
- Exit criteria

## Wave Lifecycle

```
1. Record architect approval of the reviewed DAG with approve-dag.py
2. Generate initiation file
3. Update wave status to "active" after initiation succeeds
4. Assign deliverables, assemble the changelist, run quality checks, and review
5. On completion: update status, document lessons, prepare next wave
```

## Coordination Rules

- Initiation and activation both require a matching approval digest on an `approved` or `executing` DAG, a declared target wave, and a `complete` status for every declared prerequisite. Each prerequisite's `.state/waves/<n>/status.json` must identify that wave and carry the same DAG digest.
- If an existing initiation file lacks `dag_digest` or carries an earlier plan's digest, regenerate it under the current approved plan before activating the wave.
- A readiness failure exits nonzero and leaves initiation and status artifacts untouched.
- A named run also verifies each declared cross-run prerequisite against the pinned plan and the external wave's provenance-verified completion. See the [named-run workflow](../dag-planner/named-runs.md).
- Route prose-only technical deliverables to `writer` and source, infrastructure, or configuration to `coder`. In a mixed wave, assign disjoint paths and sequence dependent work.
- The primary session assembles the canonical wave changelist from implementer reports before capturing evidence. Ask `quality` for checks suited to the deliverables, including deterministic documentation checks.
- Use `adversarial-reviewer` for prose acceptance review. Named provenance also needs a registered `adversarial-pe` or `adversarial-architect` wave approval, including for prose-only waves.
- Independent waves (no mutual dependencies) may run in parallel
- If a wave is blocked/escalated, independent waves continue
- Each wave's initiation file carries forward lessons from ALL prior waves
- Use the `state-update` skill for status transitions

## Integration with Other Skills

- **state-update:** Use `update-wave-status.py` for status transitions
- **dag-planner:** DAG defines which designs belong to each wave
- **provenance-builder:** Run at wave completion to verify AC satisfaction
