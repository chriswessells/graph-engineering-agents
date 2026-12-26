#!/usr/bin/env python3
"""Generate an execution DAG from approved design files.

Reads design files from design/ directory, extracts depends_on fields,
groups independent designs into waves, and writes .state/dag.json.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from dag_state import StateError, atomic_write, dag_output_path, dag_path, progressed_waves, project_lock


def parse_frontmatter(file_path: Path) -> dict:
    """Extract YAML frontmatter from a markdown file as a simple dict."""
    content = file_path.read_text()
    
    # Match YAML frontmatter between --- delimiters
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return {}
    
    frontmatter = {}
    for line in match.group(1).split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            value = value.strip()
            # Handle list values like [item1, item2]
            if value.startswith("[") and value.endswith("]"):
                items = value[1:-1].split(",")
                frontmatter[key] = [item.strip().strip("\"'") for item in items if item.strip()]
            # Handle quoted strings
            elif value.startswith(("'", '"')) and value.endswith(("'", '"')):
                frontmatter[key] = value[1:-1]
            else:
                frontmatter[key] = value
    return frontmatter


def build_dependency_graph(designs: dict[str, dict]) -> dict[str, set[str]]:
    """Build a dependency graph from design frontmatter.
    
    Returns: {design_id: set of design_ids it depends on}
    """
    graph = {}
    for design_id, meta in designs.items():
        deps = meta.get("depends_on", [])
        if isinstance(deps, str):
            deps = [deps] if deps else []
        # Map spec dependencies to design dependencies
        design_deps = set()
        for dep in deps:
            # If dep is a spec id, look for matching design
            dep_design = f"design-{dep}" if not dep.startswith("design-") else dep
            if dep_design in designs and dep_design != design_id:
                design_deps.add(dep_design)
        graph[design_id] = design_deps
    return graph


def topological_layers(graph: dict[str, set[str]]) -> list[list[str]]:
    """Group nodes into parallel layers using Kahn's algorithm.
    
    Returns layers where each layer's nodes have no dependencies on each other.
    """
    # Calculate in-degrees
    in_degree = {node: 0 for node in graph}
    for node, deps in graph.items():
        for dep in deps:
            if dep in in_degree:
                pass  # dep already counted
        # Actually count how many things depend on each node
    
    # Recalculate: in_degree[node] = number of deps node has that are in the graph
    in_degree = {node: len(deps & set(graph.keys())) for node, deps in graph.items()}
    
    layers = []
    remaining = dict(graph)
    
    while remaining:
        # Find all nodes with no unresolved dependencies
        ready = [
            node for node, deps in remaining.items()
            if not deps.intersection(remaining.keys()) or len(deps.intersection(set(remaining.keys()))) == 0
        ]
        
        if not ready:
            # Circular dependency — take everything remaining
            ready = list(remaining.keys())
        
        # More precise: nodes whose dependencies are all resolved (not in remaining)
        ready = [
            node for node in remaining
            if not remaining[node].intersection(set(remaining.keys()) - {node})
        ]
        
        if not ready:
            # Fallback: break cycle by picking first
            ready = [next(iter(remaining))]
        
        ready.sort()  # Deterministic ordering
        layers.append(ready)
        
        for node in ready:
            del remaining[node]
    
    return layers


def generate_dag(project_root: Path) -> dict:
    """Generate DAG from approved designs."""
    design_dir = project_root / "design"
    
    if not design_dir.exists():
        return {"error": "No design/ directory found"}
    
    # Read all design files
    designs = {}
    for design_file in sorted(design_dir.glob("*.md")):
        meta = parse_frontmatter(design_file)
        design_id = meta.get("id", design_file.stem)
        status = meta.get("status", "draft")
        if status == "approved":
            designs[design_id] = meta
    
    if not designs:
        return {"error": "No approved designs found in design/"}
    
    # Build dependency graph and compute layers
    dep_graph = build_dependency_graph(designs)
    layers = topological_layers(dep_graph)
    
    # Build waves
    now = datetime.now(timezone.utc).isoformat()
    waves = []
    for i, layer in enumerate(layers, 1):
        wave_id = f"wave-{i}"
        # Determine dependencies: which earlier waves contain our deps
        wave_deps = []
        for design_id in layer:
            for dep in dep_graph.get(design_id, set()):
                # Find which wave contains this dependency
                for j, earlier_layer in enumerate(layers[:i-1], 1):
                    if dep in earlier_layer:
                        dep_wave = f"wave-{j}"
                        if dep_wave not in wave_deps:
                            wave_deps.append(dep_wave)
        
        waves.append({
            "id": wave_id,
            "status": "pending",
            "designs": sorted(layer),
            "depends_on": sorted(wave_deps),
            "initiation_file": f".state/waves/{i}/initiation.md",
            "parallelizable": len(layer) > 1,
        })
    
    dag = {
        "version": 1,
        "status": "draft",
        "created_at": now,
        "approved_at": None,
        "waves": waves,
        "provenance": {
            "specs_approved": sorted(set(
                designs[d].get("spec", d.replace("design-", ""))
                for d in designs
            )),
            "designs_approved": sorted(designs.keys()),
            "dag_review_iterations": 0,
        },
    }
    
    return dag


def main():
    parser = argparse.ArgumentParser(description="Generate execution DAG from approved designs")
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument(
        "--output", type=Path, default=None,
        help="Output path (default: <project-root>/.state/dag.json)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print DAG to stdout without writing"
    )

    args = parser.parse_args()

    dag = generate_dag(args.project_root)
    
    if "error" in dag:
        print(json.dumps({"verdict": "ERROR", "error": dag["error"]}))
        sys.exit(1)
    
    output = json.dumps(dag, indent=2)
    
    if args.dry_run:
        print(output)
    else:
        canonical_path = dag_path(args.project_root)
        out_path = args.output or canonical_path
        try:
            with project_lock(args.project_root):
                destination, is_canonical = dag_output_path(args.project_root, out_path)
                canonical = dag_path(args.project_root.resolve())
                is_hardlink = not is_canonical and (
                    destination.exists() and canonical.exists() and destination.samefile(canonical)
                )
                if (is_canonical or is_hardlink) and progressed_waves(args.project_root):
                    raise StateError(
                        "Cannot regenerate the current DAG after wave execution has started; "
                        "use --output for a separate candidate"
                    )
                if is_hardlink:
                    raise StateError("DAG output is a hard link to the current DAG; use its canonical path")
                atomic_write(destination, output + "\n")
        except (StateError, OSError, RuntimeError) as error:
            print(json.dumps({"verdict": "ERROR", "error": str(error)}))
            sys.exit(1)
        print(json.dumps({
            "success": True,
            "output": str(out_path),
            "waves": len(dag["waves"]),
            "designs": sum(len(w["designs"]) for w in dag["waves"]),
        }))
    
    sys.exit(0)


if __name__ == "__main__":
    main()
