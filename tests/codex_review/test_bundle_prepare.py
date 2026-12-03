"""Evidence preparation tests: real input formats, no Codex/network dependency."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

SCRIPT = Path(__file__).resolve().parents[2] / ".claude/skills/codex-review/scripts/bundle_prepare.py"
SPEC = importlib.util.spec_from_file_location("bundle_prepare_under_test", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)
CHECK_SPEC = importlib.util.spec_from_file_location("review_checks_under_test", SCRIPT.with_name("review_checks.py"))
checks = importlib.util.module_from_spec(CHECK_SPEC)
CHECK_SPEC.loader.exec_module(checks)


def make_manifest(*documents):
    return {"schema_version": 1, "bundle_id": "unit-evidence", "documents": list(documents)}


def source(doc_id, path, role="manuscript", **extras):
    return {"id": doc_id, "role": role, "path": str(path), **extras}


def rewrite_docx(path, transform):
    from lxml import etree
    with zipfile.ZipFile(path) as archive:
        records = {name: archive.read(name) for name in archive.namelist()}
    root = etree.fromstring(records["word/document.xml"])
    transform(root)
    records["word/document.xml"] = etree.tostring(root, encoding="UTF-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in records.items():
            archive.writestr(name, data)


class BundlePreparationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="review-test-")
        self.root = Path(self.temporary.name)
        self.out = self.root / "evidence"

    def tearDown(self):
        self.temporary.cleanup()

    def prepare(self, manifest, render=False):
        return module.prepare_bundle(manifest, self.root, self.out, render=render)

    def docx(self, name="input.docx"):
        from docx import Document
        doc = Document()
        doc.add_paragraph("Retained paragraph")
        doc.add_paragraph("Old claim 0.65")
        doc.add_paragraph("New claim 0.617")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Condition"
        table.cell(0, 1).text = "H/C"
        table.cell(1, 0).text = "Longan 500 C"
        table.cell(1, 1).text = "0.617"
        doc.sections[0].header.paragraphs[0].text = "Header evidence"
        path = self.root / name
        doc.save(path)
        return path

    def test_accepted_text_excludes_deleted_and_includes_inserted(self):
        from lxml import etree
        path = self.docx()

        def revisions(root):
            paras = root.find("w:body", module.NS).findall("w:p", module.NS)
            for index, kind in [(1, "del"), (2, "ins")]:
                paragraph = paras[index]
                wrapper = etree.Element(module.W + kind)
                for run in list(paragraph):
                    wrapper.append(run)
                paragraph.append(wrapper)
        rewrite_docx(path, revisions)
        before = module.sha256(path)
        bundle = self.prepare(make_manifest(source("MS", path)))
        doc = bundle["documents"][0]
        texts = [b["text"] for b in doc["blocks"]]
        self.assertNotIn("Old claim 0.65", texts)
        self.assertIn("New claim 0.617", texts)
        self.assertIn("Header evidence", texts)
        self.assertEqual(doc["tracked_changes"], {"del": 1, "ins": 1})
        self.assertEqual(module.sha256(path), before)
        self.assertTrue(doc["accepted_view_complete"])
        value = next(b for b in doc["blocks"] if b["locator"] == "T001:R002:C002")
        self.assertEqual(value["text"], "0.617")
        self.assertTrue(any(g["id"] == "MS:pages-not-rendered" for g in bundle["gaps"]))

    def test_deleted_drawing_excluded_even_if_its_media_is_in_zip(self):
        from docx import Document
        from PIL import Image
        from lxml import etree
        for color in ["red", "blue"]:
            Image.new("RGB", (24, 24), color).save(self.root / (color + ".png"))
        doc = Document()
        doc.add_picture(str(self.root / "red.png"))
        doc.add_paragraph("Figure 1. Removed image")
        doc.add_picture(str(self.root / "blue.png"))
        doc.add_paragraph("Figure 2. Current image")
        path = self.root / "figures.docx"
        doc.save(path)

        def delete_first(root):
            p = root.find("w:body/w:p", module.NS)
            wrapper = etree.Element(module.W + "del")
            for run in list(p):
                wrapper.append(run)
            p.append(wrapper)
        rewrite_docx(path, delete_first)
        bundle = self.prepare(make_manifest(source("MS", path)))
        figures = [a for a in bundle["assets"] if a["kind"] == "figure"]
        self.assertEqual(len(figures), 1)
        self.assertEqual(figures[0]["source_part"], "word/media/image2.png")
        self.assertEqual(figures[0]["source_sha256"], module.sha256(self.root / "blue.png"))
        self.assertEqual(figures[0]["locator"], "P003")
        self.assertEqual(figures[0]["caption_locator"], "P004")
        self.assertEqual(figures[0]["caption"], "Figure 2. Current image")

    def test_move_from_and_move_to_have_accepted_semantics(self):
        from lxml import etree
        path = self.docx()

        def revisions(root):
            paras = root.find("w:body", module.NS).findall("w:p", module.NS)
            for index, kind in [(1, "moveFrom"), (2, "moveTo")]:
                wrapper = etree.Element(module.W + kind)
                for run in list(paras[index]):
                    wrapper.append(run)
                paras[index].append(wrapper)
        rewrite_docx(path, revisions)
        bundle = self.prepare(make_manifest(source("MS", path)))
        text = (self.out / bundle["documents"][0]["text_path"]).read_text()
        self.assertNotIn("Old claim 0.65", text)
        self.assertIn("New claim 0.617", text)

    def test_unsupported_revision_is_an_explicit_gap(self):
        from lxml import etree
        path = self.docx()

        def unsupported(root):
            p = root.find("w:body/w:p", module.NS)
            ppr = etree.SubElement(p, module.W + "pPr")
            rpr = etree.SubElement(ppr, module.W + "rPr")
            etree.SubElement(rpr, module.W + "del")
        rewrite_docx(path, unsupported)
        bundle = self.prepare(make_manifest(source("MS", path)))
        self.assertFalse(bundle["documents"][0]["accepted_view_complete"])
        self.assertTrue(any("paragraph-mark-revision" in g["reason"] for g in bundle["gaps"]))

    def test_equal_basenames_in_different_roles_do_not_overwrite(self):
        for directory, text in [("one", "Manuscript value 0.617"), ("two", "Response value 0.65")]:
            (self.root / directory).mkdir()
            (self.root / directory / "same.md").write_text(text)
        bundle = self.prepare(make_manifest(source("MS", "one/same.md"), source("RT", "two/same.md", "response")))
        paths = [d["text_path"] for d in bundle["documents"]]
        self.assertEqual(len(set(paths)), 2)
        self.assertIn("0.617", (self.out / paths[0]).read_text())
        self.assertIn("0.65", (self.out / paths[1]).read_text())

    def test_duplicate_ids_rejected_before_writing(self):
        (self.root / "x.md").write_text("Evidence")
        with self.assertRaisesRegex(module.PreparationError, "Duplicate"):
            self.prepare(make_manifest(source("MS", "x.md"), source("ms", "x.md")))
        self.assertFalse(self.out.exists())

    def test_missing_file_rejected_before_writing(self):
        with self.assertRaisesRegex(module.PreparationError, "not found"):
            self.prepare(make_manifest(source("MS", "missing.docx")))
        self.assertFalse(self.out.exists())

    def test_stale_output_is_not_reused(self):
        (self.root / "x.md").write_text("Evidence")
        self.out.mkdir()
        (self.out / "bundle.json").write_text("old result")
        with self.assertRaisesRegex(module.PreparationError, "empty"):
            self.prepare(make_manifest(source("MS", "x.md")))
        self.assertEqual((self.out / "bundle.json").read_text(), "old result")

    def test_real_pdf_renders_every_page_and_keeps_page_text(self):
        from reportlab.pdfgen.canvas import Canvas
        path = self.root / "source.pdf"
        canvas = Canvas(str(path))
        canvas.drawString(72, 720, "Page one value 0.617")
        canvas.showPage()
        canvas.drawString(72, 720, "Page two value 0.65")
        canvas.save()
        bundle = self.prepare(make_manifest(source("MS", path)), render=True)
        doc = bundle["documents"][0]
        self.assertEqual(doc["render"]["page_count"], 2)
        self.assertEqual(doc["render"]["pages_rendered"], 2)
        self.assertEqual(len(bundle["assets"]), 2)
        self.assertEqual(bundle["gaps"], [])
        self.assertIn("0.617", doc["blocks"][0]["text"])
        for asset in bundle["assets"]:
            self.assertTrue((self.out / asset["path"]).is_file())
            self.assertEqual(module.sha256(self.out / asset["path"]), asset["sha256"])

    @unittest.skipUnless(shutil.which("soffice") or shutil.which("libreoffice"), "LibreOffice not installed")
    def test_real_docx_renders_accepted_view(self):
        from lxml import etree
        path = self.docx()

        def delete_old(root):
            p = root.find("w:body", module.NS).findall("w:p", module.NS)[1]
            wrapper = etree.Element(module.W + "del")
            for run in list(p):
                wrapper.append(run)
            p.append(wrapper)
        rewrite_docx(path, delete_old)
        bundle = self.prepare(make_manifest(source("MS", path)), render=True)
        doc = bundle["documents"][0]
        self.assertEqual(doc["render"]["status"], "rendered", bundle["gaps"])
        self.assertGreater(doc["render"]["pages_rendered"], 0)
        rendered = (self.out / "001-MS/rendered-text.txt").read_text()
        self.assertIn("New claim 0.617", rendered)
        self.assertNotIn("Old claim 0.65", rendered)
        self.assertFalse(doc["render"]["pagination_certified"])
        self.assertFalse(any(g["id"] == "MS:render-text-drift" for g in bundle["gaps"]))

    def test_missing_office_renderer_is_reported_not_silently_passed(self):
        path = self.docx()
        with mock.patch.object(module.shutil, "which", return_value=None):
            bundle = self.prepare(make_manifest(source("MS", path)), render=True)
        self.assertEqual(bundle["documents"][0]["render"]["status"], "unavailable")
        self.assertTrue(any(g["id"] == "MS:renderer-unavailable" for g in bundle["gaps"]))

    def test_renderer_timeout_produces_explicit_gap(self):
        path = self.docx()
        with mock.patch.object(module.shutil, "which", return_value="soffice"), \
             mock.patch.object(module.subprocess, "run", side_effect=module.subprocess.TimeoutExpired("soffice", 120)):
            bundle = self.prepare(make_manifest(source("MS", path)), render=True)
        self.assertEqual(bundle["documents"][0]["render"]["status"], "failed")
        self.assertTrue(any(g["id"] == "MS:render-failed" for g in bundle["gaps"]))

    def test_deleted_table_row_is_removed_from_accepted_view(self):
        from lxml import etree
        path = self.docx()

        def deleted_row(root):
            row = root.findall("w:body/w:tbl/w:tr", module.NS)[1]
            props = etree.SubElement(row, module.W + "trPr")
            etree.SubElement(props, module.W + "del")
        rewrite_docx(path, deleted_row)
        bundle = self.prepare(make_manifest(source("MS", path)))
        cells = [b for b in bundle["documents"][0]["blocks"] if b["kind"] == "table_cell"]
        self.assertEqual(len(cells), 2)
        self.assertFalse(any(b["text"] == "0.617" for b in cells))

    def test_content_controls_preserve_table_rows_cells_and_paragraphs(self):
        from lxml import etree
        path = self.docx()

        def content_controls(root):
            table = root.find("w:body/w:tbl", module.NS)
            row = table.findall("w:tr", module.NS)[1]
            cell = row.findall("w:tc", module.NS)[1]
            paragraph = cell.find("w:p", module.NS)
            # Valid content controls can occur independently at all three levels.
            for element in (row, cell, paragraph):
                parent = element.getparent()
                position = parent.index(element)
                parent.remove(element)
                control = etree.Element(module.W + "sdt")
                content = etree.SubElement(control, module.W + "sdtContent")
                content.append(element)
                parent.insert(position, control)

        rewrite_docx(path, content_controls)
        before = module.sha256(path)
        bundle = self.prepare(make_manifest(source("MS", path)))
        cells = [b for b in bundle["documents"][0]["blocks"] if b["kind"] == "table_cell"]
        self.assertEqual([(b["locator"], b["text"]) for b in cells], [
            ("T001:R001:C001", "Condition"), ("T001:R001:C002", "H/C"),
            ("T001:R002:C001", "Longan 500 C"), ("T001:R002:C002", "0.617")])
        self.assertEqual(module.sha256(path), before)

    def test_malformed_office_xml_records_failed_preparation_without_traceback(self):
        path = self.root / "malformed.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", "<broken")
        self.assert_malformed_office_failure(path)

    def test_malformed_pptx_slide_xml_records_failed_preparation_without_traceback(self):
        from pptx import Presentation
        path = self.root / "malformed.pptx"
        presentation = Presentation()
        presentation.slides.add_slide(presentation.slide_layouts[6])
        presentation.save(path)
        with zipfile.ZipFile(path) as archive:
            records = {name: archive.read(name) for name in archive.namelist()}
        records["ppt/slides/slide1.xml"] = b"<broken"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in records.items():
                archive.writestr(name, data)
        self.assert_malformed_office_failure(path)

    def assert_malformed_office_failure(self, path):
        before = module.sha256(path)
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps(make_manifest(source("MS", path))), encoding="utf-8")
        report = self.root / "report"
        result = subprocess.run([
            sys.executable, str(SCRIPT.with_name("codex_review.py")),
            "--manifest", str(manifest), "--round", "1", "--report-dir", str(report),
            "--prepare-only"], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Invalid Office XML", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        status = json.loads((report / "round1-status.json").read_text())
        self.assertEqual(status["status"], "failed")
        self.assertFalse(status["codex_reviewed"])
        self.assertIn("Invalid Office XML", status["error"])
        self.assertFalse((report / "codex-review-round1.json").exists())
        self.assertEqual(module.sha256(path), before)

    def test_offline_render_copy_disables_external_relationships(self):
        from lxml import etree
        path = self.docx()
        with zipfile.ZipFile(path) as archive:
            records = {name: archive.read(name) for name in archive.namelist()}
        rel_path = "word/_rels/document.xml.rels"
        root = etree.fromstring(records[rel_path])
        etree.SubElement(root, "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship",
                         Id="rIdTest", Target="https://example.com/remote.png", TargetMode="External",
                         Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image")
        records[rel_path] = etree.tostring(root)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in records.items():
                archive.writestr(name, data)
        original_sha = module.sha256(path)
        bundle = self.prepare(make_manifest(source("MS", path)))
        doc = bundle["documents"][0]
        self.assertEqual(doc["external_relationships_disabled_for_render"], 1)
        with zipfile.ZipFile(self.out / doc["prepared_source_path"]) as archive:
            copied = etree.fromstring(archive.read(rel_path))
        self.assertFalse(any(n.get("TargetMode") == "External" for n in copied))
        self.assertEqual(module.sha256(path), original_sha)

    def test_page_limit_explicitly_reports_unrendered_pages(self):
        from reportlab.pdfgen.canvas import Canvas
        path = self.root / "pages.pdf"
        canvas = Canvas(str(path))
        for i in range(2):
            canvas.drawString(72, 720, f"Page {i+1}")
            canvas.showPage()
        canvas.save()
        with mock.patch.object(module, "MAX_PAGES", 1):
            bundle = self.prepare(make_manifest(source("MS", path)), render=True)
        self.assertEqual(bundle["documents"][0]["render"]["status"], "partial")
        self.assertTrue(any(g["id"] == "MS:page-limit" for g in bundle["gaps"]))
        self.assertEqual(len(bundle["documents"][0]["blocks"]), 2)

    def test_csv_has_cell_locators_and_preserves_quoted_newlines(self):
        path = self.root / "table.csv"
        path.write_text('condition,value\n"longan\n500 C",0.617\n')
        bundle = self.prepare(make_manifest(source("T", path, "tables")))
        blocks = bundle["documents"][0]["blocks"]
        self.assertEqual(blocks[2]["text"], "longan\n500 C")
        self.assertEqual(blocks[3]["locator"], "T001:R002:C002")

    def pptx_table_pair(self, csv_value="0.617"):
        """Two slide tables ensure the selected second table is unambiguous."""
        from pptx import Presentation
        from pptx.util import Inches
        presentation = Presentation()
        for value in ("0.111", "0.617"):
            slide = presentation.slides.add_slide(presentation.slide_layouts[6])
            table = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(1)).table
            for row, values in enumerate((("Condition", "Ratio"), ("Sample A", value))):
                for column, text in enumerate(values):
                    table.cell(row, column).text = text
        path = self.root / "tables.pptx"
        presentation.save(path)
        csv = self.root / "table.csv"
        csv.write_text("Condition,Ratio\nSample A," + csv_value + "\n", encoding="utf-8")
        bundle = self.prepare(make_manifest(source("SLIDES", path, "tables"), source("CSV", csv, "tables")))
        rule = {"id": "slide-table", "type": "table_equality", "tables": [
            {"document": "SLIDES", "table": 2}, {"document": "CSV", "table": 1}]}
        return bundle, checks.run_checks(bundle, [rule])

    def test_pptx_table_matches_csv_using_table_number_across_slides(self):
        bundle, result = self.pptx_table_pair()
        self.assertEqual(result["checks"][0]["status"], "PASS", result)
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["findings"], [])
        cells = [b for b in bundle["documents"][0]["blocks"] if b["kind"] == "table_cell"]
        self.assertEqual({b["table"] for b in cells}, {1, 2})
        self.assertEqual(next(b["text"] for b in cells if b["locator"] == "SLIDE002:SHAPE001:R002:C002"), "0.617")

    def test_pptx_csv_table_difference_cites_actual_slide_cell(self):
        bundle, result = self.pptx_table_pair(csv_value="0.65")
        self.assertEqual(result["checks"][0]["status"], "FAIL", result)
        self.assertEqual(result["gaps"], [])
        self.assertEqual(len(result["findings"]), 1)
        evidence = result["findings"][0]["evidence"]
        self.assertEqual(evidence, [
            {"document_id": "SLIDES", "locator": "SLIDE002:SHAPE001:R002:C002", "asset_id": None, "quote": "0.617"},
            {"document_id": "CSV", "locator": "T001:R002:C002", "asset_id": None, "quote": "0.65"}])

    def test_svg_external_content_is_not_executed(self):
        path = self.root / "plot.svg"
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>fetch("https://example.com")</script></svg>')
        bundle = self.prepare(make_manifest(source("FIG", path, "figures")))
        self.assertEqual(bundle["assets"], [])
        self.assertTrue(any(g["id"] == "FIG:svg-raster-required" for g in bundle["gaps"]))

    def test_xml_entities_are_rejected(self):
        with self.assertRaisesRegex(module.PreparationError, "DTD/entity"):
            module._xml(b'<!DOCTYPE x [<!ENTITY ext SYSTEM "file:///etc/passwd">]><x>&ext;</x>')

    def test_nonstring_document_id_rejected_cleanly(self):
        (self.root / "x.md").write_text("Evidence")
        with self.assertRaisesRegex(module.PreparationError, "identifier"):
            self.prepare(make_manifest(source(123, "x.md")))

    def test_bundle_manifest_is_json_serializable(self):
        (self.root / "x.md").write_text("Evidence")
        bundle = self.prepare(make_manifest(source("MS", "x.md")))
        self.assertEqual(json.loads((self.out / "bundle.json").read_text()), bundle)


if __name__ == "__main__":
    unittest.main()
