---
name: severity-classification
description: "Classifies review findings as critical, high, medium, or low severity. Use when producing review output to ensure consistent severity assignments across all adversarial agents."
---

# Severity Classification

Rubric for consistent severity assignment across all review agents.

## When to Use

- When writing review findings (all adversarial agents)
- When deciding whether a finding blocks progress
- When the quality agent classifies test coverage priority

## Classification Rubric

### Critical

**Definition:** Breaks core functionality, introduces security vulnerability, risks data loss, or represents a fundamentally wrong approach.

**Blocks progress:** YES — must be resolved before approval.

**Examples:**
- SQL injection vulnerability in user input handling
- Authentication bypass allowing unauthorized access
- Data corruption in write path (wrong field written to database)
- Infinite loop that crashes the service under load
- Wrong algorithm that produces incorrect results for the core use case
- Missing encryption for sensitive data in transit or at rest
- Race condition that causes data loss under concurrent writes

### High

**Definition:** Significant functionality gap, measurable performance degradation, missing acceptance criteria coverage, or architectural concern that will cause problems at scale.

**Blocks progress:** YES — must be resolved before approval.

**Examples:**
- Acceptance criterion not addressed by the implementation
- N+1 query pattern that will cause timeout at 1000+ records
- Missing error handling on critical path (service crashes on invalid input)
- Tight coupling that prevents independent deployment
- Missing retry logic on external service calls (single failure cascades)
- Test coverage gap on a critical path (no test for the primary use case)
- Design that requires rewrite when expected scale is reached

### Medium

**Definition:** Code quality concern, minor gap, improvement opportunity, or non-critical best practice violation. The system works correctly but could be better.

**Blocks progress:** NO — documented but does not prevent approval.

**Examples:**
- Inconsistent naming conventions
- Missing documentation on public API
- Suboptimal but correct algorithm choice
- Duplicated code that could be extracted
- Missing logging on non-critical paths
- Test that's correct but brittle (tests implementation detail)
- Configuration hardcoded but easily extractable later

### Low

**Definition:** Style preference, minor optimization, documentation nitpick, or enhancement suggestion. No functional impact.

**Blocks progress:** NO — documented but does not prevent approval.

**Examples:**
- Variable naming preference (both are clear)
- Import ordering
- Comment wording suggestion
- Whitespace or formatting inconsistency
- Suggesting a slightly cleaner pattern that's equivalent
- "Nice to have" feature suggestion
- TODO comment placement

## Decision Rules

1. **When in doubt between critical and high:** Ask "does this break the system for users?" If yes → critical. If it degrades but doesn't break → high.
2. **When in doubt between high and medium:** Ask "does this prevent an acceptance criterion from being satisfied?" If yes → high. If not → medium.
3. **When in doubt between medium and low:** Ask "would a different engineer consider this a real issue?" If yes → medium. If it's preference → low.
4. **Security findings default to critical** unless the attack vector requires unlikely conditions AND the data isn't sensitive.
5. **Performance findings are high** if they affect user-facing latency or system stability. Otherwise medium.

## Output Format

When classifying a finding, always include:
```
- **Severity:** critical | high | medium | low
- **Justification:** One sentence explaining why this severity level applies
```
