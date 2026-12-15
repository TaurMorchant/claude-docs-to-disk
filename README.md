# save-docs-export

A Claude Code plugin that saves Claude Docs exports to disk instead of Claude's context. The Claude Docs `export` tool
returns the exported file inline as base64, so a 17 KB Markdown tab costs about 20000 tokens. With this plugin, a
Markdown or text export lands in `claude-docs/` in the project root, and Claude sees one line with the path instead of
the base64.

## Install

You need Claude Code with the Claude Docs connector, and Python 3 on `PATH` as `python`.

1. Add the marketplace and install the plugin. From a local clone, pass the path of the clone:

   ```text
   /plugin marketplace add C:\path\to\claude-doc-export
   /plugin install save-docs-export@save-docs-export
   ```

2. Add the trigger for the bundled `export-claude-docs` skill to `~/.claude/CLAUDE.md`, so Claude exports every tab
   after it changes a document:

   ```markdown
   After a Claude Docs document is created or changed, apply the `save-docs-export:export-claude-docs` skill.
   ```

3. Start a new Claude Code session.

To keep the exports out of a project's repository, add `claude-docs/` to that project's `.gitignore`.

## What the hook does

The plugin registers a `PostToolUse` hook on MCP tools named `export`. The hook acts on a call only when all of these
hold:

- `tool_input.format` is `markdown` or `text`;
- `tool_input` carries a `container` and a `file`, as a Claude Docs export does;
- the response carries `verdict: "allow"` and `data.bytes_b64`.

For such a call, the hook decodes `data.bytes_b64` and saves the file as
`claude-docs/<doc title> [<tab id>]<extension>` in the directory that `CLAUDE_PROJECT_DIR` names, or in the hook's
`cwd` where that variable is unset. The title and the extension come from `data.name`, so a Markdown export ends in
`.md`. Characters that Windows does not allow in file names, and control characters, become `_`; leading and trailing
spaces and dots are dropped. A later export of the same tab replaces the file, and the replacement is atomic, so a
failed write keeps the previous version.

Claude then sees this output in place of the tool's response:

```text
Saved C:\work\project\claude-docs\Plan [470a7a69-ffd9].md (17391 bytes). Export metadata: {"verdict": "allow", "rev": 6, "data": {"name": "Plan.md", "mime": "text/markdown", "bytes": 17391, "notes": [...]}}
```

The metadata repeats the response without `bytes_b64` and `delivery`, so notes about content the export left out stay
visible. `delivery` is dropped because it says the file has not been saved.

Every other call passes through unchanged, including `docx`, `pdf`, `html`, and `notion` exports.

## When the export still returns base64

Claude sees the original response, base64 included, whenever the hook does not act on a call:

- The plugin is not enabled, or the session started before you installed it. Run `/plugin` to check, and start a new
  session.
- `python` is not on `PATH` for the shell that runs hooks: Git Bash on Windows, `sh` elsewhere.
- The hook failed, for example because the base64 is invalid or the file cannot be written. It exits with code 1 and
  writes `save-docs-export: <reason>` to stderr, which Claude Code reports as a hook error.

## Development

Run the tests from the repository root:

```bash
PYTHONIOENCODING=utf-8 python -m unittest discover -s tests
```

`PYTHONIOENCODING=utf-8` keeps the test report readable on Windows, where a failure message with a non-ASCII path can
otherwise fail to print.

The tests run `hooks/save-docs-export.py` as a separate process with a hook input on stdin, the way Claude Code runs
it.
