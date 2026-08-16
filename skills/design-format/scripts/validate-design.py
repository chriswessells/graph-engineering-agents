#!/usr/bin/env python3
"""Validate a design file for required structure and AC coverage.

Checks:
1. YAML frontmatter with required fields (id, spec, status)
2. References a valid spec file
3. Maps all ACs from the referenced spec
4. Has required sections (Architecture, Component Breakdown, Mapping to AC)
"""

import argparse
import json
import re
import sys
from pathlib import Path


REQUIRED_FRONTMATTER_FIELDS = {"id", "spec", "status"}
VALID_STATUSES = {"draft", "in-review", "approved"}


def parse_frontmatter(content: str) -> tuple[dict, list[str]]:
    """Parse YAML frontmatter, return (fields, errors)."""
    errors = []
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return {}, ["Missing YAML frontmatter"]

    frontmatter = {}
    for line in match.group(1).split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            value = value.strip().strip("\"'")
            if value.startswith("[") and value.endswith("]"):
                items = value[1:-1].split(",")
                frontmatter[key] = [item.strip().strip("\"'") for item in items if item.strip()]
            else:
                frontmatter[key] = value

    for field in REQUIRED_FRONTMATTER_FIELDS:
        if field not in frontmatter:
            errors.append(f"Missing required frontmatter field: {field}")

    if "status" in frontmatter and frontmatter["status"] not in VALID_STATUSES:
        errors.append(f"Invalid status '{frontmatter['status']}'")

    return frontmatter, errors


def check_sections(content: str) -> list[str]:
    """Check for required sections."""
    errors = []
    required_sections = [
        "Architecture",
        "Component Breakdown",
        "Mapping to Acceptance Criteria",
    ]
    for section in required_sections:
        if not re.search(rf"^##\s+{re.escape(section)}", content, re.MULTILINE):
            errors.append(f"Missing required section: ## {section}")
    return errors


def extract_mapped_acs(content: str) -> list[str]:
    """Extract AC IDs from the mapping table."""
    # Look for AC references in the mapping table
    return re.findall(r"\|\s*(AC-\d+)\s*\|", content)


def extract_spec_acs(spec_path: Path) -> list[str]:
    """Extract AC IDs from a spec file."""
    if not spec_path.exists():
        return []
    content = spec_path.read_text()
    return [m[0] for m in re.findall(r"-\s*\[[ x]\]\s*(AC-\d+):\s*(.+)", content)]


def validate_design(file_path: Path, specs_dir: Path | None = None) -> dict:
    """Validate a design file and return results."""
    if not file_path.exists():
        return {"verdict": "INVALID", "errors": [f"File not found: {file_path}"], "warnings": []}

    content = file_path.read_text()
    errors = []
    warnings = []

    # Check frontmatter
    frontmatter, fm_errors = parse_frontmatter(content)
    errors.extend(fm_errors)

    # Check sections
    errors.extend(check_sections(content))

    # Check spec reference
    spec_id = frontmatter.get("spec")
    if spec_id and specs_dir:
        spec_file = specs_dir / f"{spec_id}.md"
        if not spec_file.exists():
            errors.append(f"Referenced spec '{spec_id}' not found at {spec_file}")
        else:
            # Check AC coverage
            spec_acs = extract_spec_acs(spec_file)
            mapped_acs = extract_mapped_acs(content)

            unmapped = [ac for ac in spec_acs if ac not in mapped_acs]
            if unmapped:
                errors.append(
                    f"ACs from spec not mapped in design: {', '.join(unmapped)}"
                )

            extra = [ac for ac in mapped_acs if ac not in spec_acs]
            if extra:
                warnings.append(
                    f"Design maps ACs not found in spec: {', '.join(extra)}"
                )

    verdict = "VALID" if not errors else "INVALID"
    return {
        "verdict": verdict,
        "file": str(file_path),
        "id": frontmatter.get("id", "unknown"),
        "spec": frontmatter.get("spec", "unknown"),
        "errors": errors,
        "warnings": warnings,
    }


def main():
    parser = argparse.ArgumentParser(description="Validate a design file")
    parser.add_argument("design_file", type=Path, help="Path to the design file")
    parser.add_argument(
        "--specs-dir", type=Path, default=None,
        help="Path to specs directory (for AC cross-reference)"
    )

    args = parser.parse_args()

    result = validate_design(args.design_file, args.specs_dir)
    print(json.dumps(result, indent=2))

    sys.exit(0 if result["verdict"] == "VALID" else 1)


if __name__ == "__main__":
    main()
