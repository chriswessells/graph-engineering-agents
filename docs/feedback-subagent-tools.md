# Feedback: Sub-agents don't inherit custom agent tool configurations

## Summary

When an orchestrator agent dispatches a sub-agent via `toolsSettings.subagent`, the sub-agent does not load its corresponding `.json` config file. It always receives the default read-only tool set regardless of what the named agent declares in its `tools` array.

## Expected behavior

Given `~/.kiro/agents/orchestrator.json`:
```json
{
  "tools": ["subagent"],
  "toolsSettings": {
    "subagent": {
      "availableAgents": ["coder"],
      "trustedAgents": ["coder"]
    }
  }
}
```

And `~/.kiro/agents/coder.json`:
```json
{
  "tools": ["read", "write", "shell"],
  "permissions": { "rules": [{ "capability": "shell", "match": ["gh *", "git *"], "effect": "allow" }] }
}
```

When the orchestrator dispatches to "coder", the coder sub-agent should receive `execute_bash` (from the `shell` tag) and `fs_write` (from the `write` tag) as declared in its own config.

## Actual behavior

The coder sub-agent receives only: `file_search`, `grep_search`, `list_directory`, `read_file`, `kiro_powers`, `subagent_response`. No `execute_bash`, no `fs_write`. The sub-agent session shows `agentMode: "orchestrator"` rather than resolving to the coder agent's configuration.

## Why this matters

Multi-agent orchestration is the primary use case for custom agents. Without tool inheritance, it's impossible to build systems where:
- An orchestrator delegates shell commands to a coder agent
- A quality agent runs test suites autonomously
- Review agents use git commands to analyze diffs
- Any sub-agent does anything beyond reading files

The `toolsSettings.subagent` config and the agent `tools` declarations work correctly when running agents directly (`kiro-cli chat --agent coder`), but the value of these configs is in delegation — having a coordinator dispatch specialized agents that each carry their own permissions.

## Environment

- kiro-cli 2.18.0
- Also reproduced in Kiro IDE (same unified harness)
- Agent configs validated with `kiro-cli agent validate`
- Tested with both `.json` and `.md` agent formats
- Tested with `--agent-engine v3`

## Reproduction

1. Create orchestrator.json with `"tools": ["subagent"]` and `toolsSettings.subagent.availableAgents: ["coder"]`
2. Create coder.json with `"tools": ["read", "write", "shell"]`
3. Run `kiro-cli chat --agent orchestrator`
4. Ask it to delegate a shell command to the coder
5. Observe the coder sub-agent reports no shell tool available
