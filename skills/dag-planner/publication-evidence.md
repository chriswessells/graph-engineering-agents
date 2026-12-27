---
id: named-publication-evidence-guide
title: Publication evidence for named runs
status: complete
created_at: 2026-12-26T23:19:00Z
---

# Publication evidence for named runs

Use a publication observation when a named run requires work to reach a separate Git remote, such as a wiki. These examples use reserved `.invalid` URLs and sample revisions. Substitute the release's actual identifiers before approving its spec or recording observations.

The workflow scripts read checkout files only. An authorized operator publishes and verifies the remote content separately. The reviewed observation records the release as verified at a particular time. A later check reports what the operator could verify at its own timestamp.

## Declare the targets

Choose the main repository guide commit first so its revision can appear in the pinned URL in the spec and both wiki pages. Keep the guide commit independent of the wiki publication criterion. A commit cannot include a URL that embeds its own as-yet-unknown ID.

In the spec frontmatter, add a single-line `evidence_requirements` entry with one observation per target. This example uses `AC-6` in the `wiki-release` spec. The wiki page revisions can remain unknown until publication.

```yaml
evidence_requirements: {"AC-6":{"first-session":{"type":"observation","path":"evidence/first-session.json","publication":{"remote":"https://forge.example.invalid/team/app.wiki.git","url":"https://forge.example.invalid/team/app/wiki/First-Session"}},"integration":{"type":"observation","path":"evidence/integration.json","publication":{"remote":"https://forge.example.invalid/team/app.wiki.git","url":"https://forge.example.invalid/team/app/wiki/Integration"}},"pinned-guide":{"type":"observation","path":"evidence/pinned-guide.json","publication":{"remote":"https://forge.example.invalid/team/app.git","url":"https://forge.example.invalid/team/app/blob/1111111111111111111111111111111111111111/docs/guide.md"}}}}
```

The approved plan binds the exact `remote` and `url` strings. Use an absolute HTTP or HTTPS Git remote and an absolute HTTPS expected URL. Keep the remote and URL free of credentials, whitespace, control characters, and backslashes. Use checkout-relative `path` values for observation files and `--deliverable` values for local implementation files. Keep publication URLs inside the `publication` declaration.

## Stage, publish, and independently verify

1. Prepare the guide change in the main repository and the wiki pages in a separate local checkout of the wiki Git remote. Stage and review the wiki changes locally. Check the page names and intended pinned guide links against the release plan. Prepublication checks use the staged files and known revisions.
2. Publish the guide commit to the main repository and verify that its pinned URL opens at that exact commit. After the pinned guide is reachable, publish the staged wiki commit through the separate wiki Git remote. Keep the wiki commit ID from the release.
3. Have an independent verifier resolve the current commit of the published wiki ref and confirm that it equals the staged release commit. Inspect both page files at that exact revision and open the rendered `First-Session` and `Integration` URLs separately. Confirm each page matches its published file and links to the pinned guide, then resolve the published ref again to confirm it stayed at the checked revision. If either ref check yields a different commit, stop that observation and verify the actual current revision as a separate release. Open the pinned guide URL independently and confirm its content and commit in the main repository.
4. Record the checked URL, exact content revision, and verification timestamp for each target. Record the wiki commit for each page checked at that revision and the main repository commit for the guide. Obtain and register each observation review before completing the publication criterion.

For the local staging step, set `WIKI_CHECKOUT` to the separate wiki checkout and review the staged changes there.

```bash
git -C "$WIKI_CHECKOUT" add -- First-Session.md Integration.md
git -C "$WIKI_CHECKOUT" diff --cached -- First-Session.md Integration.md
```

## Register the verified release

Create each observation at its declared checkout path. For example, `evidence/first-session.json` could hold the following verified result. Write the corresponding URL and revision to `evidence/integration.json` and `evidence/pinned-guide.json` after verifying each target.

```json
{
  "remote": "https://forge.example.invalid/team/app.wiki.git",
  "url": "https://forge.example.invalid/team/app/wiki/First-Session",
  "revision": "2222222222222222222222222222222222222222",
  "result": "verified",
  "observed_at": "2026-12-26T18:00:00Z"
}
```

The observed remote and URL must match the declaration exactly. Use a nonzero full lowercase SHA-1 or SHA-256 Git object ID and an RFC 3339 timestamp with a timezone. Historical and refresh timestamps accept up to six fractional-second digits. Capture the observation before the technical reviewer starts, and keep its bytes fixed through registration. Use the `run_step` helper and staging directory from the [named-run guide](named-runs.md#capture-register-and-complete).

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  capture-item --criterion wiki-release/AC-6 --item first-session --attempt 1 \
  --review-role pe
```

Give the read-only reviewer the captured observation and identity. Ask the reviewer to return that identity and the full structured review in its response. The parent verifies the returned identity against the capture and copies the capture's `run_id`, `dag_digest`, `wave`, `criterion_id`, `item_id`, `evidence_type`, `artifact_path`, `attempt`, `snapshot_id`, and `review_role` into the separate Markdown review's frontmatter. The parent copies the complete reviewer-written body verbatim after the frontmatter. A successful review opens with this verdict section.

```markdown
## Review Verdict

**Verdict:** APPROVED
```

The parent stages the separate review at `$stage/first-session-review.md`, sets `FIRST_SESSION_SNAPSHOT` from the capture, and registers the report.

```bash
run_step provenance-builder/scripts/record-evidence.py --wave 1 \
  record-item --criterion wiki-release/AC-6 --item first-session --attempt 1 \
  --snapshot "$FIRST_SESSION_SNAPSHOT" --report "$stage/first-session-review.md"
```

Repeat capture, review, and registration with `integration` and `pinned-guide`, using separate report paths and snapshot IDs. Build and validate provenance before marking the wave complete. The verified evidence item contains the reviewed publication as `historical_publication`.

## Check publication status

Read the verified reference and the latest applicable check for one target.

```bash
run_step provenance-builder/scripts/publication-status.py --wave 1 \
  --criterion wiki-release/AC-6 --item first-session
```

The status output includes the declared `target`, `historical_publication`, `latest_check` (or `null`), and `status`. To refresh after separately authorized verification, put a report in the same checkout-relative staging directory outside `.state/` and `.git/`. Copy the top-level identity fields from `run_id` through `report_digest` shown below. Set `remote` and `expected_url` from `target.remote` and `target.url`. Use the observed timestamp, absolute HTTP(S) URL, and full Git revision from the latest check. For example, save this structure at `$stage/first-session-check.json` and replace the placeholder digests with actual values.

```json
{
  "run_id": "issue-12",
  "dag_digest": "<approved-dag-digest>",
  "wave": 1,
  "criterion_id": "wiki-release/AC-6",
  "item_id": "first-session",
  "snapshot_id": "<historical-observation-snapshot-id>",
  "report_digest": "<registered-observation-review-digest>",
  "remote": "https://forge.example.invalid/team/app.wiki.git",
  "expected_url": "https://forge.example.invalid/team/app/wiki/First-Session",
  "observed_at": "2026-12-26T19:00:00Z",
  "result": "verified",
  "checked_url": "https://forge.example.invalid/team/app/wiki/First-Session",
  "revision": "3333333333333333333333333333333333333333"
}
```

For a target that could not be reached or verified, keep the same identity fields and observation timestamp. Set `result` to `unavailable` and provide a nonblank `reason` in place of `checked_url` and `revision`. Use a timestamp later than the historical observation and any previous check for that reference. Submitting the exact same check again is safe.

```bash
run_step provenance-builder/scripts/publication-status.py --wave 1 \
  --criterion wiki-release/AC-6 --item first-session \
  --refresh-report "$stage/first-session-check.json"
```

| Status | Meaning |
| --- | --- |
| `unchecked` | No check applies to the current reviewed reference. |
| `current` | The supplied check verified the same URL and Git revision as the reviewed release. |
| `changed` | The supplied check verified a different URL or Git revision. The example above changes the revision. |
| `unavailable` | The supplied check could not reach or verify the target. |

The status command requires valid historical evidence and stores only the latest check against that evidence. It preserves the reviewed release record and completed wave status. A newly reviewed observation becomes the reference for later checks. Ordinary checkout validation remains offline and continues to validate the recorded evidence.
