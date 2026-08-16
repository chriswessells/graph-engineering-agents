---
name: testing-strategy
description: "Test planning methodology focused on critical and high priority paths. Use when the quality agent needs to plan which tests to write, how to prioritize coverage, and when to prune low-value tests."
---

# Testing Strategy

Methodology for writing tests that maximize coverage of critical and high priority paths.

## When to Use

- When planning which tests to write for a wave
- When deciding test priority order
- When evaluating if coverage is sufficient
- When pruning tests that don't contribute to critical/high path coverage

## Test Planning Approach

### Step 1: Identify Critical/High Paths

From the acceptance criteria and design:
1. List all ACs with their severity (critical paths from the spec)
2. Identify the code paths that satisfy each AC
3. Map error handling paths for each critical function
4. Identify integration points with external systems

### Step 2: Prioritize Test Order

Write tests in this priority:
1. **Critical AC paths** — Tests that verify critical acceptance criteria pass
2. **High AC paths** — Tests that verify high acceptance criteria pass
3. **Error boundaries** — Tests for error handling on critical paths
4. **Integration contracts** — Tests that verify external system interactions
5. **Edge cases on critical paths** — Boundary conditions for critical functions

### Step 3: Write Tests

For each test:
- **Name describes behavior** — `test_login_returns_401_for_invalid_password`
- **One concept per test** — Verify one logical behavior
- **Independent** — No test depends on another test's state
- **Fast** — Unit tests should run in milliseconds
- **Deterministic** — Same result every time, no timing dependencies

### Step 4: Verify Coverage

After writing tests:
- Run coverage analysis if the framework supports it
- Verify every critical/high AC has at least one test
- Verify error paths on critical functions are tested
- Document coverage in `.state/waves/<n>/test-results.json`

### Step 5: Prune Low-Value Tests

Tests to DELETE:
- Tests that only cover medium/low priority paths
- Tests that duplicate coverage already provided by critical/high tests
- Tests that test implementation details rather than behavior
- Tests that are brittle (break on refactors without behavior change)
- Tests for trivial getters/setters with no logic

Tests to KEEP even if medium/low:
- Tests that serve as documentation of important behavior
- Tests that catch regression risks on paths adjacent to critical code
- Integration tests that verify system contracts

## Test Results Format

Write to `.state/waves/<n>/test-results.json`:
```json
{
  "wave": 1,
  "timestamp": "<ISO-8601>",
  "framework": "pytest | jest | go test",
  "total_tests": 42,
  "passed": 42,
  "failed": 0,
  "skipped": 0,
  "result": "pass | fail",
  "coverage": "87%",
  "test_files": ["tests/auth/login.test.ts", "..."],
  "critical_paths_covered": ["mvp/AC-1", "mvp/AC-2"],
  "high_paths_covered": ["feature-001/AC-1"]
}
```

## Quality Signal: PASS vs FAIL

- **PASS:** All tests pass, critical/high paths are covered, no untested critical ACs
- **FAIL:** Any test fails, OR a critical/high AC has no corresponding test

Include the signal word in output for the review loop trigger.

## Rules

- Focus effort on critical/high paths — not 100% line coverage
- Delete tests that don't serve critical/high coverage
- Run tests, don't just write them — report actual results
- Test behavior, not implementation details
