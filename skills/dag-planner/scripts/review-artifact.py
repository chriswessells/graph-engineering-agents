#!/usr/bin/env python3
"""Show the content fingerprint and report paths for a named artifact review."""

import argparse
import json
from pathlib import Path

from python_version import require_supported_python

require_supported_python()

from dag_state import StateError
from run_context import ARTIFACT_REVIEW_ROLES, RunContext


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True, help="Checkout root")
    parser.add_argument("--run", required=True, help="Named workflow run")
    parser.add_argument("--kind", choices=ARTIFACT_REVIEW_ROLES, required=True)
    parser.add_argument("--artifact-id", required=True)
    args = parser.parse_args()
    try:
        context = RunContext(args.project_root, args.run)
        relative, fields, text = context.read_artifact(args.kind, args.artifact_id)
        if fields.get("status") not in {"draft", "in-review", "approved"}:
            raise StateError(f"{relative} must have status draft, in-review, or approved")
        review = context.artifact_review_info(args.kind, args.artifact_id, text)
        print(json.dumps({"success": True, **review}))
    except (StateError, OSError, RuntimeError) as error:
        print(json.dumps({"success": False, "error": str(error)}))
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
