---
id: named-artifact-approval-guide
title: Spec and design approvals for named runs
status: complete
created_at: 2026-12-26T21:13:38Z
---

# Spec and design approvals for named runs

Before generating a new named DAG, collect the specification and design reviews for the exact selected artifact versions. The spec requires an `adversarial-reviewer` approval. Each design requires separate approvals from `adversarial-pe` and `adversarial-architect` for the same reviewed content. The architect reviews the resulting DAG in a separate step.

## Capture the review identity

Use the [verified Python 3.12 or later executable](named-runs.md#select-a-python-interpreter) in `WORKFLOW_PYTHON`. From the target checkout, set the run ID, artifact IDs, and path to the installed DAG planner skill. For a checkout of this repository, the commands are as follows.

```bash
CHECKOUT="$PWD"
DAG_SKILL="$CHECKOUT/skills/dag-planner"
RUN_ID=issue-12
SPEC_ID=session-guide
DESIGN_ID=design-session-guide

"$WORKFLOW_PYTHON" "$DAG_SKILL/scripts/review-artifact.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --kind spec --artifact-id "$SPEC_ID"
"$WORKFLOW_PYTHON" "$DAG_SKILL/scripts/review-artifact.py" \
  --project-root "$CHECKOUT" --run "$RUN_ID" --kind design --artifact-id "$DESIGN_ID"
```

The command reads the artifact and returns its reviewed-content digest as `artifact_digest` and the checkout-relative path for each role in `review_paths`. It works before the DAG exists and accepts artifacts in `draft`, `in-review`, or `approved` status. Give each reviewer the artifact and this review identity before the review starts.

## Record the verdicts and promote the artifact

Preserve the actual structured verdict from each reviewer with the matching identity in the report frontmatter. Use the checkout-relative path from the command. The paths follow `.state/runs/<run>/reviews/artifact-approvals/<kind>/<id>/<role>-<artifact-digest>.md`. Use separate files for the PE and architect design reports.

For example, a spec reviewer who returned `APPROVED` would provide a report with these fields. Replace the example digest and timestamp with the captured digest and the review timestamp.

```markdown
---
id: session-guide-spec-review
title: Session guide spec review
status: approved
created_at: 2026-12-26T00:00:00Z
run_id: issue-12
artifact_kind: spec
artifact_id: session-guide
artifact_digest: <reviewed-content-digest>
review_role: adversarial-reviewer
---

## Review Verdict

**Verdict:** APPROVED
```

Keep the role's actual verdict on the first nonblank line after `## Review Verdict`. Include any findings and summary after the verdict. If the review calls for revisions, address the findings and use a fresh review for the resulting content.

Once the required reviewers approve, change only the artifact's top-level frontmatter `status:` line to `status: approved`. The reviewed-content digest normalizes that line and includes every other byte. Preserve timestamps and all other frontmatter and body text during promotion. If anything else changes, capture the new digest and obtain fresh reviews from the required roles.

## Generate and seal the named plan

Follow the [named-run planning and DAG approval steps](named-runs.md#plan-and-approve). The planner checks the current spec and design approval reports, records the SHA-256 of each report's exact bytes, and includes those bindings in the digest for the architect's DAG review. Plan validation and execution check the stored bindings again. If the planner reports missing, stale, malformed, or rejecting evidence, address the reported artifact and role before proceeding.

Keep the bound reports at their recorded paths after planning. Changes to bound report bytes or selected artifact versions require replanning and a fresh architect DAG review. Use a new run if execution has already started. Historical sealed named plans retain their original rules, digest, and evidence. Regenerate an older unsealed draft with its selectors and current artifact approvals before sealing it.
