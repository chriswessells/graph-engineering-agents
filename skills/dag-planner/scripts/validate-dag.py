#!/usr/bin/env python3
"""Validate a DAG file (.state/dag.json) for structural correctness.

Checks:
1. No circular dependencies between waves
2. All referenced designs exist in design/ directory
3. Wave ordering respects depends_on (lower index waves come first)
4. No orphan designs (every approved design in design/ appears in exactly one wave)
5. At least one wave exists
6. Initiation file paths are correctly formatted
"""

import argparse
import json
import sys
from pathlib import Path

from python_version import require_supported_python

require_supported_python()

from dag_state import StateError, dag_digest, dag_path, project_lock, read_object
from dag_validation import validate_dag
from run_context import RunContext, protect_legacy_override


def main():
    parser = argparse.ArgumentParser(description="Validate DAG structure")
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument(
        "--dag-file", type=Path, default=None,
        help="Path to dag.json (default: <project-root>/.state/dag.json)"
    )
    parser.add_argument("--run", help="Named workflow run")

    args = parser.parse_args()

    dag_file = args.dag_file or dag_path(args.project_root)
    try:
        if args.run is not None:
            if args.dag_file is not None:
                raise StateError("--dag-file cannot override a named run's canonical DAG")
            context = RunContext(args.project_root, args.run)
            with project_lock(context.project_root):
                dag, digest = context.load_plan(allow_complete=True)
            result = {
                "verdict": "VALID", "errors": [], "warnings": [], "run_id": context.run_id,
                "wave_count": len(dag["waves"]), "total_designs": len(dag["scope"]["designs"]),
                "digest": digest,
            }
        else:
            protect_legacy_override(dag_file)
            dag = read_object(dag_file, "DAG file")
            if "run_id" in dag:
                raise StateError("A named DAG must be validated with --run")
            result = validate_dag(dag, args.project_root)
            if result["verdict"] == "VALID":
                result["digest"] = dag_digest(dag)
    except (StateError, OSError, RuntimeError) as error:
        result = {"verdict": "INVALID", "errors": [str(error)], "warnings": []}
    print(json.dumps(result, indent=2))

    sys.exit(0 if result["verdict"] == "VALID" else 1)


if __name__ == "__main__":
    main()
