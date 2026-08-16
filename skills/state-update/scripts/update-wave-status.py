#!/usr/bin/env python3
"""Update wave status in .state/waves/<n>/status.json.

Enforces valid state transitions:
  pending → active
  active → complete | blocked | escalated
  blocked → active
  escalated → active | complete
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

VALID_STATUSES = {"pending", "active", "complete", "blocked", "escalated"}

VALID_TRANSITIONS = {
    "pending": {"active"},
    "active": {"complete", "blocked", "escalated"},
    "blocked": {"active"},
    "escalated": {"active", "complete"},
    "complete": set(),  # terminal state
}


def load_status(status_file: Path) -> dict:
    """Load existing status or create default."""
    if status_file.exists():
        with open(status_file) as f:
            return json.load(f)
    return None


def create_default_status(wave: int, designs: list[str] | None = None) -> dict:
    """Create a new default status structure."""
    return {
        "wave": wave,
        "status": "pending",
        "started_at": None,
        "completed_at": None,
        "iterations": 0,
        "designs": designs or [],
        "blockers": [],
    }


def validate_transition(current: str, target: str) -> tuple[bool, str]:
    """Check if a state transition is valid."""
    if current not in VALID_STATUSES:
        return False, f"Unknown current status: {current}"
    if target not in VALID_STATUSES:
        return False, f"Unknown target status: {target}"
    if target not in VALID_TRANSITIONS[current]:
        allowed = ", ".join(sorted(VALID_TRANSITIONS[current])) or "none (terminal)"
        return False, (
            f"Invalid transition: {current} → {target}. "
            f"Allowed transitions from '{current}': {allowed}"
        )
    return True, ""


def main():
    parser = argparse.ArgumentParser(
        description="Update wave status with transition validation"
    )
    parser.add_argument("--wave", type=int, required=True, help="Wave number")
    parser.add_argument(
        "--status",
        required=True,
        choices=sorted(VALID_STATUSES),
        help="Target status",
    )
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument(
        "--designs",
        type=str,
        default=None,
        help="Comma-separated design IDs (for initial creation only)",
    )
    parser.add_argument(
        "--blocker",
        type=str,
        default=None,
        help="Blocker description (when transitioning to blocked)",
    )

    args = parser.parse_args()

    wave_dir = args.project_root / ".state" / "waves" / str(args.wave)
    status_file = wave_dir / "status.json"

    # Load or create status
    status_data = load_status(status_file)

    if status_data is None:
        # First time — create with pending status
        designs = args.designs.split(",") if args.designs else []
        status_data = create_default_status(args.wave, designs)

        # If target is pending, just write the default
        if args.status == "pending":
            wave_dir.mkdir(parents=True, exist_ok=True)
            with open(status_file, "w") as f:
                json.dump(status_data, f, indent=2)
            print(json.dumps({"success": True, "status": "pending", "wave": args.wave}))
            sys.exit(0)

        # Otherwise validate transition from pending
        current_status = "pending"
    else:
        current_status = status_data["status"]

    # Validate transition
    valid, error_msg = validate_transition(current_status, args.status)
    if not valid:
        print(error_msg, file=sys.stderr)
        sys.exit(1)

    # Apply transition
    now = datetime.now(timezone.utc).isoformat()
    status_data["status"] = args.status

    if args.status == "active" and current_status == "pending":
        status_data["started_at"] = now
    elif args.status == "active" and current_status in ("blocked", "escalated"):
        # Resuming — increment iteration count
        status_data["iterations"] += 1
        if current_status == "blocked" and status_data["blockers"]:
            # Clear the last blocker on resume
            status_data["blockers"][-1]["resolved_at"] = now
    elif args.status == "complete":
        status_data["completed_at"] = now
    elif args.status == "blocked":
        blocker_entry = {
            "description": args.blocker or "Unspecified blocker",
            "blocked_at": now,
            "resolved_at": None,
        }
        status_data["blockers"].append(blocker_entry)
    elif args.status == "escalated":
        status_data["iterations"] += 1

    # Write updated status
    wave_dir.mkdir(parents=True, exist_ok=True)
    with open(status_file, "w") as f:
        json.dump(status_data, f, indent=2)

    print(
        json.dumps(
            {
                "success": True,
                "wave": args.wave,
                "previous_status": current_status,
                "new_status": args.status,
                "timestamp": now,
            }
        )
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
