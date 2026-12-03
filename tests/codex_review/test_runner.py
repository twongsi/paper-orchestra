"""Independent subprocess tests of the review wrapper, using a fake CLI.

Passing these tests establishes transport, preprocessing and verdict guards. It
does not establish Codex model quality or that any real image was understood.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / ".claude/skills/codex-review/scripts"
RUNNER = SCRIPTS / "codex_review.py"
SHELL = SCRIPTS / "codex_review.sh"
FAKE_SOURCE = Path(__file__).parent / "helpers/fake_codex.py"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="codex review tests ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.report = self.root / "review output"
        self.log = self.root / "fake-invocations.jsonl"
        self.fake = self.root / "fake codex"
        shutil.copyfile(FAKE_SOURCE, self.fake)
        self.fake.chmod(0o755)
        self.env = dict(os.environ, FAKE_CODEX_LOG=str(self.log), FAKE_CODEX_MODE="ok")
        self.manifest = self.root / "bundle.json"

    def make_manifest(self, docs: list[dict], bundle_id: str = "runner-fixture") -> dict:
        manifest = {"schema_version": 1, "bundle_id": bundle_id, "documents": docs}
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")
        return manifest

    def text(self, name: str = "Manuscript.txt", value: str = "Synthetic fixture. H/C = 0.617.") -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
        return path

    def image(self, name: str = "Figure 5.png", color: str = "white") -> Path:
        from PIL import Image, ImageDraw

        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGB", (320, 200), color)
        ImageDraw.Draw(image).text((12, 12), "SYNTHETIC TEST FIXTURE", fill="black")
        image.save(path)
        return path

    def figures(self, count: int = 1) -> list[dict]:
        docs = [{"id": f"FIG{i}", "role": "figures", "path": self.image(f"figures/Figure {i}.png").name}
                for i in range(1, count + 1)]
        for doc in docs:
            doc["path"] = "figures/" + doc["path"]
        self.make_manifest(docs)
        return docs

    def mismatch(self) -> None:
        first = self.text("values/table.txt", "H/C = 0.617")
        second = self.text("values/response.txt", "H/C = 0.65")
        manifest = self.make_manifest([{"id": "TABLE", "role": "tables", "path": str(first)},
                                      {"id": "RESPONSE", "role": "response", "path": str(second)}])
        manifest["checks"] = [{"id": "ratio", "type": "numeric_consistency", "severity": "high",
                               "observations": [{"document": "TABLE", "locator": "L0001", "pattern": "H/C = (?P<value>[0-9.]+)"},
                                                {"document": "RESPONSE", "locator": "L0001", "pattern": "H/C = (?P<value>[0-9.]+)"}]}]
        self.manifest.write_text(json.dumps(manifest), encoding="utf-8")

    def run_cli(self, *extra: str, round_no: int = 1, mode: str = "ok", timeout: float = 30) -> subprocess.CompletedProcess:
        command = [sys.executable, str(RUNNER), "--manifest", str(self.manifest),
                   "--round", str(round_no), "--report-dir", str(self.report),
                   "--codex-bin", str(self.fake), *extra]
        env = dict(self.env, FAKE_CODEX_MODE=mode)
        return subprocess.run(command, env=env, text=True, capture_output=True, timeout=timeout)

    def assert_ok(self, result: subprocess.CompletedProcess) -> None:
        self.assertEqual(result.returncode, 0, result.stdout + "\n" + result.stderr)

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def status(self, round_no: int = 1) -> dict:
        return json.loads((self.report / f"round{round_no}-status.json").read_text())

    def report_json(self, round_no: int = 1) -> dict:
        return json.loads((self.report / f"codex-review-round{round_no}.json").read_text())

    def assert_no_final(self, round_no: int = 1) -> None:
        self.assertFalse((self.report / f"codex-review-round{round_no}.json").exists())
        self.assertFalse((self.report / f"codex-review-round{round_no}.md").exists())

    def test_prepare_only_preserves_source_and_never_invokes_model(self) -> None:
        source = self.text()
        before = digest(source)
        self.make_manifest([{"id": "MS", "role": "manuscript", "path": source.name}])
        result = self.run_cli("--prepare-only")
        self.assert_ok(result)
        self.assertEqual(self.calls(), [])
        self.assert_no_final()
        status = self.status()
        self.assertEqual(status["status"], "prepared")
        work = Path(status["work_dir"])
        if not work.is_absolute():
            work = self.report / work
        for filename in ("bundle.json", "preflight.json", "review-prompt.md"):
            self.assertTrue((work / filename).is_file(), filename)
        self.assertEqual(before, digest(source))

    def test_legacy_wrapper_accepts_paths_containing_spaces(self) -> None:
        source = self.text("a folder/Manuscript with spaces.txt")
        result = subprocess.run(["bash", str(SHELL), str(source), "1", str(self.report), "--prepare-only"],
                                env=self.env, text=True, capture_output=True, timeout=30)
        self.assert_ok(result)
        self.assertEqual(self.status()["status"], "prepared")
        self.assertEqual(self.calls(), [])

    def test_identical_basenames_keep_document_identity_and_content(self) -> None:
        first = self.text("manuscript/contents.txt", "MS UNIQUE PHRASE 0.617")
        second = self.text("response/contents.txt", "RESPONSE UNIQUE PHRASE 0.65")
        self.make_manifest([{"id": "MS", "role": "manuscript", "path": str(first)},
                            {"id": "RT", "role": "response", "path": str(second)}])
        self.assert_ok(self.run_cli("--prepare-only"))
        work = Path(self.status()["work_dir"])
        prepared = json.loads((work / "bundle.json").read_text())
        docs = {d["id"]: d for d in prepared["documents"]}
        self.assertNotEqual(docs["MS"]["text_path"], docs["RT"]["text_path"])
        self.assertIn("MS UNIQUE PHRASE", (work / docs["MS"]["text_path"]).read_text())
        self.assertIn("RESPONSE UNIQUE PHRASE", (work / docs["RT"]["text_path"]).read_text())

    def test_missing_input_rejected_before_codex(self) -> None:
        self.make_manifest([{"id": "MS", "role": "manuscript", "path": "missing.docx"}])
        self.assertNotEqual(self.run_cli().returncode, 0)
        self.assertEqual(self.calls(), [])
        self.assert_no_final()

    def test_duplicate_document_ids_rejected_before_codex(self) -> None:
        path = self.image()
        self.make_manifest([{"id": "SAME", "role": "figures", "path": str(path)},
                            {"id": "SAME", "role": "figures", "path": str(path)}])
        self.assertNotEqual(self.run_cli().returncode, 0)
        self.assertEqual(self.calls(), [])
        self.assert_no_final()

    def test_invalid_round_three_is_rejected_before_codex(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(round_no=3).returncode, 0)
        self.assertEqual(self.calls(), [])
        self.assert_no_final(3)

    def test_round_two_requires_previous_successful_review(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(round_no=2).returncode, 0)
        self.assertEqual(self.calls(), [])
        self.assert_no_final(2)

    def test_each_image_is_attached_once_in_bounded_visual_batches(self) -> None:
        self.figures(5)
        before = {p: digest(p) for p in (self.root / "figures").glob("*.png")}
        self.assert_ok(self.run_cli("--image-batch-size", "2"))
        visual = [call for call in self.calls() if call["phase"] == "visual"]
        self.assertEqual(len(visual), 3)
        attached = [img for call in visual for img in call["images"]]
        self.assertEqual(len(attached), 5)
        self.assertEqual(len(set(attached)), 5)
        self.assertTrue(all(0 < len(call["images"]) <= 2 for call in visual))
        for call in self.calls():
            args = call["argv"]
            self.assertEqual(args[args.index("--sandbox") + 1], "read-only")
            self.assertIn("--ephemeral", args)
            self.assertIn("--output-schema", args)
        self.assertEqual(self.status()["status"], "complete")
        self.assertEqual(self.report_json()["verdict"], "PASS")
        self.assertEqual(before, {p: digest(p) for p in before})

    def test_missing_asset_coverage_is_not_accepted(self) -> None:
        self.figures()
        result = self.run_cli(mode="missing-coverage")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_no_final()

    def test_unknown_asset_coverage_is_not_accepted(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(mode="unknown-asset").returncode, 0)
        self.assert_no_final()

    def test_duplicate_asset_coverage_is_not_accepted(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(mode="duplicate-coverage").returncode, 0)
        self.assert_no_final()

    def test_missing_document_coverage_is_not_accepted(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(mode="missing-documents").returncode, 0)
        self.assert_no_final()

    def test_unknown_document_coverage_is_not_accepted(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(mode="wrong-document").returncode, 0)
        self.assert_no_final()

    def test_unreadable_image_prevents_pass(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="unreadable"))
        self.assertEqual(self.report_json()["verdict"], "INCOMPLETE")

    def test_high_severity_finding_prevents_contradictory_pass(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="fake-pass-high"))
        self.assertEqual(self.report_json()["verdict"], "REVISE")
        self.assertTrue(any(f["severity"] == "high" for f in self.report_json()["findings"]))

    def test_final_pass_cannot_erase_unreadable_visual_batch(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="visual-unreadable-final-pass"))
        self.assertEqual(self.report_json()["verdict"], "INCOMPLETE")

    def test_final_pass_cannot_erase_high_visual_finding(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="visual-high-final-pass"))
        report = self.report_json()
        self.assertEqual(report["verdict"], "REVISE")
        self.assertTrue(any(f["severity"] == "high" for f in report["findings"]))

    def test_synthesis_cannot_downgrade_mandatory_finding_by_reusing_its_id(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="visual-high-final-downgrade"))
        report = self.report_json()
        self.assertEqual(report["verdict"], "REVISE")
        self.assertTrue(any(f["id"] == "V001-F-FAKE-HIGH" and f["severity"] == "high"
                            for f in report["findings"]))

    def test_model_pass_cannot_erase_deterministic_mismatch(self) -> None:
        self.mismatch()
        self.assert_ok(self.run_cli())
        report = self.report_json()
        self.assertEqual(report["verdict"], "REVISE")
        self.assertTrue(any(f["id"] == "CHECK-ratio" for f in report["findings"]))

    def test_model_cannot_downgrade_deterministic_mismatch_with_same_id(self) -> None:
        self.mismatch()
        self.assert_ok(self.run_cli(mode="preflight-downgrade"))
        report = self.report_json()
        self.assertEqual(report["verdict"], "REVISE")
        self.assertTrue(any(f["id"] == "CHECK-ratio" and f["severity"] == "high"
                            for f in report["findings"]))

    def test_empty_or_invalid_json_is_never_a_success(self) -> None:
        self.figures()
        for mode in ("invalid-json", "empty"):
            with self.subTest(mode=mode):
                self.assertNotEqual(self.run_cli(mode=mode).returncode, 0)
                self.assert_no_final()

    def test_transport_error_does_not_leave_success_report(self) -> None:
        self.figures()
        self.assertNotEqual(self.run_cli(mode="nonzero").returncode, 0)
        self.assert_no_final()
        self.assertNotEqual(self.status()["status"], "complete")

    def test_timeout_is_bounded_and_has_no_success_report(self) -> None:
        self.figures()
        start = time.monotonic()
        result = self.run_cli("--timeout", "1", mode="timeout", timeout=12)
        self.assertNotEqual(result.returncode, 0)
        self.assertLess(time.monotonic() - start, 10)
        self.assert_no_final()
        self.assertNotEqual(self.status()["status"], "complete")

    def test_round_two_rejects_unrelated_bundle(self) -> None:
        docs = self.figures()
        self.assert_ok(self.run_cli())
        old_calls = len(self.calls())
        self.make_manifest(docs, bundle_id="unrelated-bundle")
        self.assertNotEqual(self.run_cli(round_no=2).returncode, 0)
        self.assertEqual(len(self.calls()), old_calls)
        self.assert_no_final(2)

    def test_round_two_of_same_bundle_can_be_reviewed(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli())
        self.assert_ok(self.run_cli(round_no=2))
        self.assertEqual(self.report_json(2)["verdict"], "PASS")
        self.assertEqual(self.status(2)["status"], "complete")

    def test_round_two_rejects_changed_document_roles(self) -> None:
        docs = self.figures()
        self.assert_ok(self.run_cli())
        docs[0]["role"] = "supporting"
        self.make_manifest(docs)
        self.assertNotEqual(self.run_cli(round_no=2).returncode, 0)
        self.assert_no_final(2)

    def test_round_two_cannot_silently_omit_open_previous_finding(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="fake-pass-high"))
        result = self.run_cli(round_no=2)
        if result.returncode == 0:
            report = self.report_json(2)
            self.assertNotEqual(report["verdict"], "PASS")
            recorded = {f["id"] for f in report.get("findings", [])} | {f["id"] for f in report.get("previous_findings", [])}
            self.assertIn("F-FAKE-HIGH", recorded)
        else:
            self.assert_no_final(2)

    def test_round_two_cannot_mark_unchanged_cited_source_fixed(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="fake-pass-high"))
        self.assertEqual(self.report_json()["verdict"], "REVISE")
        self.assertNotEqual(self.run_cli(round_no=2, mode="previous-fixed").returncode, 0)
        self.assert_no_final(2)

    def test_round_two_rejects_forged_closure_evidence_after_source_change(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="fake-pass-high"))
        self.image("figures/Figure 1.png", color="yellow")
        self.assertNotEqual(self.run_cli(round_no=2, mode="previous-fixed-forged").returncode, 0)
        self.assert_no_final(2)

    def test_round_two_accepts_changed_cited_source_with_valid_closure_evidence(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli(mode="fake-pass-high"))
        source = self.root / "figures/Figure 1.png"
        prior_hash = digest(source)
        self.image("figures/Figure 1.png", color="yellow")
        self.assertNotEqual(digest(source), prior_hash)
        self.assert_ok(self.run_cli(round_no=2, mode="previous-fixed"))
        report = self.report_json(2)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(len(report["previous_findings"]), 1)
        closure = report["previous_findings"][0]
        self.assertEqual(closure["id"], "F-FAKE-HIGH")
        self.assertEqual(closure["status"], "fixed")
        self.assertEqual(closure["evidence"][0]["document_id"], "FIG1")
        self.assertTrue(closure["explanation"].strip())

    def test_round_two_unrelated_source_change_cannot_close_cited_source_finding(self) -> None:
        self.figures(2)
        self.assert_ok(self.run_cli(mode="fake-pass-high"))
        self.image("figures/Figure 2.png", color="yellow")
        self.assertNotEqual(self.run_cli(round_no=2, mode="previous-fixed").returncode, 0)
        self.assert_no_final(2)

    def test_completed_review_cannot_be_silently_overwritten(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli())
        evidence = {path: digest(path) for path in self.report.rglob("*") if path.is_file()}
        old_calls = self.calls()
        for extra in ((), ("--prepare-only",)):
            with self.subTest(extra=extra):
                self.assertEqual(self.run_cli(*extra, mode="nonzero").returncode, 2)
                self.assertEqual(evidence, {path: digest(path) for path in self.report.rglob("*") if path.is_file()})
                self.assertEqual(self.calls(), old_calls)
                self.assertEqual(self.status()["status"], "complete")
                self.assertTrue(self.status()["codex_reviewed"])

    def test_completed_evidence_survives_repeat_with_invalid_manifest(self) -> None:
        self.figures()
        self.assert_ok(self.run_cli())
        evidence = {path: digest(path) for path in self.report.rglob("*") if path.is_file()}
        self.manifest.write_text("{invalid JSON", encoding="utf-8")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("completed report already exists", result.stderr)
        self.assertEqual(evidence, {path: digest(path) for path in self.report.rglob("*") if path.is_file()})

    def test_skipped_docx_render_prevents_pass(self) -> None:
        from docx import Document

        source = self.root / "Manuscript.docx"
        doc = Document()
        doc.add_paragraph("Synthetic accepted-view manuscript fixture.")
        doc.save(source)
        self.make_manifest([{"id": "MS", "role": "manuscript", "path": source.name}])
        self.assert_ok(self.run_cli("--no-render"))
        self.assertEqual(self.report_json()["verdict"], "INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
