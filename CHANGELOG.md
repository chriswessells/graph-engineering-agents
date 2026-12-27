---
id: changelog
title: Changelog
status: complete
created_at: 2026-08-16T19:39:50Z
---

# Changelog

Dates use UTC.

## 2026-12-27

### Added

- Added `--force` to the Codex installer for reinstalling all bundled files in project or global mode, including identical copies. Combine it with `--dry-run` to preview the reinstall. [Commit `635e4bd`](https://github.com/chriswessells/graph-engineering-agents/commit/635e4bd8706634fff8051fc1d6c7aff23e331d32)

### Fixed

- Named workflow commands report the Python 3.12 minimum, the detected version, and the executable before loading workflow modules. The installed instructions show how to select and verify a supported interpreter. [Issue #29](https://github.com/chriswessells/graph-engineering-agents/issues/29), [PR #30](https://github.com/chriswessells/graph-engineering-agents/pull/30)

### Documentation

- Added an opt-in provider readiness guide for authenticated verification. It explains how to probe the intended session with synthetic input, record sanitized diagnostics, and repeat the probe before clearing an external wait. The live criterion still requires a successful trial and a registered observation. [Issue #26](https://github.com/chriswessells/graph-engineering-agents/issues/26), [PR #28](https://github.com/chriswessells/graph-engineering-agents/pull/28)
- Clarified that read-only reviewers return their complete verdict and capture identity. The Codex parent stages and registers the verbatim review for both wave reviews and criterion observations. [Issue #27](https://github.com/chriswessells/graph-engineering-agents/issues/27), [PR #28](https://github.com/chriswessells/graph-engineering-agents/pull/28)
- Added repository and orchestration instructions requiring a changelog entry for each completed change, with an assigned owner and a pull request, code review, or implementation commit reference when available. [Commit `f182a40`](https://github.com/chriswessells/graph-engineering-agents/commit/f182a40eefc73343cc68e0ad138e6a4d450f0c01)

## 2026-12-26

### Added

- Named runs can declare issue-specific specs, designs, and checkout-relative deliverables, including documentation. Each run has its own DAG, wave state, reviews, and provenance. Cross-run prerequisites pin a verified completed wave. Invocations without `--run` continue to use checkout-wide state. [Issue #6](https://github.com/chriswessells/graph-engineering-agents/issues/6), [PR #7](https://github.com/chriswessells/graph-engineering-agents/pull/7)
- Named-run resume reports `run_status` separately from DAG approval status. Completion requires verified terminal records and current provenance. Wave handoffs list local dependencies and pinned external prerequisites separately. [Issue #9](https://github.com/chriswessells/graph-engineering-agents/issues/9), [PR #10](https://github.com/chriswessells/graph-engineering-agents/pull/10)
- Acceptance criteria can require their own captured test results and reviewed observations in addition to shared wave evidence. Missing or stale items leave the affected criterion incomplete during live validation. [Issue #12](https://github.com/chriswessells/graph-engineering-agents/issues/12), [PR #13](https://github.com/chriswessells/graph-engineering-agents/pull/13)
- Resume and wave handoffs show current evidence for each pinned prerequisite. Historical verified completion remains the default eligibility check. Plans can require current evidence with `--require-current-prerequisites`. [Issue #14](https://github.com/chriswessells/graph-engineering-agents/issues/14), [PR #15](https://github.com/chriswessells/graph-engineering-agents/pull/15)
- Named waves can record an external wait with its outstanding action. Resume skips the waiting wave and keeps independent waves eligible. An operator acknowledges resolution with `--resolve-blocker` when reactivating the wave. [Issue #19](https://github.com/chriswessells/graph-engineering-agents/issues/19), [PR #20](https://github.com/chriswessells/graph-engineering-agents/pull/20)
- Named waves accept supplemental, content-bound prose reviews. The guide shows how to stage reports within the checkout outside `.state/` and `.git/`. Completion still requires a technical approval. [Issue #22](https://github.com/chriswessells/graph-engineering-agents/issues/22), [PR #23](https://github.com/chriswessells/graph-engineering-agents/pull/23)
- Named criterion observations can record publication to a separate Git remote, including the reviewed URL and exact revision. Separately verified refreshes report whether evidence is unchecked, current, changed, or unavailable. Default validation stays offline and refreshes preserve recorded completion. [Issue #24](https://github.com/chriswessells/graph-engineering-agents/issues/24), [PR #25](https://github.com/chriswessells/graph-engineering-agents/pull/25)

### Changed

- Rerunning the Codex installer updates changed bundle files in both project and global installs. It skips identical files, preserves file permissions on replacement, and previews changes with `--dry-run`. Updates overwrite local edits to installed bundle files. [PR #5](https://github.com/chriswessells/graph-engineering-agents/pull/5)
- Prose-only technical waves go to the writer. Mixed waves split ownership by deliverable, and the primary session assembles the canonical changelist from implementer handoffs. [Issue #17](https://github.com/chriswessells/graph-engineering-agents/issues/17), [PR #18](https://github.com/chriswessells/graph-engineering-agents/pull/18)

### Fixed

- Provenance counts only an exact `APPROVED` value in the structured verdict field. Quoted approvals, ambiguous verdicts, and missing verdicts no longer supply approval evidence. [Issue #1](https://github.com/chriswessells/graph-engineering-agents/issues/1), [PR #2](https://github.com/chriswessells/graph-engineering-agents/pull/2)
- Wave initiation and activation require an approved DAG and completed prerequisites. Approval is tied to the reviewed DAG digest, and activation rejects stale handoffs until regenerated. [Issue #3](https://github.com/chriswessells/graph-engineering-agents/issues/3), [PR #4](https://github.com/chriswessells/graph-engineering-agents/pull/4)
- Named wave test and review registrations bind to captured file contents. Validation detects edits at the same path, even after rebuilding provenance. Completed waves can refresh evidence while preserving earlier records and the completion timestamp. [Issue #8](https://github.com/chriswessells/graph-engineering-agents/issues/8), [PR #11](https://github.com/chriswessells/graph-engineering-agents/pull/11)
- Sealing a new named DAG requires the architect's structured approval for that run and digest. The seal binds the exact review artifact and preserves earlier seals under their original rules. [Issue #16](https://github.com/chriswessells/graph-engineering-agents/issues/16), [PR #18](https://github.com/chriswessells/graph-engineering-agents/pull/18)
- New named plans require the spec reviewer's approval and both engineering and architecture approvals for each design. Plans bind those reviews to the artifact versions that were approved and preserve historical seals. [Issue #21](https://github.com/chriswessells/graph-engineering-agents/issues/21), [PR #23](https://github.com/chriswessells/graph-engineering-agents/pull/23)

## 2026-12-25

### Added

- Added Codex support alongside Kiro, including seven custom roles, the `$graph-orchestrator` skill, and a project installer. [Commit `b110a3e`](https://github.com/chriswessells/graph-engineering-agents/commit/b110a3efe7e20ee48d21eb73823e608cf6778171)
- Added user-wide Codex installation with `scripts/install-codex.py --global`. It installs roles in `~/.codex/agents` and skills in `~/.agents/skills`. [Commit `d95b16a`](https://github.com/chriswessells/graph-engineering-agents/commit/d95b16ab5c7e542913256d16ab0dd240368fdd6d)

## 2026-08-16

### Fixed: Sub-agent shell access and `gh` binary resolution

**Problem:** The orchestrator agent could not successfully delegate shell commands to the coder sub-agent. Multiple issues were identified and resolved:

1. **`toolsSettings.crew` is not a valid config key** — Changed to `toolsSettings.subagent` in the orchestrator config. The runtime uses `toolsSettings.subagent` to resolve sub-agent names to their `.json` config files and provision declared tools.

2. **Agent `.md` files not discovered by runtime** — The `kiro-cli` runtime only resolves `.json` agent configs for sub-agent dispatch. Created `.json` versions of all 8 agents alongside the `.md` source files.

3. **Orchestrator not delegating** — The orchestrator's system prompt was too abstract about delegation and had `read`/`todo_list` tools that encouraged it to do work directly. Reduced tools to `["subagent"]` only and rewrote the prompt with explicit delegation-first instructions.

4. **`includePowers: true` required** — Added to `coder.json` so installed powers (including github-cli-power) are loaded into the coder's context.

5. **`gh` binary not found by sub-agent** — After investigating sub-agent session histories (`sub-executions/*.jsonl`), the root cause is confirmed: **the kiro-cli sub-agent framework does NOT resolve custom agent names to their config files**. When the orchestrator dispatches to "coder", the runtime creates a generic sub-agent with a fixed default tool set (`file_search`, `grep_search`, `list_directory`, `read_file`, `kiro_powers`, `subagent_response`). The `coder.json` config — including its `"tools": ["read", "write", "shell"]` declaration — is never loaded. The sub-agent has no `execute_bash` tool at all, so it cannot run any shell commands including `gh`.

**Evidence from session histories:**
- Sub-agent `agentMode` shows `"orchestrator"` (not `"coder"`)
- Tools available to sub-agent: `file_search`, `grep_search`, `kiro_powers`, `list_directory`, `read_file`, `subagent_response`
- No `execute_bash` or `fs_write` ever provisioned
- Steering loaded: global `~/.kiro/steering/*.md` files (auto-loaded), NOT coder's `resources`
- `toolsSettings.subagent.availableAgents` only restricts which names can be dispatched — it does NOT resolve names to config files

**Root cause:** Platform limitation in kiro-cli. The `toolsSettings.subagent` configuration controls agent name validation but does not trigger agent config resolution for tool provisioning. Sub-agents always get the default read-only tool set regardless of what their `.json` config declares.

**Status:** Blocked on platform support for custom agent resolution in sub-agent dispatch. The agent configs are correctly authored but the runtime doesn't consume them for sub-agent provisioning.

### Changed

- `agents/orchestrator.json` — tools reduced to `["subagent"]`, prompt rewritten for delegation-first behavior, `toolsSettings.crew` → `toolsSettings.subagent`
- `agents/coder.json` — added `"includePowers": true`, added `gh *`, `uv *`, `uvx *`, `tsc *`, `rm *` to shell allow list
- `agents/quality.json` — added `npx *`, `node *`, `python *`, `python3 *`, `vitest *`, `tox *`, `uv run *` to shell allow
- `agents/writer.json` — added `shell` tool with `python3 *`/`python *` allowed, added `.state/**` to fs_write
- `agents/adversarial-pe.json` — added `shell` to tools, added `git show *`, `npx *`, `python *`, `python3 *`
- `agents/adversarial-architect.json` — added `shell` to tools, added `aws *`, `sam validate*`, `cfn-lint *`, `git show *`
- All agents converted to `.json` format for runtime discovery
- `spec/session-context.md` and `spec/agent-graph-plan.md` — corrected `toolsSettings.crew` → `toolsSettings.subagent` references
