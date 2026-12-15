---
name: export-claude-docs
description: Use after a Claude Docs document is created or changed, once the edits are done. Exports every tab of the document to Markdown with the Claude Docs export tool, so the save-docs-export hook saves each tab to claude-docs/ in the project root.
---

1. Get the tab ids: Claude Docs `read` with `ref: {"object": "project", "id": "<doc id>"}`. They are the keys of
   `value.tabs`.
2. Export each tab: Claude Docs `export` with `container: {"kind": "project", "id": "<doc id>"}`, `file: "<tab id>"`,
   and `format: "markdown"`.
3. The hook replaces each result with `Saved <path> (<n> bytes). Export metadata: {...}`. Report the paths, and
   anything `data.notes` says the export left out or kept as text.

If a result carries `bytes_b64` instead, the file was not saved. Do not copy the base64 anywhere. Tell the user, and
quote the hook error that starts with `save-docs-export:` if Claude Code reported one.
