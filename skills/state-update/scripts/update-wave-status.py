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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from dag_state import (
    WAVE_STATUSES,
    StateError,
    atomic_write,
    project_lock,
    read_wave_status,
    require_current_initiation,
    require_wave_ready,
    wave_status_path,
)
from run_context import (
    EXTERNAL_WAIT, RunContext, external_wait_reason, named_provenance_module,
    protect_legacy_override,
)

VALID_TRANSITIONS = {
    "pending": {"active"},
    "active": {"complete", "blocked", "escalated"},
    "blocked": {"active"},
    "escalated": {"active", "complete"},
    "complete": set(),  # terminal state
}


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
    if current not in WAVE_STATUSES:
        return False, f"Unknown current status: {current}"
    if target not in WAVE_STATUSES:
        return False, f"Unknown target status: {target}"
    if target not in VALID_TRANSITIONS[current]:
        allowed = ", ".join(sorted(VALID_TRANSITIONS[current])) or "none (terminal)"
        return False, (
            f"Invalid transition: {current} → {target}. "
            f"Allowed transitions from '{current}': {allowed}"
        )
    return True, ""


def validate_blocker_options(args: argparse.Namespace) -> None:
    if args.blocker_type == EXTERNAL_WAIT:
        if args.run is None or args.status != "blocked":
            raise StateError("--blocker-type external-wait requires --run and --status blocked")
        if not args.blocker or not args.blocker.strip():
            raise StateError("An external wait requires a nonblank --blocker description")
    if args.resolve_blocker and (args.run is None or args.status != "active"):
        raise StateError("--resolve-blocker requires --run and --status active")


def update_status(args: argparse.Namespace) -> dict:
    if args.wave < 1:
        raise StateError("Wave number must be positive")
    validate_blocker_options(args)
    context = RunContext(args.project_root, args.run)
    explicit_designs = args.designs.split(",") if args.designs else None
    with project_lock(context.project_root):
        if context.run_id is None:
            path = wave_status_path(args.project_root, args.wave)
            protect_legacy_override(path)
            existing = read_wave_status(path, args.wave, allow_missing=True)
            if existing is not None and "run_id" in existing:
                raise StateError("Named wave status must be updated with --run")
        else:
            dag, digest = context.load_plan(require_approval=True)
            wave = context.wave(dag, args.wave)
            path = context.check_state_path(context.wave_file(args.wave, "status.json"))
            existing = context.wave_status(args.wave, digest, allow_missing=True)
        data = existing if existing is not None else create_default_status(args.wave, explicit_designs)
        if context.run_id is not None:
            data.update(run_id=context.run_id, designs=wave["designs"])
            if existing is None:
                data["dag_digest"] = None
        current = data["status"]

        if existing is None and args.status == "pending":
            if context.run_id is not None and explicit_designs is not None and explicit_designs != wave["designs"]:
                raise StateError("--designs does not match the approved wave definition")
            atomic_write(path, json.dumps(data, indent=2))
            return {"success": True, "status": "pending", "wave": args.wave}

        valid, error_msg = validate_transition(current, args.status)
        if not valid:
            raise StateError(error_msg)

        if args.status == "active":
            if context.run_id is None:
                protect_legacy_override(context.wave_file(args.wave, "initiation.md"))
                wave, digest = require_wave_ready(args.project_root, args.wave)
                require_current_initiation(args.project_root, args.wave, digest)
            else:
                reason = external_wait_reason(data)
                if reason and not args.resolve_blocker:
                    raise StateError(f"{reason}. Pass --resolve-blocker after confirming resolution.")
                if args.resolve_blocker and reason is None:
                    raise StateError(f"Wave-{args.wave} has no unresolved external wait")
                context.check_prerequisites(dag, digest, args.wave)
                context.require_current_initiation(args.wave, digest)
            designs = wave["designs"]
            if existing is None and explicit_designs is not None and explicit_designs != designs:
                raise StateError("--designs does not match the approved wave definition")
            if current != "pending" and data.get("dag_digest") != digest:
                raise StateError(f"Cannot resume wave-{args.wave} without matching DAG state")
            data["designs"] = designs
            data["dag_digest"] = digest

        if args.status == "complete" and context.run_id is not None:
            result = named_provenance_module().validate_named_provenance(
                context, dag, digest, wave_number=args.wave,
            )
            if result.get("verdict") != "COMPLETE":
                details = result.get("errors") or result.get("details") or []
                raise StateError(f"Named wave provenance is incomplete: {json.dumps(details)}")
            data["provenance_verified"] = True

        now = datetime.now(timezone.utc).isoformat()
        data["status"] = args.status
        if args.status == "active" and current == "pending":
            data["started_at"] = now
        elif args.status == "active" and current in ("blocked", "escalated"):
            data["iterations"] += 1
            if current == "blocked" and data["blockers"]:
                data["blockers"][-1]["resolved_at"] = now
        elif args.status == "complete":
            data["completed_at"] = now
        elif args.status == "blocked":
            blocker = {
                "description": args.blocker or "Unspecified blocker",
                "blocked_at": now,
                "resolved_at": None,
            }
            if args.blocker_type == EXTERNAL_WAIT:
                blocker["type"] = EXTERNAL_WAIT
            data["blockers"].append(blocker)
        elif args.status == "escalated":
            data["iterations"] += 1

        atomic_write(path, json.dumps(data, indent=2))

    return {
        "success": True,
        "wave": args.wave,
        "previous_status": current,
        "new_status": args.status,
        "timestamp": now,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Update wave status with transition validation"
    )
    parser.add_argument("--wave", type=int, required=True, help="Wave number")
    parser.add_argument(
        "--status",
        required=True,
        choices=sorted(WAVE_STATUSES),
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
    parser.add_argument("--run", help="Named workflow run")
    parser.add_argument(
        "--blocker-type", choices=[EXTERNAL_WAIT],
        help="Record an external wait when blocking a named wave",
    )
    parser.add_argument(
        "--resolve-blocker", action="store_true",
        help="Acknowledge resolution of an external wait when activating a named wave",
    )

    args = parser.parse_args()
    try:
        print(json.dumps(update_status(args)))
    except (StateError, OSError, RuntimeError, UnicodeError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error
    except (KeyError, TypeError) as error:
        print(f"Invalid wave status: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
