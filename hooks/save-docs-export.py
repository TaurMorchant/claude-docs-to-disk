"""PostToolUse hook: save a Claude Docs Markdown/text export to <project>/claude-docs and hide its base64 from the model."""
import base64
import json
import os
import re
import sys
import tempfile
from pathlib import Path

TEXT_FORMATS = {"markdown", "text"}
OUTPUT_DIR = "claude-docs"


def parse_response(tool_response):
    """Return the Claude Docs export result, or None if the response does not look like one.

    The MCP response arrives as a list of content blocks whose text is the result JSON;
    a bare JSON string or an already parsed object is accepted too.
    """
    candidates = tool_response if isinstance(tool_response, list) else [tool_response]
    for item in candidates:
        if isinstance(item, dict) and item.get("type") == "text":
            item = item.get("text")
        if isinstance(item, str):
            try:
                item = json.loads(item)
            except ValueError:
                continue
        if not isinstance(item, dict) or item.get("verdict") != "allow":
            continue
        data = item.get("data")
        if isinstance(data, dict) and isinstance(data.get("bytes_b64"), str) and data.get("name"):
            return item
    return None


def safe_name(name):
    # shortcut: does not rename reserved device names such as CON.md; add if a doc is ever titled that way.
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")
    return cleaned or "export.md"


def file_name(export_name, tab_id):
    """Add the tab id to the export name, which holds only the doc title, so tabs of one doc do not collide."""
    path = Path(safe_name(export_name))
    return f"{path.stem} [{safe_name(tab_id)}]{path.suffix}"


def write_atomically(target, raw):
    """Write through a temporary file in the same folder so a failed write never truncates the previous export."""
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def main():
    event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    tool_input = event.get("tool_input") or {}
    if tool_input.get("format") not in TEXT_FORMATS:
        return 0
    # Claude Docs export takes a container and a tab id; this keeps export tools of other servers out.
    if not isinstance(tool_input.get("container"), dict) or not tool_input.get("file"):
        return 0
    result = parse_response(event.get("tool_response"))
    if result is None:
        return 0
    data = result["data"]

    raw = base64.b64decode(data["bytes_b64"], validate=True)
    # cwd follows every `cd` of the session; CLAUDE_PROJECT_DIR stays at the project root.
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or "."
    target_dir = Path(root) / OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / file_name(data["name"], tool_input["file"])
    write_atomically(target, raw)

    metadata = {k: v for k, v in result.items() if k != "data"}
    # "delivery" tells the caller the file is not saved yet, which is false once the hook has written it.
    metadata["data"] = {k: v for k, v in data.items() if k not in ("bytes_b64", "delivery")}
    message = f"Saved {target} ({len(raw)} bytes)"
    expected = data.get("bytes")
    if isinstance(expected, int) and expected != len(raw):
        message += f"; WARNING: export reported {expected} bytes"
    # Keep notes, truncation flags and the like visible: the hook replaces the whole tool output.
    message += f". Export metadata: {json.dumps(metadata, ensure_ascii=False)}"
    json.dump(
        {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedMCPToolOutput": message}},
        sys.stdout,
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # leave the original tool output untouched so nothing is lost
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # a pipe on Windows defaults to the ANSI code page
        print(f"save-docs-export: {exc}", file=sys.stderr)
        sys.exit(1)
