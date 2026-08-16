# Review Protocol

Standards for adversarial review across all review agents (adversarial-reviewer, adversarial-pe, adversarial-architect).

---

## Review Output Format

Every review MUST produce structured output with these sections:

```markdown
## Review Verdict

**Verdict:** APPROVED | NEEDS_REVISION | NEEDS_CHANGES | ARCHITECTURE_VIOLATION
**Overall Severity:** critical | high | medium | low | none
**Iteration:** <n> of 5

## Findings

### Finding 1: <title>
- **Severity:** critical | high | medium | low
- **Category:** <domain-specific category>
- **Location:** <file path and section/line reference>
- **Description:** What the issue is
- **Recommendation:** How to fix it

### Finding 2: ...

## Summary

Brief assessment of artifact quality and readiness.
```

---

## Severity Classification

| Level | Definition | Blocks Progress? |
|-------|-----------|-----------------|
| **Critical** | Breaks core functionality, security vulnerability, data loss risk, fundamentally wrong approach | YES |
| **High** | Significant functionality gap, performance degradation, missing acceptance criteria coverage, architectural concern | YES |
| **Medium** | Code quality concern, minor gap, improvement opportunity, non-critical best practice violation | NO |
| **Low** | Style preference, minor optimization, documentation nitpick | NO |

**Only critical and high findings block progress.** Medium and low findings are documented but do not prevent approval.

---

## Trigger Words

Each adversarial agent uses specific trigger words that the orchestrator's review loop detects:

| Agent | Approval | Rejection |
|-------|----------|-----------|
| adversarial-reviewer | `APPROVED` | `NEEDS_REVISION` |
| adversarial-pe | `APPROVED` | `NEEDS_CHANGES` |
| adversarial-architect | `APPROVED` | `ARCHITECTURE_VIOLATION` |
| quality | `PASS` | `FAIL` |

**Rules:**
- The trigger word MUST appear exactly as shown (case-sensitive) in the verdict line
- If no critical/high findings remain, the verdict MUST be `APPROVED` (or `PASS` for quality)
- If any critical/high findings exist, the appropriate rejection trigger MUST be used

---

## Iteration Rules

1. **Maximum 5 iterations** per review cycle
2. Each iteration must show progress — at least one prior finding resolved
3. If max iterations reached without resolution, write an escalation report
4. New findings may be raised in later iterations (the artifact changed)
5. Medium/low findings from early iterations may be dropped if the artifact has evolved

---

## Escalation Report Format

Written to `.state/escalations/<wave>-<phase>-<iteration>.md` when max iterations are reached:

```markdown
---
wave: <n>
phase: spec | design | implementation
iteration: 5
agent: <reviewing-agent-id>
timestamp: <ISO-8601 UTC>
status: escalated
---

## Unresolved Findings

<List of critical/high findings that remain unresolved>

## Iteration History

| Iteration | Findings Raised | Findings Resolved | Verdict |
|-----------|----------------|-------------------|---------|
| 1 | 4 | 0 | NEEDS_CHANGES |
| 2 | 1 | 3 | NEEDS_CHANGES |
| ... | ... | ... | ... |

## Recommended Actions

<What the human should do — accept risk, provide guidance, or make a decision>

## Context

<Any additional context that helps the human understand the situation>
```

---

## Review Scope

- **adversarial-reviewer:** Document completeness, logical consistency, claim validity, acceptance criteria quality, missing edge cases
- **adversarial-pe:** Code correctness, security, performance, coupling, error handling, design pattern violations, test quality
- **adversarial-architect:** System boundaries, data flow, blast radius, cost implications, security posture, IaC correctness, scalability

---

## Accepted Risk

When a human resolves an escalation by accepting risk, the finding is marked in the review log:

```json
{"wave": 1, "agent": "adversarial-pe", "severity": "high", "finding": "...", "status": "accepted_risk", "accepted_by": "human", "timestamp": "..."}
```

Accepted-risk findings no longer block progress in subsequent iterations.
