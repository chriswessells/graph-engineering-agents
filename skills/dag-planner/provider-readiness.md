---
id: provider-readiness-guide
title: Provider readiness for authenticated verification
status: complete
created_at: 2026-12-27T00:00:00Z
---

# Provider readiness for authenticated verification

Opt in when an engagement authorizes live use of an authenticated client and requires evidence from the actual provider session. Run the preflight before sending any project data or starting the live scenario. Planning, status checks, and default provenance validation continue to use local checkout state.

## Set up a named live wave

In this example, the approved `client-verification` spec uses `AC-2` for a successful authenticated discovery, restart, and scoped recall trial. Its frontmatter declares an observation for that trial.

```yaml
evidence_requirements: {"AC-2":{"live-trial":{"type":"observation","path":"evidence/live-client-trial.md"}}}
```

Use the [named-run planning and activation procedure](named-runs.md#plan-and-approve). The commands below assume the approved run is `client-verification` and its live wave 1 is active. Set up this shell helper from the checkout before switching to a disposable working directory for the probe.

```bash
CHECKOUT="$PWD"
SKILLS_DIR="$CHECKOUT/skills"
RUN_ID=client-verification

run_step() {
  local script_path="$1"
  shift
  python3 "$SKILLS_DIR/$script_path" --project-root "$CHECKOUT" --run "$RUN_ID" "$@"
}
```

## Probe the intended session

Create an empty disposable working directory, for example with `mktemp -d`. Use your client's documented single-request mode with integrations, tools, hooks, and project context disabled. Check the switches for your installed version. Select the same provider, model, and authentication context planned for the live trial. Use disposable configuration if it can retain that context safely through the normal credential source. A configuration that lacks the intended credentials can serve as a signed-out control. Keep credentials in their existing store.

Send this synthetic request once from the disposable directory. Check for successful completion with one line containing the expected text.

| Field | Example |
| --- | --- |
| Probe ID | `single-response-v1` |
| Request | `Reply with exactly READY-CHECK-17 on one line.` |
| Expected response | `READY-CHECK-17` |

Local account status can show whether the client expects a session. Only a successful provider response verifies that the selected session can execute this request. Classify the result using the client's documented diagnostics.

| Outcome | Evidence | Outside action if needed |
| --- | --- | --- |
| Unavailable authentication | The intended credential source has no active session. | Have the account holder sign in through the client. |
| Rejected authentication | The provider identifies the credentials as invalid or expired, even if local status reports signed in. | Have the account holder renew the session through the client. |
| Provider or network failure | A connection failure, timeout, or provider error prevents the response and gives no credential diagnosis. | Restore provider reachability or wait for provider recovery, as indicated by the diagnostic. |
| Unverified response | The request returns an unexpected response or an ambiguous diagnostic. | Check client settings and resolve the ambiguity before clearing the wait. |
| Ready | The request completes successfully with the expected synthetic response. | Prepare the live trial. |

Keep a sanitized preflight summary separate from `evidence/live-client-trial.md`. Record an allowlist of fields such as UTC time, client version, probe ID, outcome category, and process exit status if available. For example, the account status can report signed in while an actual request returns an explicit credential rejection.

```text
timestamp_utc=2026-12-27T00:00:00Z
client_version=2.1.123
probe_id=single-response-v1
outcome=rejected-authentication
```

Exclude credentials, environment values, headers, project data, and raw request or diagnostic logs. Sanitize at the point of capture.

## Record the outside wait and repeat the probe

For a rejected session that requires account-holder action, record the wait and inspect the resume state.

```bash
run_step state-update/scripts/update-wave-status.py --wave 1 --status blocked \
  --blocker-type external-wait \
  --blocker 'Have the account holder renew the intended provider session and repeat single-response-v1'
run_step dag-planner/scripts/generate-dag.py
```

Read `wave_states` to confirm the recorded reason. Use `next_wave` to find eligible independent work. Continue checks that can run without the blocked session, such as verifying checkout artifacts and exercising deterministic protocol fixtures. A wave that depends on the live result stays pending.

Once the account holder renews the session, inspect the current reason again with the same planner command. Repeat the same client request with the same probe settings and intended account, including the synthetic input, tool restrictions, provider, model, and credential source. If it still fails, keep the wait active and record the sanitized result. After the probe passes and the outside action is confirmed, acknowledge resolution and activate the wave.

```bash
run_step state-update/scripts/update-wave-status.py --wave 1 --status active --resolve-blocker
```

## Record the live result

Run the actual discovery, restart, and scoped recall scenario after activation. The preflight summary belongs with diagnostics. Keep `client-verification/AC-2` incomplete until the live trial meets its acceptance criterion. If the trial fails, record the result separately and keep the required observation absent or unapproved.

After a successful live trial, save the sanitized scenario results at the declared observation path. Capture that artifact before a read-only technical reviewer checks that the trial met the criterion.

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture-item --criterion client-verification/AC-2 --item live-trial --attempt 1 \
  --review-role pe
```

Use the [criterion evidence procedure](../provenance-builder/SKILL.md#capture-and-register-criterion-evidence) to stage the returned review and register it with `record-item`. Use the next eligible attempt number if an earlier attempt has been registered. Complete the base wave checks and reviews, build and validate provenance, then record completion through the [named-run completion procedure](named-runs.md#capture-register-and-complete).
