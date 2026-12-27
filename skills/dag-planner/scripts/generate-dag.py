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

from python_version import require_supported_python

require_supported_python()

from dag_state import (
    StateError, atomic_write, dag_digest, dag_output_path, dag_path, dag_shape_errors, has_approval,
    progressed_waves, project_lock,
)
from run_context import (
    ARCHITECT_REVIEW_PROTOCOL, ARTIFACT_APPROVAL_PROTOCOL, RunContext, approval_review_details,
    external_wait_reason, named_provenance_module, protect_legacy_override,
)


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
    
    dep_graph = build_dependency_graph(designs)
    return assemble_dag(designs, dep_graph)


def assemble_dag(designs: dict, dep_graph: dict, state_directory: str = ".state") -> dict:
    """Build the wave layout for a validated set of selected designs."""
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
            "initiation_file": f"{state_directory}/waves/{i}/initiation.md",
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


def dependency_ids(value: str) -> list[str]:
    if value.startswith("[") and value.endswith("]"):
        return [entry.strip().strip("\"'") for entry in value[1:-1].split(",") if entry.strip()]
    return [value] if value else []


def external_designs(context: RunContext, references: list[str]) -> tuple[list[dict], dict]:
    external = []
    identities = {}
    for value in sorted(references):
        run_id, separator, wave = value.partition(":")
        if not separator or not re.fullmatch(r"[1-9][0-9]*", wave) or run_id == context.run_id:
            raise StateError(f"Invalid cross-run prerequisite: {value!r}; expected RUN:WAVE")
        number = int(wave)
        try:
            source = RunContext(context.project_root, run_id)
            dag, digest = source.load_plan(require_approval=True, allow_complete=True)
            source_wave = source.wave(dag, number)
        except StateError as error:
            raise StateError(f"External prerequisite {value}: {error}") from error
        external.append({"run_id": run_id, "wave": number, "dag_digest": digest})
        for design_id in source_wave["designs"]:
            spec_id = dag["scope"]["designs"][design_id]["spec"]
            for key in {design_id, spec_id}:
                identities.setdefault(key, set()).add((value, design_id))
    return external, identities


def generate_named_dag(context: RunContext, args: argparse.Namespace) -> dict:
    if not args.spec or not args.design:
        raise StateError("A named plan requires both --spec and --design selections")
    for flag, values in (("--spec", args.spec), ("--design", args.design), ("--requires", args.requires)):
        if len(values) != len(set(values)):
            raise StateError(f"Duplicate {flag} selection")

    specs = {key: context.artifact_record("spec", key)[0] for key in sorted(args.spec)}
    designs = {}
    metadata = {}
    local_ids = {}
    for key in sorted(args.design):
        record, fields, _ = context.artifact_record("design", key)
        if record["spec"] not in specs:
            raise StateError(f"Design {key!r} refers to unselected spec {record['spec']!r}")
        designs[key], metadata[key] = record, fields
        for identifier in {key, record["spec"]}:
            local_ids.setdefault(identifier, set()).add(key)

    deliverables = {}
    for value in sorted(args.deliverable):
        design_id, separator, path = value.partition("=")
        if not separator or design_id not in designs:
            raise StateError(f"Invalid deliverable {value!r}; expected SELECTED-DESIGN=PATH")
        context.confined_artifact(path, must_exist=False)
        deliverables.setdefault(design_id, []).append(path)

    external, origins = external_designs(context, args.requires)
    graph = {key: set() for key in designs}
    for design_id, fields in metadata.items():
        for dependency in dependency_ids(fields.get("depends_on", "")):
            owners = local_ids.get(dependency, set())
            prior = origins.get(dependency, set())
            if len(owners) + len(prior) != 1:
                raise StateError(f"Unselected or ambiguous dependency {dependency!r} for design {design_id!r}")
            graph[design_id].update(owners)

    local_layers = topological_layers(graph)
    layer_index = {key: number for number, layer in enumerate(local_layers) for key in layer}
    if any(layer_index[dependency] >= layer_index[key] for key in graph for dependency in graph[key]):
        raise StateError("Selected designs have a circular dependency")

    state_directory = context.state_dir.relative_to(context.project_root).as_posix()
    dag = assemble_dag(metadata, graph, state_directory)
    dag["run_id"] = context.run_id
    dag["approval_protocol"] = ARCHITECT_REVIEW_PROTOCOL
    dag["scope"] = {"specs": specs, "designs": designs, "deliverables": deliverables}
    dag["external_dependencies"] = external
    if args.require_current_prerequisites:
        dag["require_current_prerequisites"] = True
    context.check_plan(dag)
    return dag


def named_run_status(
    context: RunContext, dag: dict, digest: str, sealed: bool,
    states: list[dict], next_wave: int | None,
) -> str:
    if not sealed:
        return "awaiting_approval"
    # RunContext rejects terminal state without its verified provenance marker.
    if all(wave["status"] == "complete" for wave in states):
        try:
            result = named_provenance_module().validate_named_provenance(context, dag, digest)
        except StateError:
            # A missing identity binding or invalid report cannot prove completion.
            return "incomplete"
        return "complete" if result["verdict"] == "COMPLETE" else "incomplete"
    if any(wave["status"] == "active" for wave in states):
        return "executing"
    return "ready" if next_wave is not None else "blocked"


def resume_named_run(context: RunContext) -> dict:
    dag, digest = context.load_plan(allow_complete=True)
    sealed = has_approval(dag, digest, allow_complete=True)
    summary = named_provenance_module().summarize_named_evidence(context, dag, digest) if sealed else {}
    external_statuses = context.inspect_external_prerequisites(dag)
    next_wave = None
    states = []
    for number in range(1, len(dag["waves"]) + 1):
        record = context.wave_status(number, digest, allow_missing=True)
        status = record["status"] if record else "pending"
        eligible = False
        reason = external_wait_reason(record)
        if reason is None and status in {"pending", "blocked", "escalated"}:
            if not has_approval(dag, digest):
                reason = "DAG is not approved for execution"
            else:
                try:
                    context.check_prerequisites(dag, digest, number, external_statuses=external_statuses)
                    context.require_current_initiation(number, digest)
                except StateError as error:
                    reason = str(error)
                else:
                    eligible = True
                    if next_wave is None:
                        next_wave = number
        states.append({
            "wave": number, "status": status, "eligible": eligible,
            "reason": reason, "evidence": summary.get(number),
        })
    return {
        "success": True, "run_id": context.run_id, "digest": digest,
        "dag_status": dag["status"],
        **approval_review_details(dag, digest),
        "run_status": named_run_status(context, dag, digest, sealed, states, next_wave),
        "wave_states": states, "next_wave": next_wave,
        "external_prerequisites": external_statuses,
        "require_current_prerequisites": dag.get("require_current_prerequisites", False),
    }


def run_named(args: argparse.Namespace) -> dict:
    if args.output is not None:
        raise StateError("--output cannot override the canonical DAG of a named run")
    context = RunContext(args.project_root, args.run)
    with project_lock(context.project_root):
        if not any((args.spec, args.design, args.deliverable, args.requires, args.require_current_prerequisites)):
            return resume_named_run(context)
        existing = context.read_state(context.dag_file, "Named DAG", allow_missing=True)
        if existing is not None and existing.get("run_id") != context.run_id:
            raise StateError(f"DAG run identity mismatch (expected {context.run_id!r})")
        dag = generate_named_dag(context, args)
        state_directory = context.state_dir.relative_to(context.project_root).as_posix()
        if existing is not None:
            if errors := dag_shape_errors(existing, state_directory):
                raise StateError("Invalid existing named DAG: " + "; ".join(errors))
            if "artifact_approval_protocol" not in existing and has_approval(
                existing, dag_digest(existing), allow_complete=True,
            ):
                # Compare the historical definition before requiring current artifact reviews.
                candidate = dag.copy()
                if "approval_protocol" not in existing:
                    candidate.pop("approval_protocol")
                if dag_digest({**existing, "created_at": dag["created_at"]}) == dag_digest(candidate):
                    saved, digest = context.load_plan(allow_complete=True)
                    context.progressed(digest)
                    return saved if args.dry_run else named_plan_result(context, saved, digest)
                if context.progressed():
                    raise StateError("Cannot replace a progressed named run; select a new run ID")
        dag["artifact_approval_protocol"] = ARTIFACT_APPROVAL_PROTOCOL
        dag["artifact_approval_reviews"] = {
            kind: {
                artifact_id: context.artifact_review_bindings(
                    kind, artifact_id, context.artifact_record(kind, artifact_id)[2],
                )
                for artifact_id in dag["scope"][f"{kind}s"]
            }
            for kind in ("spec", "design")
        }
        context.check_plan(dag)
        if existing is not None:
            if dag_digest({**existing, "created_at": dag["created_at"]}) == dag_digest(dag):
                dag, digest = context.load_plan(allow_complete=True)
                context.progressed(digest)
                return dag if args.dry_run else named_plan_result(context, dag, digest)
        if context.progressed():
            raise StateError("Cannot replace a progressed named run; select a new run ID")
        if args.dry_run:
            return dag
        atomic_write(context.dag_file, json.dumps(dag, indent=2) + "\n")
    return named_plan_result(context, dag, dag_digest(dag))


def named_plan_result(context: RunContext, dag: dict, digest: str) -> dict:
    return {
        "success": True, "run_id": context.run_id, "output": str(context.dag_file),
        "digest": digest, "waves": len(dag["waves"]),
        "designs": len(dag["scope"]["designs"]),
    }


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
    parser.add_argument("--run", help="Named workflow run")
    parser.add_argument("--spec", action="append", default=[], help="Select an approved spec ID")
    parser.add_argument("--design", action="append", default=[], help="Select an approved design ID")
    parser.add_argument("--deliverable", action="append", default=[], metavar="DESIGN=PATH")
    parser.add_argument("--requires", action="append", default=[], metavar="RUN:WAVE")

    parser.add_argument(
        "--require-current-prerequisites", action="store_true",
        help="Require current evidence for external prerequisites in the reviewed named DAG",
    )

    args = parser.parse_args()
    if args.run is not None:
        try:
            print(json.dumps(run_named(args), indent=2))
        except (StateError, OSError, RuntimeError) as error:
            print(json.dumps({"verdict": "ERROR", "error": str(error)}))
            sys.exit(1)
        return
    if any((args.spec, args.design, args.deliverable, args.requires, args.require_current_prerequisites)):
        parser.error("explicit run selection requires --run")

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
                protect_legacy_override(out_path)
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
