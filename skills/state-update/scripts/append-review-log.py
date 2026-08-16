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

VALID_SEVERITIES = {"critical", "high", "medium", "low"}
VALID_AGENTS = {
    "adversarial-reviewer",
    "adversarial-pe",
    "adversarial-architect",
    "quality",
}
VALID_STATUSES = {"open", "resolved", "accepted_risk", "wont_fix"}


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

    # Write to review log
    wave_dir = args.project_root / ".state" / "waves" / str(args.wave)
    wave_dir.mkdir(parents=True, exist_ok=True)
    log_file = wave_dir / "review-log.jsonl"

    with open(log_file, "a") as f:
        f.write(json.dumps(entry) + "\n")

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
