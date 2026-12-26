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


from dag_state import StateError, dag_digest, dag_path, read_object
from dag_validation import validate_dag


def main():
    parser = argparse.ArgumentParser(description="Validate DAG structure")
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument(
        "--dag-file", type=Path, default=None,
        help="Path to dag.json (default: <project-root>/.state/dag.json)"
    )

    args = parser.parse_args()

    dag_file = args.dag_file or dag_path(args.project_root)
    try:
        dag = read_object(dag_file, "DAG file")
        result = validate_dag(dag, args.project_root)
        if result["verdict"] == "VALID":
            result["digest"] = dag_digest(dag)
    except (StateError, OSError) as error:
        result = {"verdict": "INVALID", "errors": [str(error)], "warnings": []}
    print(json.dumps(result, indent=2))

    sys.exit(0 if result["verdict"] == "VALID" else 1)


if __name__ == "__main__":
    main()
