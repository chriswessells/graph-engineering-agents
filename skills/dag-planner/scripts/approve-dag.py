#!/usr/bin/env python3
"""Record architect approval for the reviewed definition of the current DAG."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dag_state import (
    StateError,
    atomic_write,
    dag_digest,
    dag_output_path,
    dag_path,
    has_approval,
    progressed_waves,
    project_lock,
    read_object,
)
from dag_validation import validate_dag


def approve_dag(project_root: Path, expected_digest: str) -> dict:
    path = dag_path(project_root)
    with project_lock(project_root):
        destination, _ = dag_output_path(project_root, path)
        dag = read_object(path, "DAG")
        result = validate_dag(dag, project_root)
        if result["verdict"] != "VALID":
            raise StateError("Invalid DAG: " + "; ".join(result["errors"]))

        digest = dag_digest(dag)
        if digest != expected_digest:
            raise StateError("Reviewed DAG digest does not match the current definition")

        approved = has_approval(dag, digest)
        progressed = progressed_waves(project_root)
        if progressed and (
            not approved or any(record.get("dag_digest") != digest for record in progressed)
        ):
            raise StateError(
                "Cannot approve a changed or unsealed DAG after wave execution has started; "
                "use a fresh run for the changed plan"
            )

        if not approved:
            if dag.get("status") not in ("draft", "in-review", "approved"):
                raise StateError("DAG must be draft, in-review, or an unstarted approved plan")
            dag["status"] = "approved"
            dag["approved_at"] = datetime.now(timezone.utc).isoformat()
            dag["approval_digest"] = digest
            atomic_write(destination, json.dumps(dag, indent=2) + "\n")

    return {"success": True, "digest": digest, "approved_at": dag["approved_at"], "output": str(path)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True, help="Project root directory")
    parser.add_argument("--expected-digest", required=True, help="Digest recorded by the architect")
    args = parser.parse_args()
    try:
        print(json.dumps(approve_dag(args.project_root, args.expected_digest)))
    except (StateError, OSError, RuntimeError) as error:
        print(json.dumps({"success": False, "error": str(error)}))
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
