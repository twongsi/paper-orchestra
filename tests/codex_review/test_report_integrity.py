"""Regression checks for cancellation cleanup and source-bound table findings.

These tests use mocked subprocesses and synthetic extracted cells. They do not
invoke a real Codex process or establish model review quality.
"""
from __future__ import annotations

from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest import mock


SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/codex-review/scripts"
sys.path.insert(0, str(SCRIPTS))
import codex_review as runner
from review_checks import run_checks


def cell(row: int, column: int, text: str) -> dict:
    return {"locator": f"T001:R{row:03d}:C{column:03d}", "text": text,
            "kind": "table_cell", "table": 1, "row": row, "column": column}


def table_bundle(left: str = "0.617", right: str = "0.65", *, missing_right: bool = False) -> dict:
    def blocks(value: str) -> list[dict]:
        return [cell(1, 1, "Condition"), cell(1, 2, "H/C"),
                cell(2, 1, "Longan 500 C"), cell(2, 2, value)]

    right_blocks = blocks(right)
    if missing_right:
        right_blocks.pop()
    return {"documents": [{"id": "LEFT", "blocks": blocks(left)},
                          {"id": "RIGHT", "blocks": right_blocks}],
            "assets": []}


class ReportIntegrityTests(unittest.TestCase):
    def table_finding(self, bundle: dict) -> dict:
        result = run_checks(bundle, [{"id": "table-values", "type": "table_equality",
                                     "tables": [{"document": "LEFT", "table": 1},
                                                {"document": "RIGHT", "table": 1}]}])
        self.assertEqual(result["checks"][0]["status"], "FAIL")
        self.assertEqual(result["gaps"], [])
        self.assertEqual(len(result["findings"]), 1)
        return result["findings"][0]

    def test_keyboard_interrupt_terminates_and_reaps_detached_child(self) -> None:
        child = mock.Mock(pid=424242, returncode=-signal.SIGKILL)
        child.poll.return_value = None
        child.communicate.side_effect = [KeyboardInterrupt(), ("", None)]
        with tempfile.TemporaryDirectory(prefix="codex-interrupt-test-") as directory:
            work = Path(directory)
            with mock.patch.object(runner.subprocess, "Popen", return_value=child), \
                 mock.patch.object(runner.os, "killpg") as terminate:
                with self.assertRaises(runner.ReviewError):
                    runner.run_codex("fake-codex", work, "synthetic prompt", "schema.json",
                                     "out.json", [], 900, work / "run.log")
                self.assertTrue(any(call.args[0] == child.pid for call in terminate.call_args_list),
                                "Cancellation must terminate the detached child process group")
                self.assertTrue(child.communicate.call_count >= 2 or child.wait.called,
                                "Cancellation must reap the child after terminating it")
                self.assertFalse((work / "out.json").exists())

    def test_table_difference_quotes_the_differing_nonheader_cells(self) -> None:
        bundle = table_bundle()
        finding = self.table_finding(bundle)
        evidence = {(item["document_id"], item["locator"], item["quote"])
                    for item in finding["evidence"]}
        self.assertIn(("LEFT", "T001:R002:C002", "0.617"), evidence)
        self.assertIn(("RIGHT", "T001:R002:C002", "0.65"), evidence)
        runner.validate_findings([finding], bundle)

    def test_blank_differing_cell_is_valid_only_when_source_cell_is_empty(self) -> None:
        bundle = table_bundle(left="")
        finding = self.table_finding(bundle)
        evidence = {(item["document_id"], item["locator"], item["quote"])
                    for item in finding["evidence"]}
        self.assertIn(("LEFT", "T001:R002:C002", ""), evidence)
        self.assertIn(("RIGHT", "T001:R002:C002", "0.65"), evidence)
        runner.validate_findings([finding], bundle)

        # An empty quote must not become permission to cite arbitrary content.
        bundle["documents"][0]["blocks"][-1]["text"] = "nonempty source"
        with self.assertRaises(runner.ReviewError):
            runner.validate_findings([finding], bundle)
        bundle["documents"][0]["blocks"][-1].update(text="", kind="paragraph")
        with self.assertRaises(runner.ReviewError):
            runner.validate_findings([finding], bundle)

    def test_missing_cell_uses_existing_evidence_and_describes_absent_coordinate(self) -> None:
        bundle = table_bundle(missing_right=True)
        finding = self.table_finding(bundle)
        evidence = {(item["document_id"], item["locator"], item["quote"])
                    for item in finding["evidence"]}
        self.assertIn(("LEFT", "T001:R002:C002", "0.617"), evidence)
        self.assertFalse(any(item["document_id"] == "RIGHT" and item["locator"] == "T001:R002:C002"
                             for item in finding["evidence"]),
                         "A missing cell cannot be cited as an existing source block")
        self.assertIn("RIGHT", finding["description"])
        self.assertRegex(finding["description"].lower(), r"missing|absent|not present")
        self.assertRegex(finding["description"],
                         r"R0*2:C0*2|\(\s*2\s*,\s*2\s*\)|[Rr]ow\s+2[^\n]*[Cc]olumn\s+2")
        runner.validate_findings([finding], bundle)


if __name__ == "__main__":
    unittest.main()
