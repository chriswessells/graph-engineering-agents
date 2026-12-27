#!/usr/bin/env python3
"""Append a review finding to .state/waves/<n>/review-log.jsonl.

Each entry is a single JSON line with required fields:
  wave, agent, severity, finding, timestamp

Optional fields: status, location, category, recommendation
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from dag_state import StateError, atomic_write, project_lock
from run_context import RunContext, protect_legacy_override

VALID_SEVERITIES = {"critical", "high", "medium", "low"}
VALID_AGENTS = {
    "adversarial-reviewer",
    "adversarial-pe",
    "adversarial-architect",
    "quality",
}
VALID_STATUSES = {"open", "resolved", "accepted_risk", "wont_fix"}


def append_entry(path: Path, entry: dict) -> None:
    """Publish the append without mutating any existing hard-link aliases."""
    previous = ""
    if path.exists():
        if not path.is_file():
            raise StateError(f"Review log is not a regular file: {path}")
        with path.open(encoding="utf-8", newline="") as source:
            previous = source.read()
    if "run_id" not in entry:
        for line in previous.splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict) or "run_id" in record:
                raise StateError(f"Legacy review log contains invalid or named-run evidence: {path}")
    if previous and not previous.endswith("\n"):
        previous += "\n"
    atomic_write(path, previous + json.dumps(entry) + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="Append a review finding to the wave review log"
    )
    parser.add_argument("--wave", type=int, required=True, help="Wave number")
    parser.add_argument(
        "--agent",
        required=True,
        choices=sorted(VALID_AGENTS),
        help="Reviewing agent ID",
    )
    parser.add_argument(
        "--severity",
        required=True,
        choices=sorted(VALID_SEVERITIES),
        help="Finding severity",
    )
    parser.add_argument(
        "--finding", required=True, help="Description of the finding"
    )
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument(
        "--status",
        choices=sorted(VALID_STATUSES),
        default="open",
        help="Finding status (default: open)",
    )
    parser.add_argument(
        "--location", type=str, default=None, help="File path and line/section reference"
    )
    parser.add_argument(
        "--category", type=str, default=None, help="Domain-specific category"
    )
    parser.add_argument(
        "--recommendation", type=str, default=None, help="How to fix the issue"
    )
    parser.add_argument(
        "--iteration", type=int, default=None, help="Review iteration number"
    )

    parser.add_argument("--run", help="Named workflow run")
    args = parser.parse_args()

    # Validate finding is not empty
    if not args.finding.strip():
        print("Error: --finding cannot be empty", file=sys.stderr)
        sys.exit(1)

    # Build log entry
    now = datetime.now(timezone.utc).isoformat()
    entry = {
        "wave": args.wave,
        "agent": args.agent,
        "severity": args.severity,
        "finding": args.finding.strip(),
        "status": args.status,
        "timestamp": now,
    }

    # Add optional fields
    if args.location:
        entry["location"] = args.location
    if args.category:
        entry["category"] = args.category
    if args.recommendation:
        entry["recommendation"] = args.recommendation
    if args.iteration is not None:
        entry["iteration"] = args.iteration

    try:
        context = RunContext(args.project_root, args.run)
        with project_lock(context.project_root):
            if args.run is None:
                log_file = args.project_root / ".state" / "waves" / str(args.wave) / "review-log.jsonl"
                protect_legacy_override(log_file)
            else:
                dag, digest = context.load_plan(require_approval=True, allow_complete=True)
                context.wave(dag, args.wave)
                state = context.wave_status(args.wave, digest, allow_missing=True)
                if state is None or state["status"] == "pending":
                    raise StateError(f"Run {context.run_id!r} wave-{args.wave} has not started")
                log_file = context.check_state_path(context.wave_file(args.wave, "review-log.jsonl"))
                context.read_review_log(args.wave, digest)
                entry.update(run_id=context.run_id, dag_digest=digest)
            append_entry(log_file, entry)
    except (StateError, OSError, RuntimeError, UnicodeError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)

    print(
        json.dumps(
            {
                "success": True,
                "wave": args.wave,
                "agent": args.agent,
                "severity": args.severity,
                "log_file": str(log_file),
                "timestamp": now,
            }
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
