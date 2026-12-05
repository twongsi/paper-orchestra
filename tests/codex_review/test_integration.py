"""Real multi-format preparation with a deliberately fake Codex transport.

This exercises the shell entry point, Office/PDF rendering, cross-file checks,
image batches, persisted evidence and a second round. It does not test model
judgment. No original manuscript or service credentials are required.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from docx import Document
from docx.shared import Inches as DocxInches
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.util import Inches
from reportlab.pdfgen import canvas


REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / ".claude/skills/codex-review/scripts"
FAKE_SOURCE = Path(__file__).parent / "helpers/fake_codex.py"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(shutil.which("soffice"), "real Office rendering requires LibreOffice")
class MultiFormatIntegrationTests(unittest.TestCase):
    def test_real_preparation_and_cross_file_checks_through_two_rounds(self) -> None:
        self._exercise(journal=False)

    def test_energy_profile_with_all_formats_visuals_and_two_rounds(self) -> None:
        self._exercise(journal=True)

    def _exercise(self, journal: bool) -> None:
        with tempfile.TemporaryDirectory(prefix="review integration ") as temporary:
            root = Path(temporary)
            inputs = root / "inputs"
            inputs.mkdir()
            documents = []

            def include(name: str, role: str, document_id: str | None = None) -> Path:
                documents.append({"id": document_id or f"D{len(documents) + 1:02}",
                                  "role": role, "path": str(inputs / name),
                                  "version": "synthetic-v1"})
                return inputs / name

            image = Image.new("RGB", (480, 300), "white")
            ImageDraw.Draw(image).text((12, 12), "SYNTHETIC INTEGRATION FIXTURE", fill="black")
            for suffix in ("png", "jpg", "jpeg", "bmp", "webp"):
                image.save(include("plot." + suffix, "figures"))
            frames = [image, Image.new("RGB", image.size, "gray")]
            for suffix in ("tif", "tiff", "gif"):
                frames[0].save(include("plot." + suffix, "figures"), save_all=True,
                               append_images=frames[1:])

            rows = (("Condition", "Ratio"), ("Sample A", "0.617"))
            doc = Document()
            doc.add_heading("Synthetic Manuscript", 0)
            doc.add_paragraph("Synthetic H/C ratio = 0.617. No private data.")
            table = doc.add_table(rows=2, cols=2)
            for r, values in enumerate(rows):
                for c, value in enumerate(values):
                    table.cell(r, c).text = value
            doc.add_picture(str(inputs / "plot.png"), width=DocxInches(3))
            doc.add_paragraph("Figure 1. Synthetic diagram.")
            doc.save(include("Manuscript.docx", "manuscript", "MS"))

            slides = Presentation()
            slide = slides.slides.add_slide(slides.slide_layouts[6])
            slide.shapes.add_textbox(Inches(1), Inches(.2), Inches(4), Inches(.5)).text_frame.text = "Synthetic SI: H/C = 0.617"
            table = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(1)).table
            for r, values in enumerate(rows):
                for c, value in enumerate(values):
                    table.cell(r, c).text = value
            slide.shapes.add_picture(str(inputs / "plot.png"), Inches(1), Inches(2.5), width=Inches(3))
            slides.save(include("Supplement.pptx", "si", "SI"))

            pdf = canvas.Canvas(str(include("submission.pdf", "manuscript", "PDF")))
            for text in ("Synthetic final paper: H/C = 0.617", "Synthetic reviewer response: H/C = 0.617"):
                pdf.drawString(72, 750, text)
                pdf.showPage()
            pdf.save()
            include("tables.csv", "tables", "CSV").write_text("Condition,Ratio\nSample A,0.617\n", encoding="utf-8")
            include("tables.tsv", "tables", "TSV").write_text("Condition\tRatio\nSample A\t0.617\n", encoding="utf-8")
            for suffix in ("txt", "md", "tex", "qmd", "json", "yaml", "yml"):
                include("response." + suffix, "response").write_text("Synthetic response: H/C = 0.617\n", encoding="utf-8")

            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema_version": 1, "bundle_id": "synthetic-multiformat-integration",
                "documents": documents,
                "checks": [{"id": "all-tables", "type": "table_equality",
                            "tables": [{"document": name, "table": 1} for name in ("MS", "SI", "CSV", "TSV")]}],
            }), encoding="utf-8")
            sources_before = {p: digest(p) for p in inputs.iterdir()}
            fake = root / "fake codex"
            shutil.copyfile(FAKE_SOURCE, fake)
            fake.chmod(0o755)
            report = root / "reports"
            calls_path = root / "fake-calls.jsonl"
            env = dict(os.environ, FAKE_CODEX_LOG=str(calls_path), FAKE_CODEX_MODE="ok")
            command = ["bash", str(SCRIPTS / "codex_review.sh"), "--manifest", str(manifest),
                       "--report-dir", str(report), "--codex-bin", str(fake), "--image-batch-size", "3"]
            if journal:
                command += ["--journal-profile", "energy-technology"]

            for round_number in (1, 2):
                with self.subTest(round=round_number):
                    calls_before = len(calls_path.read_text().splitlines()) if calls_path.exists() else 0
                    result = subprocess.run(command + ["--round", str(round_number)], env=env,
                                            text=True, capture_output=True, timeout=90)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    status = json.loads((report / f"round{round_number}-status.json").read_text())
                    bundle = json.loads((Path(status["work_dir"]) / "bundle.json").read_text())
                    final = json.loads((report / f"codex-review-round{round_number}.json").read_text())
                    self.assertEqual(status["status"], "complete")
                    self.assertEqual(final["verdict"], "INCOMPLETE" if journal else "PASS")
                    if journal:
                        self.assertEqual(len(final["journal_assessment"]), 17)
                        self.assertFalse(final["journal_audit"]["submission_ready"])
                        self.assertEqual(final["journal_profile"]["id"], "energy-technology")
                        self.assertTrue((report / f"journal-author-report-round{round_number}.md").is_file())
                        self.assertTrue((report / f"journal-editor-note-round{round_number}.md").is_file())
                    self.assertEqual(len(bundle["documents"]), 20)
                    self.assertEqual(len(bundle["assets"]), 17)
                    self.assertEqual(bundle["gaps"], [])
                    self.assertEqual(final["deterministic_checks"][0]["status"], "PASS")
                    office_pdf = [d for d in bundle["documents"] if d["id"] in {"MS", "SI", "PDF"}]
                    self.assertTrue(all(d["render"]["status"] == "rendered" for d in office_pdf))
                    self.assertEqual(sum(d["render"]["pages_rendered"] for d in office_pdf), 4)
                    calls = [json.loads(line) for line in calls_path.read_text().splitlines()[calls_before:]]
                    self.assertEqual(len(calls), 7)
                    attached = [asset for call in calls if call["phase"] == "visual" for asset in call["asset_ids"]]
                    self.assertCountEqual(attached, [asset["id"] for asset in bundle["assets"]])
                    self.assertEqual(len(set(attached)), len(attached))
                    self.assertEqual(sources_before, {p: digest(p) for p in inputs.iterdir()})

            evidence_before = {p: digest(p) for p in report.rglob("*") if p.is_file()}
            repeated = subprocess.run(command + ["--round", "1"], env=env, text=True,
                                      capture_output=True, timeout=30)
            self.assertEqual(repeated.returncode, 2)
            self.assertEqual(evidence_before, {p: digest(p) for p in report.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
