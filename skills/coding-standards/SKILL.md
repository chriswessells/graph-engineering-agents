---
name: coding-standards
description: "Language-agnostic code quality guidelines for implementation. Use when the coder agent needs actionable guidance on naming, error handling, module organization, and code structure."
---

# Coding Standards

Actionable code quality guidelines for the coder agent.

## When to Use

- When implementing features during wave execution
- When refactoring code based on review feedback
- When making design decisions about code structure
- When unsure about naming, error handling, or organization

## Implementation Checklist

Before submitting code for review, verify:

- [ ] Functions are small and focused (one responsibility)
- [ ] Naming is clear and descriptive (no abbreviations unless universal)
- [ ] Error handling is explicit (no swallowed errors)
- [ ] Public interfaces are documented (purpose, params, returns, errors)
- [ ] No hardcoded secrets or magic values
- [ ] Dependencies are explicit (imports at top, no hidden coupling)
- [ ] Resource cleanup is handled (connections, files, temp data)
- [ ] Input validation at boundaries (public APIs, user input, external data)

## Naming Quick Reference

| Thing | Pattern | Example |
|-------|---------|---------|
| Function | verb_noun or verbNoun | `create_user`, `validateInput` |
| Boolean | is/has/should prefix | `is_valid`, `hasPermission` |
| Constant | UPPER_SNAKE | `MAX_RETRIES`, `DEFAULT_TIMEOUT` |
| File | describes content | `user_repository.py`, `auth-handler.ts` |
| Test | describes behavior | `test_returns_401_for_invalid_token` |

## Error Handling Pattern

```
1. Validate inputs at the boundary
2. Use typed/structured errors (not bare strings)
3. Include context: what failed, with what input, why
4. Distinguish recoverable (retry) from fatal (fail fast)
5. Log at the point of handling, not at the point of creation
```

## Module Organization

```
1. One concept per file
2. All imports at the top
3. Public API first, private helpers below
4. No circular dependencies
5. Business logic separate from infrastructure
```

## Changelist Requirement

After every implementation action, write `.state/waves/<n>/changelist.md`:

```markdown
---
wave: <n>
iteration: <i>
agent: coder
timestamp: <ISO-8601 UTC>
---

## Files Modified
- `path/file.ext` — Brief description of change

## Files Created
- `path/file.ext` — Brief description of purpose

## Summary
What was implemented and why.
```

This is the handoff mechanism — other agents read this to understand what changed.

## See Also

- `steering/coding-standards.md` for the full principles
- `steering/project-conventions.md` for directory layout and naming
