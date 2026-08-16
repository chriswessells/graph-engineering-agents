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


def detect_cycles(waves: list[dict]) -> list[str]:
    """Detect circular dependencies using DFS."""
    wave_ids = {w["id"] for w in waves}
    adj = {w["id"]: w.get("depends_on", []) for w in waves}
    
    errors = []
    visited = set()
    in_stack = set()

    def dfs(node, path):
        if node in in_stack:
            cycle = path[path.index(node):] + [node]
            errors.append(f"Circular dependency detected: {' → '.join(cycle)}")
            return
        if node in visited:
            return
        visited.add(node)
        in_stack.add(node)
        for dep in adj.get(node, []):
            if dep not in wave_ids:
                errors.append(f"Wave '{node}' depends on unknown wave '{dep}'")
            else:
                dfs(dep, path + [node])
        in_stack.remove(node)

    for wave_id in wave_ids:
        if wave_id not in visited:
            dfs(wave_id, [])

    return errors


def check_designs_exist(waves: list[dict], project_root: Path) -> list[str]:
    """Check that all referenced designs have corresponding files."""
    errors = []
    design_dir = project_root / "design"

    for wave in waves:
        for design_id in wave.get("designs", []):
            design_file = design_dir / f"{design_id}.md"
            if not design_file.exists():
                errors.append(
                    f"Wave '{wave['id']}' references design '{design_id}' "
                    f"but '{design_file}' does not exist"
                )
    return errors


def check_wave_ordering(waves: list[dict]) -> list[str]:
    """Check that dependencies reference earlier waves (lower index)."""
    errors = []
    wave_index = {w["id"]: i for i, w in enumerate(waves)}

    for wave in waves:
        current_idx = wave_index[wave["id"]]
        for dep in wave.get("depends_on", []):
            if dep in wave_index:
                dep_idx = wave_index[dep]
                if dep_idx >= current_idx:
                    errors.append(
                        f"Wave '{wave['id']}' (index {current_idx}) depends on "
                        f"'{dep}' (index {dep_idx}) which is not earlier in the list"
                    )
    return errors


def check_orphan_designs(waves: list[dict], project_root: Path) -> list[str]:
    """Check that every design file in design/ appears in exactly one wave."""
    errors = []
    design_dir = project_root / "design"

    if not design_dir.exists():
        return errors

    # Collect all designs referenced in waves
    referenced = {}
    for wave in waves:
        for design_id in wave.get("designs", []):
            if design_id in referenced:
                errors.append(
                    f"Design '{design_id}' appears in multiple waves: "
                    f"'{referenced[design_id]}' and '{wave['id']}'"
                )
            else:
                referenced[design_id] = wave["id"]

    # Check for design files not referenced in any wave
    for design_file in design_dir.glob("*.md"):
        design_id = design_file.stem
        if design_id not in referenced:
            errors.append(
                f"Design file '{design_file.name}' exists but is not "
                f"referenced in any wave (orphan)"
            )

    return errors


def check_initiation_paths(waves: list[dict]) -> list[str]:
    """Validate initiation file path format."""
    errors = []
    for wave in waves:
        init_file = wave.get("initiation_file", "")
        wave_num = wave["id"].replace("wave-", "")
        expected_pattern = f".state/waves/{wave_num}/initiation.md"
        if init_file and init_file != expected_pattern:
            errors.append(
                f"Wave '{wave['id']}' has unexpected initiation_file path: "
                f"'{init_file}' (expected '{expected_pattern}')"
            )
    return errors


def validate_dag(dag: dict, project_root: Path) -> dict:
    """Run all validation checks and return verdict."""
    errors = []
    warnings = []

    # Basic structure checks
    if "waves" not in dag:
        errors.append("DAG is missing 'waves' field")
        return {"verdict": "INVALID", "errors": errors, "warnings": warnings}

    waves = dag["waves"]

    if not waves:
        errors.append("DAG has no waves defined")
        return {"verdict": "INVALID", "errors": errors, "warnings": warnings}

    # Run all checks
    errors.extend(detect_cycles(waves))
    errors.extend(check_designs_exist(waves, project_root))
    errors.extend(check_wave_ordering(waves))
    errors.extend(check_initiation_paths(waves))

    # Orphan check is a warning, not an error
    orphan_issues = check_orphan_designs(waves, project_root)
    for issue in orphan_issues:
        if "multiple waves" in issue:
            errors.append(issue)
        else:
            warnings.append(issue)

    verdict = "VALID" if not errors else "INVALID"
    return {
        "verdict": verdict,
        "errors": errors,
        "warnings": warnings,
        "wave_count": len(waves),
        "total_designs": sum(len(w.get("designs", [])) for w in waves),
    }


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

    dag_file = args.dag_file or (args.project_root / ".state" / "dag.json")

    if not dag_file.exists():
        print(json.dumps({"verdict": "INVALID", "errors": [f"DAG file not found: {dag_file}"], "warnings": []}))
        sys.exit(1)

    try:
        with open(dag_file) as f:
            dag = json.load(f)
    except json.JSONDecodeError as e:
        print(json.dumps({"verdict": "INVALID", "errors": [f"Invalid JSON: {e}"], "warnings": []}))
        sys.exit(1)

    result = validate_dag(dag, args.project_root)
    print(json.dumps(result, indent=2))

    sys.exit(0 if result["verdict"] == "VALID" else 1)


if __name__ == "__main__":
    main()
