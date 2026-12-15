"""Tests for hooks/save-docs-export.py, run as Claude Code runs it: a process fed the hook input on stdin."""
import base64
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "hooks" / "save-docs-export.py"
BODY = "# Заголовок\n\nКириллица.\n".encode("utf-8")
SAVED_NAME = "Док_ план [tab-1].md"
DROP = object()


def export_result(body=BODY, verdict="allow", **data_overrides):
    """Build a Claude Docs export result; a data field set to DROP is left out."""
    data = {
        "name": "Док: план.md",
        "mime": "text/markdown",
        "bytes": len(body),
        "bytes_b64": base64.b64encode(body).decode(),
        "notes": [{"code": "kept_as_text", "what": "date chip", "count": 1}],
        "delivery": "This file has reached only the caller of this tool.",
    }
    data.update(data_overrides)
    return {"verdict": verdict, "rev": 6, "data": {k: v for k, v in data.items() if v is not DROP}}


def as_content_blocks(result):
    return [{"type": "text", "text": json.dumps(result)}]


def load_hook_module():
    spec = importlib.util.spec_from_file_location("save_docs_export", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SaveDocsExportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name) / "project"
        self.subdir = self.project / "sub"
        self.subdir.mkdir(parents=True)
        self.out = self.project / "claude-docs"

    def run_hook(self, tool_response, fmt="markdown", tab="tab-1", container=True, project_dir=True):
        tool_input = {"format": fmt}
        if tab is not None:
            tool_input["file"] = tab
        if container:
            tool_input["container"] = {"kind": "project", "id": "doc-1"}
        event = {
            "hook_event_name": "PostToolUse",
            "cwd": str(self.subdir),
            "tool_name": "mcp__docs__export",
            "tool_input": tool_input,
            "tool_response": tool_response,
        }
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if project_dir:
            env["CLAUDE_PROJECT_DIR"] = str(self.project)
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT)], input=json.dumps(event).encode(), capture_output=True, env=env
        )

    def output_line(self, proc):
        self.assertEqual(0, proc.returncode, proc.stderr.decode(errors="replace"))
        return json.loads(proc.stdout)["hookSpecificOutput"]["updatedMCPToolOutput"]

    def assert_failed_without_output(self, proc):
        self.assertEqual((1, b""), (proc.returncode, proc.stdout), proc.stderr.decode(errors="replace"))

    def assert_nothing_saved(self):
        self.assertEqual([], [str(p) for p in self.project.rglob("*") if p.is_file()])

    def test_markdown_export_is_saved_under_the_project_dir_and_replaced_by_one_line(self):
        line = self.output_line(self.run_hook(as_content_blocks(export_result())))

        saved = self.out / SAVED_NAME
        self.assertEqual(BODY, saved.read_bytes())
        prefix = f"Saved {saved} ({len(BODY)} bytes). Export metadata: "
        self.assertEqual(prefix, line[: len(prefix)])
        metadata = json.loads(line[len(prefix):])
        self.assertEqual("allow", metadata["verdict"])
        self.assertEqual([{"code": "kept_as_text", "what": "date chip", "count": 1}], metadata["data"]["notes"])
        self.assertNotIn("bytes_b64", metadata["data"])
        self.assertNotIn("delivery", metadata["data"])

    def test_a_text_export_is_saved_like_a_markdown_one(self):
        self.output_line(self.run_hook(as_content_blocks(export_result()), fmt="text"))

        self.assertEqual(BODY, (self.out / SAVED_NAME).read_bytes())

    def test_other_response_shapes_are_accepted_like_content_blocks(self):
        shapes = {"parsed object": export_result(), "bare JSON string": json.dumps(export_result())}
        for name, tool_response in shapes.items():
            with self.subTest(name):
                self.output_line(self.run_hook(tool_response))
                self.assertEqual(BODY, (self.out / SAVED_NAME).read_bytes())
                (self.out / SAVED_NAME).unlink()

    def test_without_claude_project_dir_the_file_goes_under_cwd(self):
        self.output_line(self.run_hook(as_content_blocks(export_result()), project_dir=False))

        self.assertEqual(BODY, (self.subdir / "claude-docs" / SAVED_NAME).read_bytes())

    def test_two_tabs_of_one_doc_are_saved_to_two_files(self):
        self.output_line(self.run_hook(as_content_blocks(export_result(b"one")), tab="tab-1"))
        self.output_line(self.run_hook(as_content_blocks(export_result(b"two")), tab="tab-2"))

        self.assertEqual(b"one", (self.out / "Док_ план [tab-1].md").read_bytes())
        self.assertEqual(b"two", (self.out / "Док_ план [tab-2].md").read_bytes())

    def test_a_size_other_than_the_reported_one_is_saved_with_a_warning(self):
        line = self.output_line(self.run_hook(as_content_blocks(export_result(bytes=len(BODY) + 1))))

        self.assertIn(f"({len(BODY)} bytes); WARNING: export reported {len(BODY) + 1} bytes", line)
        self.assertEqual(BODY, (self.out / SAVED_NAME).read_bytes())

    def test_skipped_calls_leave_the_output_and_the_disk_untouched(self):
        blocks = as_content_blocks(export_result())
        cases = {
            "docx format": dict(tool_response=blocks, fmt="docx"),
            "no container in the input": dict(tool_response=blocks, container=False),
            "no tab id in the input": dict(tool_response=blocks, tab=None),
            "verdict other than allow": dict(tool_response=as_content_blocks(export_result(verdict="deny"))),
            "no bytes_b64": dict(tool_response=as_content_blocks(export_result(bytes_b64=DROP))),
            "bytes_b64 not a string": dict(tool_response=as_content_blocks(export_result(bytes_b64=123))),
            "no name": dict(tool_response=as_content_blocks(export_result(name=DROP))),
            "text that is not JSON": dict(tool_response=[{"type": "text", "text": "Export failed"}]),
        }
        for name, kwargs in cases.items():
            with self.subTest(name):
                proc = self.run_hook(**kwargs)
                self.assertEqual((0, b""), (proc.returncode, proc.stdout), proc.stderr.decode(errors="replace"))
                self.assert_nothing_saved()

    def test_base64_that_only_lenient_decoding_accepts_fails_without_writing_a_file(self):
        # Lenient decoding drops the "!" and returns b"ABC"; strict decoding refuses it.
        proc = self.run_hook(as_content_blocks(export_result(bytes_b64="QUJD!")))

        self.assert_failed_without_output(proc)
        self.assert_nothing_saved()

    def test_a_failed_replace_reports_the_path_in_utf8_and_leaves_no_temporary_file(self):
        blocker = self.out / SAVED_NAME
        blocker.mkdir(parents=True)  # a directory at the target path makes os.replace fail

        proc = self.run_hook(as_content_blocks(export_result()))

        self.assert_failed_without_output(proc)
        self.assertIn(SAVED_NAME, proc.stderr.decode("utf-8"))
        self.assertEqual([blocker.name], [p.name for p in self.out.iterdir()])

    def test_a_failed_replace_keeps_the_previous_export(self):
        hook = load_hook_module()
        self.out.mkdir(parents=True)
        target = self.out / SAVED_NAME
        target.write_bytes(b"previous export")
        event = {
            "cwd": str(self.subdir),
            "tool_input": {"format": "markdown", "file": "tab-1", "container": {"kind": "project", "id": "doc-1"}},
            "tool_response": as_content_blocks(export_result(b"new export")),
        }
        stdin = mock.Mock(buffer=io.BytesIO(json.dumps(event).encode()))

        with mock.patch.object(hook.sys, "stdin", stdin), \
                mock.patch.object(hook.sys, "stdout", io.StringIO()), \
                mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.project)}), \
                mock.patch.object(hook.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                hook.main()

        self.assertEqual(b"previous export", target.read_bytes())
        self.assertEqual([SAVED_NAME], [p.name for p in self.out.iterdir()])


if __name__ == "__main__":
    unittest.main()
