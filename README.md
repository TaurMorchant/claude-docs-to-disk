# save-docs-export

Export Claude Docs to Markdown files without spending your context window on them.

The Claude Docs `export` tool returns the whole file to Claude as base64. A 17 KB Markdown tab costs about 20000
tokens of context, and Claude still has to write the file to disk itself. This Claude Code plugin catches the export,
saves the file to `claude-docs/` in your project, and shows Claude a single line with the path instead. A bundled skill
has Claude export every tab after it creates or edits a document, so the Markdown copy on disk stays current.

## Install

Requires Claude Code with the Claude Docs connector, and Python 3 on `PATH` as `python`.

1. Install the plugin:

   ```text
   /plugin marketplace add <owner>/<repo>
   /plugin install save-docs-export@save-docs-export
   ```

2. Add this line to `~/.claude/CLAUDE.md`, so Claude exports a document after each change:

   ```markdown
   After a Claude Docs document is created or changed, apply the `save-docs-export:export-claude-docs` skill.
   ```

3. Start a new session. Plugins load when a session starts.

To keep the exports out of a project's repository, add `claude-docs/` to its `.gitignore`.

## What you get

Each tab is saved as `claude-docs/<doc title> [<tab id>].md` in the project root, and exporting the tab again replaces
the file. In place of the base64, Claude sees:

```text
Saved C:\work\project\claude-docs\Plan [470a7a69-ffd9].md (17391 bytes). Export metadata: {"verdict": "allow", "rev": 6, "data": {"name": "Plan.md", "mime": "text/markdown", "bytes": 17391, "notes": [...]}}
```

The metadata keeps the export's `notes`, so Claude can still tell you what the export left out. Only `markdown` and
`text` exports are saved; `docx`, `pdf`, `html`, and `notion` exports reach Claude unchanged.

## If Claude still gets base64

- The plugin is not enabled, or the session started before you installed it. Check `/plugin`, then start a new
  session.
- `python` is not on `PATH` for the shell that runs hooks.
- The hook failed, for example because it could not write the file. Claude Code reports a hook error that starts with
  `save-docs-export:`.

## Development

```bash
PYTHONIOENCODING=utf-8 python -m unittest discover -s tests
```
