# Provenance Rules

Requirements for machine-verifiable evidence chains proving acceptance criteria are satisfied.

---

## Core Principle

Every acceptance criterion must trace through a complete chain:

```
Acceptance Criteria (in spec)
  → Mapped to component (in design)
    → Implemented in code (file + function/class)
      → Tested (test file + test name + pass result)
        → Reviewed and approved (review file + verdict)
```

If any link in the chain is missing, the AC is NOT satisfied.

---

## provenance.json Schema

Location: `.state/provenance.json` in legacy mode and `.state/runs/<id>/provenance.json` with `--run <id>`.

```json
{
  "project": "<project-name>",
  "completed_at": "<ISO-8601 UTC or null if incomplete>",
  "acceptance_criteria": [
    {
      "id": "<spec-id>/AC-<n>",
      "spec": "<path to spec file>",
      "design": "<path to design file>",
      "implementation": {
        "wave": "<wave-id>",
        "files": ["<paths to source files>"],
        "commit": "<git commit SHA or null>"
      },
      "tests": {
        "files": ["<paths to test files>"],
        "result": "pass | fail | pending",
        "coverage": "<percentage or null>"
      },
      "reviews": {
        "pe_approved": "<path to PE review file or null>",
        "arch_approved": "<path to architect review file or null>"
      },
      "status": "satisfied | unsatisfied | partial"
    }
  ],
  "total_waves": "<integer>",
  "total_review_iterations": "<integer>",
  "lessons_indexed": true | false,
  "knowledge_updated": true | false
}
```

Named provenance includes `run_id`, `dag_digest`, and `external_dependencies`. Its AC index comes from the selected specs in the approved named plan. Each declared deliverable path must appear in the associated wave changelist and resolve to a file inside the checkout. Validation compares the canonical provenance with current run evidence, including passing test files and structured review approval, before the status script records `provenance_verified: true` on completion.

Each accepted named quality or review link includes its `snapshot_id` and exact `report_digest`. The snapshot binds the report to the wave identity, approved plan, and checkout-relative paths and contents of declared deliverables, implementation files, and applicable tests. Capture before the work starts, then register the staged report after the checks. Review captures also bind the role and numeric iteration. The receipt proves which exact report bytes were registered for the capture.

Named validation checks the registered reports independently against current files and reports changed, added, removed, or invalid paths. A missing snapshot or receipt leaves that evidence unverified. Rebuilding provenance uses the existing registrations. Restore current evidence by capturing and running the checks again and registering the fresh reports before rebuilding. Legacy invocations without `--run` retain the existing report format and validation.

Refreshing a completed wave preserves its terminal status and timestamp. The run archives previous provenance at `evidence/archive/provenance/<digest>.json` and previous quality results at `waves/<n>/evidence/archive/test-results/<digest>.json`. Numbered review files retain their original paths. Archive names identify the exact saved bytes. Snapshots and receipts remain available under `waves/<n>/evidence/`.

## Criterion-Specific Evidence

An approved named spec may include a single-line JSON `evidence_requirements` field mapping local acceptance criterion IDs to item IDs and their exact `type` and `path`. The approved plan seals this field with the spec. Every declared item supplements the wave's regular passing quality and review evidence. Undeclared criteria and named plans without requirements retain their existing wave-wide evidence. Legacy invocations keep their existing behavior.

A `test` item needs an independently captured and registered passing result for its declared test file and the wave's base implementation and deliverable files. An `observation` item needs a present artifact at its declared path and an independently registered structured approval of that artifact's captured contents. The observation can document deviations or incomplete trials. Its path cannot share a declared deliverable, selected implementation file, or base test, including paths that resolve to the same file. An item test can share a test file with base quality and still requires its own registration.

Item bindings and history live under `waves/<n>/evidence/criteria/<spec>/<AC>/<item>/` in the named run. Validation compares each item's `binding.json` to its latest registered attempt and verifies the exact report bytes, captured paths and contents, and item identity. Only opted-in provenance rows add `required_evidence`. A missing, stale, invalid, or unsuccessful item leaves its criterion incomplete during live validation of saved provenance. Unrelated criteria remain traceable if their evidence is valid. Rebuilding reports the gap using the current bindings. See the [criterion evidence commands](../skills/provenance-builder/SKILL.md#capture-and-register-criterion-evidence).

---

## What Counts as Evidence

| Claim | Required Evidence |
|-------|-------------------|
| Spec is complete | File exists in `specs/`, has acceptance criteria, adversarial-reviewer returned APPROVED |
| Design is complete | File exists in `design/`, every AC maps to a component, adversarial-pe + architect returned APPROVED |
| Code is done | Implementation files exist in `src/` or `infra/`, referenced in changelist |
| Tests are sufficient | Test files exist, test-results.json shows pass, coverage report shows critical/high paths covered |
| Review is approved | Review file exists in `docs/reviews/` with APPROVED verdict and no open critical/high findings |
| Wave is complete | All above + `.state/waves/<n>/status.json` shows `complete` |
| Project is complete | All waves complete + provenance.json validates with no gaps |

---

## Validation Rules

The `validate-provenance.py` script checks:

1. **Completeness** — Every AC in every approved spec appears in provenance.json
2. **Spec reference** — The referenced spec file exists and contains the AC
3. **Design reference** — The referenced design file exists and maps the AC to a component
4. **Implementation reference** — At least one source file exists for each AC
5. **Test reference** — At least one test file exists, result is "pass"
6. **Review reference** — At least one review file exists with APPROVED verdict
7. **No orphans** — No provenance entries reference non-existent files

---

## Building Provenance

The `build-provenance.py` script assembles provenance by:

1. Scanning `specs/` for all approved specs and extracting ACs
2. Scanning `design/` for AC-to-component mappings
3. Scanning `src/` and `infra/` for implementation files referenced in changelists
4. Scanning `tests/` for test files and `.state/waves/<n>/test-results.json` for results
5. Scanning `docs/reviews/` for approval verdicts
6. Assembling the chain and marking each AC as satisfied/unsatisfied/partial

---

## Partial Provenance

During wave execution, provenance is partial. The status field reflects:

- **satisfied** — Full chain exists and validates
- **partial** — Some links present but chain incomplete (e.g., implemented but not yet tested)
- **unsatisfied** — AC defined in spec but no subsequent evidence exists

The orchestrator runs provenance validation at wave completion. Only when ALL ACs are "satisfied" is the project considered complete.

---

## Provenance Immutability

Once provenance.json is built for a completed wave, that wave's entries are immutable. Subsequent waves may add new AC entries but never modify completed ones. If a regression is found, it creates a new finding in the next wave's review log, not a modification to provenance.
