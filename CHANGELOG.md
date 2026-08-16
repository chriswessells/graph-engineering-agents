# Changelog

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
