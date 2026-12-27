#!/usr/bin/env python3
"""Generate wave initiation file from DAG and lessons learned.

Creates .state/waves/<n>/initiation.md with context for wave execution.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from dag_state import StateError, atomic_write, project_lock, require_wave_ready, wave_initiation_path
from run_context import RunContext, protect_legacy_override

EVIDENCE_REFRESH_GUIDE = (
    "https://github.com/chriswessells/graph-engineering-agents/blob/main/"
    "skills/dag-planner/named-runs.md#refresh-and-recover-completed-evidence"
)


def load_lessons(project_root: Path) -> str:
    """Load lessons learned content."""
    lessons_file = project_root / ".state" / "lessons-learned.md"
    protect_legacy_override(lessons_file)
    if lessons_file.exists():
        return lessons_file.read_text().strip()
    return "No lessons from prior waves."


def get_prior_wave_lessons(context: RunContext, wave_num: int, digest: str) -> str:
    """Get lessons specific to prior waves."""
    lessons = []
    for i in range(1, wave_num):
        if context.run_id is None:
            review_log = context.wave_file(i, "review-log.jsonl")
            protect_legacy_override(review_log)
            if not review_log.exists():
                continue
            with review_log.open() as source:
                findings = [json.loads(line) for line in source if line.strip()]
            if any(not isinstance(finding, dict) or "run_id" in finding for finding in findings):
                raise StateError(f"Legacy review log contains invalid or named-run evidence: {review_log}")
        else:
            findings = context.read_review_log(i, digest)
        critical_high = [f for f in findings if f.get("severity") in ("critical", "high")]
        if critical_high:
            lessons.append(f"### Wave {i} Critical/High Findings")
            for finding in critical_high:
                lessons.append(
                    f"- [{finding['severity']}] {finding['finding']} "
                    f"(agent: {finding['agent']}, status: {finding.get('status', 'unknown')})"
                )
    return "\n".join(lessons) if lessons else "No critical/high findings from prior waves."


def format_external_prerequisite(reference: dict) -> str:
    pinned = (
        f"- `{reference['run_id']}:{reference['wave']}` "
        f"(pinned DAG digest `{reference['dag_digest']}`)"
    )
    if reference["evidence_status"] == "current":
        return f"{pinned}\n  Current evidence verified."
    reason = " ".join(reference["reason"].split()) if reference["reason"] else ""
    return (
        f"{pinned}\n  Historically accepted. Current evidence did not validate."
        f" {reason}\n  [Refresh completed evidence]({EVIDENCE_REFRESH_GUIDE})."
    )


def generate_initiation(context: RunContext, wave_num: int) -> str:
    """Generate the initiation markdown content."""
    if context.run_id is None:
        wave_data, digest = require_wave_ready(context.project_root, wave_num)
        global_lessons = load_lessons(context.project_root)
        run_binding = ""
        dependency_heading = "Dependencies from Prior Waves"
        empty_dependencies = "None — this wave has no dependencies."
        external_section = ""
    else:
        dag, digest = context.load_plan(require_approval=True)
        wave_data = context.wave(dag, wave_num)
        context.wave_status(wave_num, digest, allow_missing=True)
        external_statuses = context.inspect_external_prerequisites(dag)
        context.check_prerequisites(dag, digest, wave_num, external_statuses=external_statuses)
        lessons_path = context.check_state_path(context.state_dir / "lessons-learned.md")
        if lessons_path.exists() and not lessons_path.is_file():
            raise StateError(f"Lessons are not a regular file: {lessons_path}")
        global_lessons = lessons_path.read_text().strip() if lessons_path.exists() else "No lessons from prior waves."
        run_binding = f"run_id: {context.run_id}\n"
        dependency_heading = "Same-run Wave Dependencies"
        empty_dependencies = "None."
        external_dependencies = "\n".join(
            format_external_prerequisite(reference) for reference in external_statuses
        )
        external_section = f"\n\n### External Prerequisites\n{external_dependencies or 'None.'}"
    now = datetime.now(timezone.utc).isoformat()
    lessons_reference = (context.state_dir / "lessons-learned.md").relative_to(context.project_root)

    designs = wave_data.get("designs", [])
    depends_on = wave_data.get("depends_on", [])
    local_dependencies = "\n".join(f"- {dependency}" for dependency in depends_on)
    
    # Build acceptance criteria list from designs
    ac_refs = []
    design_dir = context.project_root / "design"
    for design_id in designs:
        design_file = design_dir / f"{design_id}.md"
        if design_file.exists():
            ac_refs.append(f"- {design_id}: see `design/{design_id}.md`")
        else:
            ac_refs.append(f"- {design_id}: (design file not found)")
    
    # Get lessons from prior waves
    prior_lessons = get_prior_wave_lessons(context, wave_num, digest)
    
    content = f"""---
{run_binding}wave: {wave_num}
status: pending
designs: [{', '.join(designs)}]
depends_on: [{', '.join(depends_on)}]
dag_digest: {digest}
created_at: {now}
---

## Inputs

### Approved Designs
{chr(10).join(ac_refs)}

### {dependency_heading}
{local_dependencies or empty_dependencies}{external_section}

### Lessons from Prior Waves
{prior_lessons}

### Global Lessons
{global_lessons}

## Agent Assignments

- The primary session assigns prose-only deliverables to **writer** and code changes
  to **coder**. For mixed work, assign each role disjoint checkout-relative paths.
- Implementers report changed checkout-relative artifact paths to the primary session.
  The primary session alone writes the canonical wave changelist.
- **quality** runs deterministic checks for documentation and tests critical/high
  acceptance criteria for code. Validate coverage where it applies.
- **adversarial-reviewer** reviews documentation against the acceptance criteria.
- **adversarial-pe** reviews code for bugs, security, performance, and design violations.
- **adversarial-architect** reviews infrastructure changes for blast radius, cost,
  and security posture.
- For named-run provenance, record a current registered approval from **adversarial-pe**
  or **adversarial-architect** for every wave, including prose-only waves.

## Exit Criteria

- All acceptance criteria from the listed designs are passing
- No critical/high review items open
- Applicable documentation checks pass and code coverage meets the threshold for critical/high paths
- State files updated (status.json, review-log.jsonl, changelist.md)
- Lessons documented in `{lessons_reference.as_posix()}`
"""
    return content


def main():
    parser = argparse.ArgumentParser(description="Generate wave initiation file")
    parser.add_argument("--wave", type=int, required=True, help="Wave number")
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print to stdout without writing"
    )
    parser.add_argument("--run", help="Named workflow run")

    args = parser.parse_args()

    try:
        context = RunContext(args.project_root, args.run)
        with project_lock(context.project_root):
            content = generate_initiation(context, args.wave)
            if not args.dry_run:
                if args.run is None:
                    out_path = wave_initiation_path(args.project_root, args.wave)
                    protect_legacy_override(out_path)
                else:
                    out_path = context.check_state_path(context.wave_file(args.wave, "initiation.md"))
                atomic_write(out_path, content)
    except (StateError, OSError, RuntimeError, UnicodeError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"success": False, "error": str(error)}))
        sys.exit(1)

    if args.dry_run:
        print(content)
    else:
        print(json.dumps({
            "success": True,
            "output": str(out_path),
            "wave": args.wave,
        }))
    
    sys.exit(0)


if __name__ == "__main__":
    main()
