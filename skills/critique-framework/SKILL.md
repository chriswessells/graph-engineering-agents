---
name: critique-framework
description: "Structured methodology for adversarial document and research review. Use when reviewing specs, docs, ADRs, or research deliverables for completeness, logical consistency, and quality."
---

# Critique Framework

A structured approach to adversarial review of documents and specifications.

## When to Use

- When reviewing specification documents
- When reviewing ADRs, RFCs, or design documents
- When reviewing research deliverables
- When the adversarial-reviewer agent needs to produce structured critique

## Review Methodology

### Step 1: Identify Claims

Read the artifact and list every explicit and implicit claim:
- Factual assertions ("this approach is faster")
- Completeness claims ("all edge cases are covered")
- Dependency claims ("this only requires X")
- Scope claims ("this does not affect Y")

### Step 2: Verify Each Claim

For each claim, determine:
- **Is it supported?** Is there evidence, reasoning, or reference?
- **Is it testable?** Can it be verified through implementation?
- **Is it complete?** Are there unstated assumptions or missing cases?
- **Is it consistent?** Does it contradict other claims in the document?

### Step 3: Check Completeness

Verify the artifact covers:
- **Happy path:** The primary use case
- **Error cases:** What happens when things go wrong
- **Edge cases:** Boundary conditions, empty inputs, concurrent access
- **Dependencies:** External systems and their failure modes
- **Scale:** Behavior at expected and 10x expected load
- **Security:** Authentication, authorization, input validation
- **Observability:** How you know it's working (or not)

### Step 4: Classify Findings

Use the severity-classification skill to assign severity:
- Critical/High → blocks progress
- Medium/Low → documented, does not block

### Step 5: Produce Structured Output

Every review MUST follow the format in `steering/review-protocol.md`:
```markdown
## Review Verdict

**Verdict:** APPROVED | NEEDS_REVISION
**Overall Severity:** <highest severity finding>
**Iteration:** <n> of 5

## Findings

### Finding 1: <title>
- **Severity:** ...
- **Category:** ...
- **Location:** ...
- **Description:** ...
- **Recommendation:** ...

## Summary
```

## Common Document Issues

| Issue Type | Typical Severity |
|-----------|-----------------|
| Missing acceptance criteria | High |
| Untestable acceptance criteria | High |
| Unsupported factual claim | Medium-High |
| Missing error handling description | Medium-High |
| Missing Out of Scope section | Medium |
| Vague or ambiguous language | Medium |
| Missing dependencies acknowledgment | Medium |
| Inconsistent terminology | Low |
| Minor formatting issues | Low |

## Rules

- Be adversarial but fair — find real problems, not nitpicks
- Every finding must have a concrete recommendation
- If no critical/high issues exist, verdict MUST be APPROVED
- Do not manufacture findings to avoid approving
- Progress is more important than perfection for medium/low items
