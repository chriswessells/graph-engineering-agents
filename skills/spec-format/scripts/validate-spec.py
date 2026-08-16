#!/usr/bin/env python3
"""Validate a spec file for required structure and content.

Checks:
1. YAML frontmatter with required fields (id, title, status)
2. Acceptance Criteria section with at least one AC
3. Out of Scope section exists
4. AC format follows "- [ ] AC-N: <description>" pattern
"""

import argparse
import json
import re
import sys
from pathlib import Path


REQUIRED_FRONTMATTER_FIELDS = {"id", "title", "status"}
VALID_STATUSES = {"draft", "in-review", "approved"}


def parse_frontmatter(content: str) -> tuple[dict, list[str]]:
    """Parse YAML frontmatter, return (fields, errors)."""
    errors = []
    match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return {}, ["Missing YAML frontmatter (file must start with ---)"]

    frontmatter = {}
    for line in match.group(1).split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            value = value.strip().strip("\"'")
            frontmatter[key] = value

    # Check required fields
    for field in REQUIRED_FRONTMATTER_FIELDS:
        if field not in frontmatter:
            errors.append(f"Missing required frontmatter field: {field}")

    # Check status value
    if "status" in frontmatter and frontmatter["status"] not in VALID_STATUSES:
        errors.append(
            f"Invalid status '{frontmatter['status']}'. "
            f"Must be one of: {', '.join(sorted(VALID_STATUSES))}"
        )

    return frontmatter, errors


def check_sections(content: str) -> list[str]:
    """Check for required sections."""
    errors = []

    # Check Acceptance Criteria section
    if not re.search(r"^##\s+Acceptance Criteria", content, re.MULTILINE):
        errors.append("Missing required section: ## Acceptance Criteria")

    # Check Out of Scope section
    if not re.search(r"^##\s+Out of Scope", content, re.MULTILINE):
        errors.append("Missing required section: ## Out of Scope")

    return errors


def check_acceptance_criteria(content: str) -> tuple[int, list[str]]:
    """Validate acceptance criteria format and count."""
    errors = []

    # Find AC section content
    ac_match = re.search(
        r"^##\s+Acceptance Criteria\s*\n(.*?)(?=^##|\Z)",
        content, re.MULTILINE | re.DOTALL
    )
    if not ac_match:
        return 0, ["Cannot find Acceptance Criteria section content"]

    ac_section = ac_match.group(1)

    # Find all ACs (both checked and unchecked)
    acs = re.findall(r"-\s*\[[ x]\]\s*(AC-\d+):\s*(.+)", ac_section)

    if not acs:
        errors.append("No acceptance criteria found. At least one AC is required.")
        return 0, errors

    # Check for empty AC descriptions
    for ac_id, description in acs:
        if not description.strip():
            errors.append(f"{ac_id} has an empty description")

    # Check sequential numbering
    numbers = [int(re.search(r"AC-(\d+)", ac[0]).group(1)) for ac in acs]
    expected = list(range(1, len(numbers) + 1))
    if numbers != expected:
        errors.append(
            f"AC numbering is not sequential. Found: {numbers}, expected: {expected}"
        )

    return len(acs), errors


def validate_spec(file_path: Path) -> dict:
    """Validate a spec file and return results."""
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

    # Check acceptance criteria
    ac_count, ac_errors = check_acceptance_criteria(content)
    errors.extend(ac_errors)

    # Check frontmatter AC count matches actual
    if frontmatter.get("acceptance_criteria_count"):
        declared = int(frontmatter["acceptance_criteria_count"])
        if declared != ac_count and ac_count > 0:
            warnings.append(
                f"Frontmatter declares {declared} ACs but found {ac_count}"
            )

    verdict = "VALID" if not errors else "INVALID"
    return {
        "verdict": verdict,
        "file": str(file_path),
        "id": frontmatter.get("id", "unknown"),
        "status": frontmatter.get("status", "unknown"),
        "acceptance_criteria_count": ac_count,
        "errors": errors,
        "warnings": warnings,
    }


def main():
    parser = argparse.ArgumentParser(description="Validate a spec file")
    parser.add_argument("spec_file", type=Path, help="Path to the spec file to validate")

    args = parser.parse_args()

    result = validate_spec(args.spec_file)
    print(json.dumps(result, indent=2))

    sys.exit(0 if result["verdict"] == "VALID" else 1)


if __name__ == "__main__":
    main()
