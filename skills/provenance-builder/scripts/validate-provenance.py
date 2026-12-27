#!/usr/bin/env python3
"""Validate provenance chain for completeness.

Verifies each acceptance criterion has a full chain:
  spec → design → code → test → review

Outputs JSON verdict with gaps identified.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from python_version import require_supported_python

require_supported_python()

from named_provenance import read_legacy_markdown, read_legacy_test_results, validate_named_provenance
from dag_state import project_lock
from run_context import RunContext, StateError, protect_legacy_override


def validate_ac(ac: dict, project_root: Path) -> dict:
    """Validate a single acceptance criterion's provenance chain."""
    gaps = []
    
    # Check spec reference
    spec_path = project_root / ac.get("spec", "")
    protect_legacy_override(spec_path)
    if not ac.get("spec"):
        gaps.append("missing spec reference")
    elif not spec_path.exists():
        gaps.append(f"spec file not found: {ac['spec']}")
    
    # Check design reference
    design_path = project_root / ac.get("design", "")
    protect_legacy_override(design_path)
    if not ac.get("design"):
        gaps.append("missing design reference")
    elif not design_path.exists():
        gaps.append(f"design file not found: {ac['design']}")
    
    # Check implementation
    impl = ac.get("implementation", {})
    if not impl:
        gaps.append("missing implementation reference")
    else:
        wave = impl.get("wave")
        if isinstance(wave, str) and (number := re.fullmatch(r"wave-([0-9]+)", wave)):
            wave_dir = project_root / ".state" / "waves" / number[1]
            read_legacy_test_results(wave_dir / "test-results.json")
            changelist = wave_dir / "changelist.md"
            protect_legacy_override(changelist)
            if changelist.is_file():
                read_legacy_markdown(changelist)
        if not impl.get("files"):
            gaps.append("no implementation files listed")
        else:
            for f in impl["files"]:
                path = project_root / f
                protect_legacy_override(path)
                if not path.exists():
                    gaps.append(f"implementation file not found: {f}")
    
    # Check tests
    tests = ac.get("tests", {})
    if not tests:
        gaps.append("missing test reference")
    else:
        if not tests.get("files"):
            gaps.append("no test files listed")
        else:
            for f in tests["files"]:
                path = project_root / f
                protect_legacy_override(path)
                if not path.exists():
                    gaps.append(f"test file not found: {f}")
        if tests.get("result") != "pass":
            gaps.append(f"tests not passing (result: {tests.get('result', 'unknown')})")
    
    # Check reviews
    reviews = ac.get("reviews", {})
    if not reviews:
        gaps.append("missing review reference")
    else:
        if not reviews.get("pe_approved") and not reviews.get("arch_approved"):
            gaps.append("no review approvals recorded")
        if reviews.get("pe_approved"):
            pe_path = project_root / reviews["pe_approved"]
            protect_legacy_override(pe_path)
            if not pe_path.exists():
                gaps.append(f"PE review file not found: {reviews['pe_approved']}")
            elif pe_path.is_file():
                read_legacy_markdown(pe_path)
        if reviews.get("arch_approved"):
            arch_path = project_root / reviews["arch_approved"]
            protect_legacy_override(arch_path)
            if not arch_path.exists():
                gaps.append(f"architect review file not found: {reviews['arch_approved']}")
            elif arch_path.is_file():
                read_legacy_markdown(arch_path)
    
    # Determine status
    if not gaps:
        status = "satisfied"
    elif len(gaps) <= 2:
        status = "partial"
    else:
        status = "unsatisfied"
    
    return {"id": ac.get("id", "unknown"), "status": status, "gaps": gaps}


def validate_provenance(provenance: dict, project_root: Path) -> dict:
    """Validate the complete provenance chain."""
    acs = provenance.get("acceptance_criteria", [])
    
    if not acs:
        return {
            "verdict": "INCOMPLETE",
            "total_acs": 0,
            "fully_traced": 0,
            "partial": 0,
            "unsatisfied": 0,
            "missing_implementation": [],
            "missing_tests": [],
            "missing_reviews": [],
            "details": [],
        }
    
    results = [validate_ac(ac, project_root) for ac in acs]
    
    fully_traced = sum(1 for r in results if r["status"] == "satisfied")
    partial = sum(1 for r in results if r["status"] == "partial")
    unsatisfied = sum(1 for r in results if r["status"] == "unsatisfied")
    
    # Categorize gaps
    missing_impl = [r["id"] for r in results if any("implementation" in g for g in r["gaps"])]
    missing_tests = [r["id"] for r in results if any("test" in g for g in r["gaps"])]
    missing_reviews = [r["id"] for r in results if any("review" in g for g in r["gaps"])]
    
    verdict = "COMPLETE" if fully_traced == len(acs) else "INCOMPLETE"
    
    return {
        "verdict": verdict,
        "total_acs": len(acs),
        "fully_traced": fully_traced,
        "partial": partial,
        "unsatisfied": unsatisfied,
        "missing_implementation": missing_impl,
        "missing_tests": missing_tests,
        "missing_reviews": missing_reviews,
        "details": results,
    }


def validate_legacy_file(args: argparse.Namespace) -> dict:
    prov_file = args.provenance_file or (args.project_root / ".state" / "provenance.json")
    protect_legacy_override(prov_file)
    if not prov_file.exists():
        raise StateError(f"Provenance file not found: {prov_file}")

    try:
        with open(prov_file) as f:
            provenance = json.load(f)
    except json.JSONDecodeError as e:
        raise StateError(f"Invalid JSON: {e}") from e
    if "run_id" in provenance:
        raise StateError("Named provenance requires its matching --run identifier")

    # Filter by wave if specified
    if args.wave is not None:
        wave_id = f"wave-{args.wave}"
        provenance["acceptance_criteria"] = [
            ac for ac in provenance.get("acceptance_criteria", [])
            if ac.get("implementation", {}).get("wave") == wave_id
        ]

    return validate_provenance(provenance, args.project_root)


def main():
    parser = argparse.ArgumentParser(description="Validate provenance chain completeness")
    parser.add_argument(
        "--project-root", type=Path, required=True, help="Project root directory"
    )
    parser.add_argument("--run", help="Named workflow run to validate")
    parser.add_argument(
        "--provenance-file", type=Path, default=None,
        help="Path to provenance.json (default: <project-root>/.state/provenance.json)"
    )
    parser.add_argument(
        "--wave", type=int, default=None,
        help="Validate only ACs from a specific wave"
    )
    args = parser.parse_args()

    try:
        if args.run is None:
            result = validate_legacy_file(args)
        else:
            if args.provenance_file is not None:
                raise StateError("--provenance-file cannot be used with --run")
            context = RunContext(args.project_root, args.run)
            with project_lock(context.project_root):
                dag, digest = context.load_plan(require_approval=True, allow_complete=True)
                result = validate_named_provenance(context, dag, digest, wave_number=args.wave)
    except (StateError, OSError, UnicodeError) as error:
        result = {"verdict": "INCOMPLETE", "errors": [str(error)]}
    print(json.dumps(result, indent=2))

    sys.exit(0 if result["verdict"] == "COMPLETE" else 1)


if __name__ == "__main__":
    main()
