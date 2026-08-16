#!/usr/bin/env python3
"""Scaffold a new design file from a referenced spec.

Creates a design file that maps acceptance criteria from the spec
to components, with required sections pre-populated.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def parse_spec_acs(spec_path: Path) -> list[tuple[str, str]]:
    """Extract acceptance criteria from a spec file.
    
    Returns list of (AC-id, description) tuples.
    """
    if not spec_path.exists():
        return []
    
    content = spec_path.read_text()
    return re.findall(r"-\s*\[[ x]\]\s*(AC-\d+):\s*(.+)", content)


def parse_spec_id(spec_path: Path) -> str:
    """Extract spec ID from frontmatter."""
    content = spec_path.read_text()
    match = re.search(r"^id:\s*(.+)", content, re.MULTILINE)
    if match:
        return match.group(1).strip().strip("\"'")
    return spec_path.stem


def generate_design(spec_path: Path) -> str:
    """Generate design markdown content."""
    now = datetime.now(timezone.utc).isoformat()
    spec_id = parse_spec_id(spec_path)
    design_id = f"design-{spec_id}"
    acs = parse_spec_acs(spec_path)
    
    # Build AC mapping table
    ac_rows = ""
    if acs:
        for ac_id, desc in acs:
            ac_rows += f"| {ac_id} | | {desc.strip()} |\n"
    else:
        ac_rows = "| AC-1 | | (spec has no ACs — add them first) |\n"
    
    return f"""---
id: {design_id}
spec: {spec_id}
status: draft
created_at: {now}
updated_at: {now}
depends_on: []
components: []
---

## Architecture

<!-- High-level architecture for implementing this spec.
     Include system boundaries, data flow, and key decisions. -->

## Component Breakdown

<!-- List each component needed to satisfy the acceptance criteria.
     For each component: purpose, interfaces, dependencies. -->

### Component: <!-- name -->

**Purpose:**

**Interfaces:**

**Dependencies:**

## Interface Contracts

<!-- Define the contracts between components.
     API endpoints, function signatures, data schemas. -->

## Infrastructure Requirements

<!-- Any infrastructure needed: databases, queues, caches, cloud services. -->

## Mapping to Acceptance Criteria

| AC | Component | Approach |
|----|-----------|----------|
{ac_rows}
## Design Decisions

<!-- Non-obvious choices made in this design and their rationale. -->

## Risks and Mitigations

<!-- Known risks with this design and how they are addressed. -->
"""


def main():
    parser = argparse.ArgumentParser(description="Scaffold a new design file from a spec")
    parser.add_argument("--spec", type=Path, required=True, help="Path to the spec file")
    parser.add_argument(
        "--output-dir", type=Path, required=True,
        help="Directory to write the design file"
    )

    args = parser.parse_args()

    if not args.spec.exists():
        print(f"Error: Spec file not found: {args.spec}", file=sys.stderr)
        sys.exit(1)

    content = generate_design(args.spec)
    spec_id = parse_spec_id(args.spec)
    design_id = f"design-{spec_id}"

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{design_id}.md"

    if output_file.exists():
        print(f"Error: File already exists: {output_file}", file=sys.stderr)
        sys.exit(1)

    output_file.write_text(content)
    print(json.dumps({
        "success": True,
        "file": str(output_file),
        "design_id": design_id,
        "spec_id": spec_id,
        "acceptance_criteria_mapped": len(parse_spec_acs(args.spec)),
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
