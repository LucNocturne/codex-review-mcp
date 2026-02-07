# codex-review-mcp

Expose `codex` CLI as an MCP stdio tool, with `review` as structured parameters.

## Tool

- Tool name: `codex`
- Supported subcommand: `review`

## Parameters

- `subcommand`: currently only `review`
- `prompt`: optional review instructions
- `cd`: working directory for review
- `base`: review diff against base branch
- `commit`: review a specific commit
- `uncommitted`: include staged/unstaged/untracked changes
- `title`: optional review title
- `config`: extra `-c key=value` items
- `timeout_seconds`: execution timeout

## Register in Codex CLI

```bash
codex mcp add codex-review-wrapper -- python3 /absolute/path/to/codex_review_mcp.py
codex mcp list --json
```

## Example call payload

```json
{
  "name": "codex",
  "arguments": {
    "subcommand": "review",
    "cd": "/path/to/repo",
    "uncommitted": true,
    "prompt": "Focus on security and correctness"
  }
}
```
