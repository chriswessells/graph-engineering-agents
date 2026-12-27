#!/usr/bin/env python3
"""Build provenance.json by scanning project directory.

Scans specs/, design/, src/, tests/, docs/reviews/ and assembles
the provenance chain for each acceptance criterion.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from named_provenance import (
    build_named_provenance,
    has_approved_verdict,
    read_legacy_markdown,
    read_legacy_test_results,
    reject_named_evidence,
)
from dag_state import atomic_write, project_lock
from named_evidence import archive_and_publish_provenance
from run_context import RunContext, StateError, protect_legacy_override


def parse_frontmatter(file_path: Path) -> dict:
    """Extract YAML frontmatter from a markdown file."""
    content = file_path.read_text()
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
            if value.startswith("[") and value.endswith("]"):
                items = value[1:-1].split(",")
                frontmatter[key] = [item.strip().strip("\"'") for item in items if item.strip()]
            elif value.startswith(("'", '"')) and value.endswith(("'", '"')):
                frontmatter[key] = value[1:-1]
            else:
                frontmatter[key] = value
    return frontmatter


def extract_acceptance_criteria(spec_file: Path) -> list[str]:
    """Extract AC IDs from a spec file."""
    content = spec_file.read_text()
    # Match patterns like "- [ ] AC-1:" or "- [x] AC-1:"
    matches = re.findall(r"-\s*\[[ x]\]\s*(AC-\d+):", content)
    return matches


def find_review_approvals(reviews_dir: Path, wave: str) -> dict:
    """Find review files with a structured APPROVED verdict for a wave."""
    approvals = {"pe_approved": None, "arch_approved": None}
    
    protect_legacy_override(reviews_dir)
    if not reviews_dir.exists():
        return approvals
    
    for review_file in reviews_dir.glob(f"{wave}-*.md"):
        name = review_file.name
        content = read_legacy_markdown(review_file)
        if has_approved_verdict(content):
            if "pe" in name:
                approvals["pe_approved"] = str(review_file.relative_to(reviews_dir.parent.parent))
            elif "arch" in name:
                approvals["arch_approved"] = str(review_file.relative_to(reviews_dir.parent.parent))
    
    return approvals


def find_test_results(project_root: Path, wave_num: int) -> dict:
    """Find test results for a wave."""
    results_file = project_root / ".state" / "waves" / str(wave_num) / "test-results.json"
    return read_legacy_test_results(results_file)


def count_legacy_review_entries(path: Path) -> int:
    protect_legacy_override(path)
    if not path.exists():
        return 0
    count = 0
    with path.open() as log:
        for line in log:
            count += 1
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            reject_named_evidence(record, path)
    return count


def build_provenance(project_root: Path) -> dict:
    """Build provenance from project directory structure."""
    specs_dir = project_root / "specs"
    design_dir = project_root / "design"
    reviews_dir = project_root / "docs" / "reviews"
    state_dir = project_root / ".state"
    waves_dir = state_dir / "waves"
    for path in (specs_dir, design_dir, reviews_dir, waves_dir):
        protect_legacy_override(path)
    
    # Load DAG for wave information
    dag_file = state_dir / "dag.json"
    dag = {}
    if dag_file.exists():
        protect_legacy_override(dag_file)
        try:
            with open(dag_file) as f:
                dag = json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    if "run_id" in dag:
        raise StateError("A named DAG requires its matching --run identifier")
    
    # Map designs to waves
    design_to_wave = {}
    for wave in dag.get("waves", []):
        for design_id in wave.get("designs", []):
            design_to_wave[design_id] = wave["id"]
    
    # Build AC entries
    acceptance_criteria = []
    
    if specs_dir.exists():
        for spec_file in sorted(specs_dir.glob("*.md")):
            protect_legacy_override(spec_file)
            spec_meta = parse_frontmatter(spec_file)
            spec_id = spec_meta.get("id", spec_file.stem)
            acs = extract_acceptance_criteria(spec_file)
            
            for ac_id in acs:
                full_ac_id = f"{spec_id}/{ac_id}"
                
                # Find matching design
                design_id = f"design-{spec_id}"
                design_file = design_dir / f"{design_id}.md"
                protect_legacy_override(design_file)
                design_path = str(design_file.relative_to(project_root)) if design_file.exists() else None
                
                # Determine wave
                wave_id = design_to_wave.get(design_id)
                wave_num = int(wave_id.replace("wave-", "")) if wave_id else None
                
                # Find implementation files from changelist
                impl_files = []
                if wave_num:
                    changelist_file = state_dir / "waves" / str(wave_num) / "changelist.md"
                    protect_legacy_override(changelist_file)
                    if changelist_file.exists():
                        content = read_legacy_markdown(changelist_file)
                        # Extract file paths from changelist
                        impl_files = re.findall(r"`(src/[^`]+|infra/[^`]+)`", content)
                
                # Find test files
                test_files = []
                test_result = "pending"
                if wave_num:
                    test_results = find_test_results(project_root, wave_num)
                    test_files = test_results.get("test_files", [])
                    test_result = test_results.get("result", "pending")
                for path in (*impl_files, *test_files):
                    protect_legacy_override(project_root / path)
                
                # Find reviews
                reviews = {}
                if wave_num:
                    reviews = find_review_approvals(reviews_dir, f"wave-{wave_num}")
                
                # Determine status
                has_spec = True
                has_design = design_path is not None
                has_impl = len(impl_files) > 0
                has_tests = len(test_files) > 0 and test_result == "pass"
                has_reviews = any(v for v in reviews.values())
                
                if all([has_spec, has_design, has_impl, has_tests, has_reviews]):
                    status = "satisfied"
                elif any([has_design, has_impl, has_tests, has_reviews]):
                    status = "partial"
                else:
                    status = "unsatisfied"
                
                entry = {
                    "id": full_ac_id,
                    "spec": str(spec_file.relative_to(project_root)),
                    "design": design_path,
                    "implementation": {
                        "wave": wave_id,
                        "files": impl_files,
                        "commit": None,
                    },
                    "tests": {
                        "files": test_files,
                        "result": test_result,
                        "coverage": None,
                    },
                    "reviews": reviews,
                    "status": status,
                }
                acceptance_criteria.append(entry)
    
    # Count waves
    total_waves = len(dag.get("waves", []))
    
    # Count review iterations from logs
    total_iterations = 0
    if waves_dir.exists():
        for wave_dir in waves_dir.iterdir():
            protect_legacy_override(wave_dir)
            if wave_dir.is_dir():
                log_file = wave_dir / "review-log.jsonl"
                total_iterations += count_legacy_review_entries(log_file)
    
    now = datetime.now(timezone.utc).isoformat()
    all_satisfied = all(ac["status"] == "satisfied" for ac in acceptance_criteria)
    
    provenance = {
        "project": project_root.name,
        "completed_at": now if all_satisfied else None,
        "acceptance_criteria": acceptance_criteria,
        "total_waves": total_waves,
        "total_review_iterations": total_iterations,
        "lessons_indexed": False,
        "knowledge_updated": False,
    }
    
    return provenance


def build_output(args: argparse.Namespace) -> tuple[dict, Path]:
    if args.run is not None:
        if args.output is not None:
            raise StateError("--output cannot be used with --run")
        context = RunContext(args.project_root, args.run)
        with project_lock(context.project_root):
            dag, digest = context.load_plan(require_approval=True, allow_complete=True)
            out_path = context.check_state_path(context.provenance_file)
            provenance = build_named_provenance(context, dag, digest)
            if not args.dry_run:
                archive_and_publish_provenance(context, json.dumps(provenance, indent=2) + "\n")
        return provenance, out_path

    out_path = args.output or (args.project_root / ".state" / "provenance.json")
    if not args.dry_run:
        protect_legacy_override(out_path)
    provenance = build_provenance(args.project_root)
    if not args.dry_run:
        atomic_write(out_path.resolve(), json.dumps(provenance, indent=2) + "\n")
    return provenance, out_path


def main():
    parser = argparse.ArgumentParser(description="Build provenance.json from project structure")
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument("--run", help="Named workflow run to collect")
    parser.add_argument(
        "--output", type=Path, default=None,
        help="Output path (default: <project-root>/.state/provenance.json)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print provenance to stdout without writing"
    )

    args = parser.parse_args()

    try:
        provenance, out_path = build_output(args)
    except (StateError, OSError, UnicodeError) as error:
        print(json.dumps({"success": False, "verdict": "INCOMPLETE", "errors": [str(error)]}))
        sys.exit(1)
    
    if args.dry_run:
        print(json.dumps(provenance, indent=2))
    else:
        satisfied = sum(1 for ac in provenance["acceptance_criteria"] if ac["status"] == "satisfied")
        total = len(provenance["acceptance_criteria"])
        print(json.dumps({
            "success": True,
            "output": str(out_path),
            "total_acs": total,
            "satisfied": satisfied,
            "verdict": "COMPLETE" if satisfied == total and total > 0 else "INCOMPLETE",
        }))
    
    sys.exit(0)


if __name__ == "__main__":
    main()
