#!/usr/bin/env python3
"""Scaffold a new spec file with correct frontmatter and section stubs.

Creates a spec file at <output-dir>/<id>.md with the required structure
defined in steering/spec-format.md.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def generate_spec(spec_id: str, title: str) -> str:
    """Generate spec markdown content."""
    now = datetime.now(timezone.utc).isoformat()
    return f"""---
id: {spec_id}
title: "{title}"
status: draft
created_at: {now}
updated_at: {now}
depends_on: []
acceptance_criteria_count: 0
---

## Overview

<!-- Brief description of what this spec covers and why it exists. 2-4 paragraphs maximum. -->

## Goals

<!-- Bulleted list of high-level outcomes this spec aims to achieve. -->

- 

## Acceptance Criteria

<!-- Each criterion must be: Testable, Unambiguous, Atomic, Unique.
     Format: - [ ] AC-N: <description> -->

- [ ] AC-1: 

## Out of Scope

<!-- Explicit list of what this spec does NOT cover. -->

- 

## Dependencies

<!-- External systems, services, or other specs this work depends on. -->

## Open Questions

<!-- Unresolved questions that may affect implementation. Resolve before approval. -->

- 
"""


def main():
    parser = argparse.ArgumentParser(description="Scaffold a new spec file")
    parser.add_argument("--id", required=True, help="Spec identifier (e.g., 'mvp', 'feature-001')")
    parser.add_argument("--title", required=True, help="Human-readable title")
    parser.add_argument(
        "--output-dir", type=Path, required=True,
        help="Directory to write the spec file"
    )

    args = parser.parse_args()

    # Validate ID format
    if " " in args.id:
        print("Error: --id must not contain spaces", file=sys.stderr)
        sys.exit(1)

    content = generate_spec(args.id, args.title)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{args.id}.md"

    if output_file.exists():
        print(f"Error: File already exists: {output_file}", file=sys.stderr)
        sys.exit(1)

    output_file.write_text(content)
    print(json.dumps({
        "success": True,
        "file": str(output_file),
        "id": args.id,
        "title": args.title,
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
