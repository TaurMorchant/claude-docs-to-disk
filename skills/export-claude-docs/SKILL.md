---
name: export-claude-docs
description: Use after a Claude Docs document is created or changed, once the edits are done. Exports every tab of the document to Markdown with the Claude Docs export tool, so the save-docs-export hook saves each tab to claude-docs/ in the project root.
---

# Export a Claude Docs document to Markdown

Export every tab of the document once the document is ready or after each change to it.

1. List the tabs: call the Claude Docs `read` tool with `ref: {"object": "project", "id": "<doc id>"}`. The tab ids are
   the keys of `value.tabs`.
2. For each tab, call the Claude Docs `export` tool with `container: {"kind": "project", "id": "<doc id>"}`,
   `file: "<tab id>"`, and `format: "markdown"`.
3. Each call returns one line from the hook instead of the file:
   `Saved <path> (<n> bytes). Export metadata: {...}`. The file is
   `claude-docs/<doc title> [<tab id>].md` in the project root, and a later export of the same tab overwrites it.
4. Tell the user the saved paths. If `data.notes` in the metadata lists content that the export left out or kept as
   text, say what and how much.

If the export returns `bytes_b64` instead of the `Saved` line, the hook did not save the file. Either the plugin is not
enabled or `python` is not on `PATH`, or the hook ran and failed: Claude Code then reports a hook error that starts
with `save-docs-export:`. Do not copy the base64 into the reply or into a file by hand. Tell the user that the file was
not saved, and quote the hook error if there is one.
