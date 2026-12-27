#!/usr/bin/env python3
"""Capture and register content-bound test or review evidence for a named wave."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from named_evidence import WAVE_REVIEW_ROLES, capture_snapshot, register_report
from dag_state import project_lock
from criterion_evidence import capture_item, register_item
from run_context import RunContext, StateError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True, help="Artifact checkout")
    parser.add_argument("--run", required=True, help="Named workflow run")
    parser.add_argument("--wave", type=int, required=True, help="Wave number")
    commands = parser.add_subparsers(dest="command", required=True)

    capture = commands.add_parser("capture", help="Capture the files before quality checks or review")
    capture.add_argument("--test-file", action="append", required=True, help="Checkout-relative test path")
    capture.add_argument("--review-role", choices=WAVE_REVIEW_ROLES)
    capture.add_argument("--review-iteration", type=int)

    tests = commands.add_parser("record-tests", help="Register an actual quality report")
    review = commands.add_parser("record-review", help="Register an actual review report")
    review.add_argument("--role", choices=WAVE_REVIEW_ROLES, required=True)
    review.add_argument("--iteration", type=int, required=True)
    item_capture = commands.add_parser("capture-item", help="Capture the files for a required criterion item")
    item_record = commands.add_parser("record-item", help="Register the result for a required criterion item")
    for command in (item_capture, item_record):
        command.add_argument("--criterion", required=True, metavar="SPEC/AC-N")
        command.add_argument("--item", required=True)
        command.add_argument("--attempt", type=int, required=True)
    item_capture.add_argument("--review-role", choices=("pe", "arch"))
    for command in (tests, review, item_record):
        command.add_argument("--snapshot", required=True, help="Snapshot ID captured before checking")
        command.add_argument(
            "--report", required=True,
            help="Checkout-relative staged report path outside .state/ and .git/",
        )

    args = parser.parse_args()
    try:
        context = RunContext(args.project_root, args.run)
        with project_lock(context.project_root):
            dag, digest = context.load_plan(require_approval=True, allow_complete=True)
            context.wave(dag, args.wave)
            status = context.wave_status(args.wave, digest, allow_missing=True)
            if status is None or status["status"] == "pending":
                raise StateError(f"Run {args.run!r} wave-{args.wave} has not started")
            if args.command == "capture":
                result = capture_snapshot(
                    context, dag, digest, args.wave, args.test_file,
                    role=args.review_role, iteration=args.review_iteration,
                )
            elif args.command == "capture-item":
                result = capture_item(
                    context, dag, digest, args.wave, args.criterion, args.item, args.attempt,
                    role=args.review_role,
                )
            elif args.command == "record-item":
                result = register_item(
                    context, dag, digest, args.wave, args.criterion, args.item, args.attempt,
                    args.snapshot, args.report,
                )
            else:
                result = register_report(
                    context, dag, digest, args.wave, args.snapshot, args.report,
                    role=getattr(args, "role", None), iteration=getattr(args, "iteration", None),
                )
    except (StateError, OSError, UnicodeError, RuntimeError) as error:
        print(json.dumps({"success": False, "error": str(error)}), file=sys.stderr)
        raise SystemExit(1) from error
    print(json.dumps({"success": True, **result}, indent=2))


if __name__ == "__main__":
    main()
