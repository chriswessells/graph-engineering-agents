# Coding Standards

Language-agnostic code quality principles for implementation and review.

---

## Core Principles

1. **Clarity over cleverness** — Code is read far more often than written. Prefer obvious implementations.
2. **Explicit over implicit** — Name things clearly, avoid magic values, make dependencies visible.
3. **Fail fast and loud** — Validate inputs early, surface errors immediately, never silently swallow failures.
4. **Single responsibility** — Each function, module, and component does one thing well.
5. **Minimize surface area** — Expose only what's necessary. Internal details stay internal.

---

## Naming

- **Functions/methods:** Verb-first, describing what they do (`createUser`, `validate_input`, `build_response`)
- **Variables:** Describe content, not type (`user_count` not `n`, `max_retries` not `num`)
- **Booleans:** Read as questions (`is_valid`, `has_permission`, `should_retry`)
- **Constants:** Describe the meaning (`MAX_RETRY_ATTEMPTS` not `THREE`)
- **Files/modules:** Describe what they contain, match the primary export

---

## Error Handling

1. **Define error boundaries** — Each module has a clear strategy for errors it can handle vs. errors it propagates
2. **Use typed/structured errors** — Not bare strings. Include context (what failed, with what input, why)
3. **Never catch and ignore** — If you catch an error, handle it meaningfully or re-throw with context
4. **Validate at boundaries** — Public APIs, user input, external data — validate where untrusted data enters
5. **Distinguish recoverable from fatal** — Retry transient failures, fail fast on logic errors

---

## Function Design

- **Small and focused** — If a function needs a comment to explain a section, that section is a candidate for extraction
- **Limited parameters** — More than 3-4 parameters suggests the function does too much or needs a config object
- **No side effects in queries** — Functions that return data should not mutate state
- **Guard clauses first** — Handle edge cases and invalid inputs at the top, keep the happy path unindented

---

## Module Organization

- **One concept per file** — A file should have a clear, singular purpose
- **Explicit dependencies** — All imports/requires at the top. No dynamic imports unless necessary
- **No circular dependencies** — If A imports B and B imports A, refactor
- **Layer separation** — Business logic does not import infrastructure. Infrastructure adapts to business interfaces.

---

## Documentation

- **Why, not what** — Comments explain intent and context, not mechanics that the code already shows
- **Public APIs documented** — Every exported function/class has a brief description of purpose, parameters, return value, and error cases
- **Architecture decisions recorded** — Non-obvious design choices get an ADR or inline rationale
- **Self-documenting preferred** — Good naming and structure reduce the need for comments

---

## Testing Expectations

- **Test behavior, not implementation** — Tests verify what the code does, not how it does it
- **One assertion concept per test** — A test should verify one logical behavior (may need multiple assert statements)
- **Tests are documentation** — Test names describe expected behavior in plain language
- **No test interdependence** — Each test runs independently, sets up its own state, cleans up after itself
- **Critical paths first** — Focus testing effort on the paths that matter most (see severity classification)

---

## Security

- **Never trust input** — Validate and sanitize all external data (user input, API responses, file content)
- **Least privilege** — Request only the permissions needed. Don't store more data than required.
- **No secrets in code** — Use environment variables, secret managers, or configuration files (not committed)
- **Parameterized queries** — Never interpolate user input into queries, commands, or templates
- **Secure defaults** — The default configuration should be the secure one

---

## Performance

- **Measure before optimizing** — Don't guess at bottlenecks. Profile first.
- **Appropriate data structures** — Choose based on access patterns, not familiarity
- **Bounded operations** — No unbounded loops, unbounded memory growth, or unbounded queries
- **Resource cleanup** — Close connections, release handles, clean up temp files
- **Pagination for collections** — Never load unbounded lists into memory
