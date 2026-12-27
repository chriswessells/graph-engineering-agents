#!/usr/bin/env python3
"""Report publication status from local evidence and supplied checks."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from publication_evidence import publication_status
from dag_state import project_lock
from run_context import RunContext, StateError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True, help="Artifact checkout")
    parser.add_argument("--run", required=True, help="Named workflow run")
    parser.add_argument("--wave", type=int, required=True, help="Wave number")
    parser.add_argument("--criterion", required=True, metavar="SPEC/AC-N")
    parser.add_argument("--item", required=True, help="Declared publication item ID")
    parser.add_argument("--refresh-report", help="Checkout-relative JSON report of a separately verified check")
    args = parser.parse_args()
    try:
        context = RunContext(args.project_root, args.run)
        with project_lock(context.project_root):
            dag, digest = context.load_plan(require_approval=True, allow_complete=True)
            result = publication_status(
                context, dag, digest, args.wave, args.criterion, args.item,
                refresh_report=args.refresh_report,
            )
    except (StateError, OSError, RuntimeError, UnicodeError) as error:
        print(json.dumps({"success": False, "error": str(error)}), file=sys.stderr)
        raise SystemExit(1) from error
    print(json.dumps({"success": True, **result}, indent=2))


if __name__ == "__main__":
    main()
