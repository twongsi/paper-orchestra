"""Bounded R26 regressions; deterministic results are not a Codex review.

The committed JSON records evidence verified against original R26 documents.
The miniature documents/images created here are reconstructed fixtures, never
the submitted manuscripts. Optional originals are read only when the explicit
R26_SOURCE_ROOT environment variable points to the user's existing local bundle.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / ".claude" / "skills" / "codex-review" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from review_checks import run_checks  # noqa: E402
from bundle_prepare import prepare_bundle  # noqa: E402


FIXTURES = Path(__file__).parent / "fixtures" / "r26"
CASES = json.loads((FIXTURES / "cases.json").read_text(encoding="utf-8"))
PROVENANCE = json.loads((FIXTURES / "provenance.json").read_text(encoding="utf-8"))


def cell(table, row, column, text):
    return {"kind": "table_cell", "table": table, "row": row, "column": column,
            "locator": f"T{table:03}:R{row:03}:C{column:03}", "text": str(text)}


def paragraph(locator, text):
    return {"kind": "paragraph", "locator": locator, "text": str(text)}


def document(identifier, blocks, role="tables"):
    return {"id": identifier, "role": role, "blocks": blocks}


def observation(identifier, locator, basis="dry", unit="wt%", **extra):
    return {"document": identifier, "locator": locator, "basis": basis,
            "unit": unit, **extra}


def reconstructed_numeric_bundle(corrected=False):
    """Small explicit extracted blocks: no whole-document numeric matching."""
    response, tables, si = [], [], []
    rules = []
    for index, pair in enumerate(CASES["hc_pairs"], 1):
        value = pair["corrected_response"] if corrected else pair["response"]
        response.append(paragraph(f"P{index:03}", f"{pair['sample']} combustion H/Corg = {value}"))
        tables.append(cell(3, index + 1, 4, pair["table"]))
        rules.append({
            "id": pair["case"], "type": "numeric_consistency",
            "observations": [
                observation("response", f"P{index:03}", pair["basis"], pair["unit"],
                            pattern=r"H/Corg = (?P<value>\d+\.\d+)"),
                observation("tables", tables[-1]["locator"], pair["basis"], pair["unit"]),
            ],
        })
    for index, pair in enumerate(CASES["ash_pairs"], 1):
        main_cell = cell(2, index + 1, 3, pair["main"])
        si_cell = cell(11, index + 1, 8, pair["main"] if corrected else pair["si"])
        tables.append(main_cell)
        si.append(si_cell)
        rules.append({
            "id": f"R26-ASH-{index}", "type": "numeric_consistency",
            "description": f"Display precision reconciliation: {pair['sample']}",
            "observations": [observation("tables", main_cell["locator"]),
                             observation("si", si_cell["locator"])],
        })
    raw = CASES["raw_rice_husk"]
    terms = []
    for index, name in enumerate(("VM", "Ash", "FC"), 1):
        value = raw["corrected_FC"] if corrected and name == "FC" else raw[name]
        block = paragraph(f"RAW-{name}", value)
        tables.append(block)
        terms.append(observation("tables", block["locator"]))
    rules.append({"id": "R26-RH-RAW-CLOSURE", "type": "sum", "terms": terms,
                  "expected": raw["target"], "absolute_tolerance": raw["rounding_bound"]})
    rep = CASES["replication"]
    for key, value in rep.items():
        if corrected and key == "displayed_n_per_condition":
            value = rep["replicates_per_condition"]
        si.append(paragraph("N-" + key, value))
    rules.extend([
        {"id": "R26-S12-N", "type": "numeric_consistency", "observations": [
            observation("si", "N-displayed_n_per_condition", "per condition", "count"),
            observation("si", "N-replicates_per_condition", "per condition", "count")
        ]},
        {"id": "R26-S12-TOTAL-NEGATIVE-CONTROL", "type": "product", "factors": [
            observation("si", "N-" + name, "design factor", "count")
            for name in ("feedstocks", "temperatures", "holding_times", "replicates_per_condition")
        ], "total": observation("si", "N-total_runs", "total runs", "count")},
    ])
    return {"fixture_kind": CASES["fixture_kind"], "documents": [
        document("response", response, "response"), document("tables", tables),
        document("si", si, "si")
    ]}, rules


class R26DeterministicRegressions(unittest.TestCase):
    def test_hc_discrepancies_are_detected_with_source_evidence(self):
        bundle, rules = reconstructed_numeric_bundle()
        result = run_checks(bundle, rules[:2])
        self.assertEqual([item["status"] for item in result["checks"]], ["FAIL", "FAIL"])
        self.assertEqual(len(result["findings"]), 2)
        self.assertEqual(result["gaps"], [])
        for finding in result["findings"]:
            self.assertEqual({e["document_id"] for e in finding["evidence"]}, {"response", "tables"})
            self.assertTrue(all(e["locator"] and e["quote"] for e in finding["evidence"]))

    def test_corrected_hc_rounded_values_are_accepted(self):
        bundle, rules = reconstructed_numeric_bundle(corrected=True)
        result = run_checks(bundle, rules[:2])
        self.assertEqual([item["status"] for item in result["checks"]], ["PASS", "PASS"])
        self.assertEqual(result["findings"], [])

    def test_exactly_seven_same_precision_ash_discrepancies(self):
        bundle, rules = reconstructed_numeric_bundle()
        selected = [r for r in rules if r["id"].startswith("R26-ASH-")]
        result = run_checks(bundle, selected)
        self.assertEqual(len(selected), 7)
        self.assertEqual(len(result["findings"]), 7)
        self.assertTrue(all(item["status"] == "FAIL" for item in result["checks"]))
        self.assertEqual(result["gaps"], [])

    def test_harmonized_ash_values_are_a_negative_control(self):
        bundle, rules = reconstructed_numeric_bundle(corrected=True)
        result = run_checks(bundle, [r for r in rules if r["id"].startswith("R26-ASH-")])
        self.assertEqual(len(result["checks"]), 7)
        self.assertTrue(all(item["status"] == "PASS" for item in result["checks"]))

    def test_raw_rice_husk_closure_exceeds_rounding_bound(self):
        bundle, rules = reconstructed_numeric_bundle()
        result = run_checks(bundle, [r for r in rules if r["id"] == "R26-RH-RAW-CLOSURE"])
        check = result["checks"][0]
        self.assertEqual(check["status"], "FAIL")
        self.assertIn("99.97", check["detail"])
        self.assertIn("0.015", check["detail"])

    def test_closure_within_rounding_bound_is_not_a_failure(self):
        bundle, rules = reconstructed_numeric_bundle()
        tables = next(d for d in bundle["documents"] if d["id"] == "tables")
        next(b for b in tables["blocks"] if b["locator"] == "RAW-FC")["text"] = "18.59"
        result = run_checks(bundle, [r for r in rules if r["id"] == "R26-RH-RAW-CLOSURE"])
        self.assertEqual(result["checks"][0]["status"], "PASS")
        self.assertIn("99.99", result["checks"][0]["detail"])

    def test_per_condition_n_fails_but_total_runs_are_correct(self):
        bundle, rules = reconstructed_numeric_bundle()
        result = run_checks(bundle, [r for r in rules if r["id"].startswith("R26-S12-")])
        statuses = {item["id"]: item["status"] for item in result["checks"]}
        self.assertEqual(statuses, {"R26-S12-N": "FAIL", "R26-S12-TOTAL-NEGATIVE-CONTROL": "PASS"})

    def test_all_corrected_synthetic_controls_pass(self):
        bundle, rules = reconstructed_numeric_bundle(corrected=True)
        result = run_checks(bundle, rules)
        self.assertTrue(result["checks"])
        self.assertTrue(all(item["status"] == "PASS" for item in result["checks"]))
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["findings"], [])

    def test_different_analytical_bases_are_unverified_even_when_values_match(self):
        bundle, rules = reconstructed_numeric_bundle(corrected=True)
        rule = copy.deepcopy(rules[0])
        rule["observations"][0]["basis"] = "elemental"
        result = run_checks(bundle, [rule])
        self.assertEqual(result["checks"][0]["status"], "UNVERIFIED")
        self.assertEqual(len(result["gaps"]), 1)
        self.assertEqual(result["findings"], [])
        self.assertIn("basis differs", result["checks"][0]["detail"])

    def test_multiple_unrelated_numbers_do_not_become_a_successful_comparison(self):
        bundle, rules = reconstructed_numeric_bundle()
        response = next(d for d in bundle["documents"] if d["id"] == "response")
        response["blocks"][0]["text"] = CASES["response_excerpt"]
        rule = copy.deepcopy(rules[0])
        rule["observations"][0].pop("pattern")
        result = run_checks(bundle, [rule])
        self.assertEqual(result["checks"][0]["status"], "UNVERIFIED")
        self.assertIn("expected exactly one", result["checks"][0]["detail"])
        self.assertEqual(result["findings"], [])

    def test_ambiguous_source_selector_is_unverified(self):
        bundle, rules = reconstructed_numeric_bundle()
        rule = copy.deepcopy(rules[0])
        rule["observations"][0].pop("locator")
        rule["observations"][0]["contains"] = "combustion"
        result = run_checks(bundle, [rule])
        self.assertEqual(result["checks"][0]["status"], "UNVERIFIED")
        self.assertIn("2 blocks", result["checks"][0]["detail"])

    def test_no_unrequested_global_number_matching(self):
        bundle, _ = reconstructed_numeric_bundle()
        result = run_checks(bundle, [])
        self.assertEqual(result["checks"], [])
        self.assertEqual(result["findings"], [])

    def test_minimal_table_equality_and_mutation_control(self):
        cells = [cell(1, r, c, value) for r, row in enumerate(
            [["Sample", "H/Corg"], ["Longan seed — 500", "0.617"], ["Corn cob — 700", "0.254"]], 1)
                 for c, value in enumerate(row, 1)]
        bundle = {"documents": [document("ms", copy.deepcopy(cells), "manuscript"),
                                document("tables", copy.deepcopy(cells))]}
        rule = {"id": "R26-MINIMAL-TABLE-CONTROL", "type": "table_equality",
                "tables": [{"document": "ms", "table": 1}, {"document": "tables", "table": 1}]}
        self.assertEqual(run_checks(bundle, [rule])["checks"][0]["status"], "PASS")
        bundle["documents"][1]["blocks"][-1]["text"] = "0.28"
        self.assertEqual(run_checks(bundle, [rule])["checks"][0]["status"], "FAIL")

    def test_fixture_provenance_never_implies_a_live_visual_review(self):
        self.assertTrue(PROVENANCE["fixtures_are_not_originals"])
        self.assertIn("reconstructed", CASES["fixture_kind"])
        self.assertGreaterEqual(len(PROVENANCE["test_scope"]["live_codex_required"]), 3)
        self.assertFalse(CASES["singh_mapping"]["primary_source_numerical_mapping_verified"])
        self.assertIsNone(CASES["visual_labels"]["approved_replacement_key"])
        for source in PROVENANCE["sources"].values():
            self.assertNotIn("path", source)
            self.assertEqual(len(source["sha256"]), 64)


def make_reconstructed_documents(folder):
    """Create disposable DOCX/PNG examples, explicitly labeled as reconstructions."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches
    from PIL import Image, ImageDraw

    title = "RECONSTRUCTED R26 REGRESSION FIXTURE - NOT AN ORIGINAL MANUSCRIPT"
    pictures = {}
    for name, color in (("current", "navy"), ("deleted", "red")):
        path = folder / (name + "-figure.png")
        picture = Image.new("RGB", (800, 400), "white")
        draw = ImageDraw.Draw(picture)
        draw.text((16, 12), "Reconstructed test image: " + name, fill="black")
        draw.text((16, 35), "Packaging test only; does not certify graph interpretation", fill="black")
        for index, value in enumerate((274, 259, 300, 268, 353)):
            x = 70 + index * 140
            draw.rectangle((x, 380 - int(value * 0.75), x + 65, 380), fill=color)
        picture.save(path)
        pictures[name] = path

    manuscript = Document()
    manuscript.add_paragraph(title)
    paragraph = manuscript.add_paragraph("Accepted-view test: ")
    for kind, value in (("del", "DELETED_OLD_VALUE_9.99"), ("ins", "CURRENT_VALUE_0.617")):
        wrapper = OxmlElement("w:" + kind)
        wrapper.set(qn("w:id"), "1" if kind == "del" else "2")
        run = OxmlElement("w:r")
        text_node = OxmlElement("w:delText" if kind == "del" else "w:t")
        text_node.text = value
        run.append(text_node)
        wrapper.append(run)
        paragraph._p.append(wrapper)
    for kind, name in (("del", "deleted"), ("ins", "current")):
        picture_paragraph = manuscript.add_paragraph()
        run = picture_paragraph.add_run()
        run.add_picture(str(pictures[name]), width=Inches(5))
        wrapper = OxmlElement("w:" + kind)
        wrapper.set(qn("w:id"), "3" if kind == "del" else "4")
        picture_paragraph._p.remove(run._r)
        wrapper.append(run._r)
        picture_paragraph._p.append(wrapper)
    manuscript.add_paragraph("Figure 5. Reconstructed image for attachment coverage only.")
    manuscript.save(folder / "manuscript.docx")

    tables = Document()
    tables.add_paragraph(title)
    table = tables.add_table(rows=1, cols=2)
    for target, value in zip(table.rows[0].cells, ("Sample", "H/Corg (combustion)")):
        target.text = value
    for pair in CASES["hc_pairs"]:
        row = table.add_row()
        row.cells[0].text, row.cells[1].text = pair["sample"], pair["table"]
    tables.save(folder / "tables.docx")

    si = Document()
    si.add_paragraph(title)
    table = si.add_table(rows=2, cols=4)
    for target, value in zip(table.rows[0].cells, ("Measurement", "Conditions", "Replication unit", "n per condition")):
        target.text = value
    for target, value in zip(table.rows[1].cells, ("Biochar yield", "5 × 5 × 2 = 50 conditions", "3 independent pyrolysis runs", "150")):
        target.text = value
    si.save(folder / "si.docx")

    response = Document()
    response.add_paragraph(title)
    response.add_paragraph("Reviewer 1, Comment 7")
    response.add_paragraph(CASES["response_excerpt"])
    response.save(folder / "response.docx")

    return {"schema_version": 1, "bundle_id": "reconstructed-r26-regression", "documents": [
        {"id": "ms", "role": "manuscript", "path": "manuscript.docx", "view": "accepted"},
        {"id": "si", "role": "si", "path": "si.docx"},
        {"id": "tables", "role": "tables", "path": "tables.docx"},
        {"id": "figures", "role": "figures", "path": "current-figure.png"},
        {"id": "response", "role": "response", "path": "response.docx"},
    ]}


class R26ReconstructedPreparation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="r26-reconstructed-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.folder = Path(cls.temp.name)
        manifest = make_reconstructed_documents(cls.folder)
        cls.hashes_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in cls.folder.iterdir() if p.is_file()}
        cls.bundle = prepare_bundle(manifest, cls.folder, cls.folder / "prepared", render=False)

    def test_all_five_document_roles_are_packaged(self):
        self.assertEqual({d["role"] for d in self.bundle["documents"]},
                         {"manuscript", "si", "tables", "figures", "response"})

    def test_accepted_text_and_images_exclude_deleted_versions(self):
        doc = next(d for d in self.bundle["documents"] if d["id"] == "ms")
        text = "\n".join(b["text"] for b in doc["blocks"])
        self.assertIn("CURRENT_VALUE_0.617", text)
        self.assertNotIn("DELETED_OLD_VALUE_9.99", text)
        assets = [a for a in self.bundle["assets"] if a["document_id"] == "ms"]
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0]["source_sha256"], self.hashes_before["current-figure.png"])
        self.assertNotEqual(assets[0]["source_sha256"], self.hashes_before["deleted-figure.png"])

    def test_reconstructed_extracted_numbers_reproduce_real_mismatch(self):
        rule = {"id": "RECONSTRUCTED-R26-LS500", "type": "numeric_consistency", "observations": [
            observation("response", "P003", "combustion", "molar ratio",
                        pattern=r"0\.54 elemental, (?P<value>\d+\.\d+) combustion"),
            observation("tables", "T001:R002:C002", "combustion", "molar ratio")
        ]}
        result = run_checks(self.bundle, [rule])
        self.assertEqual(result["checks"][0]["status"], "FAIL")
        self.assertEqual(result["gaps"], [])

    def test_no_render_is_explicitly_incomplete_and_source_bytes_unchanged(self):
        self.assertTrue(self.bundle["gaps"])
        for name, original_hash in self.hashes_before.items():
            self.assertEqual(hashlib.sha256((self.folder / name).read_bytes()).hexdigest(), original_hash)
        self.assertFalse(any(a["kind"] == "page" for a in self.bundle["assets"]))


@unittest.skipUnless(os.environ.get("R26_SOURCE_ROOT"),
                     "Optional authentic R26 files: set R26_SOURCE_ROOT; no original files are distributed")
class R26OriginalFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source_root = Path(os.environ["R26_SOURCE_ROOT"])
        cls.sources = {
            "MS": ("ms", "manuscript", "manuscript/01_Manuscript_marked_R26.docx"),
            "SI": ("si", "si", "si/03_Supplementary_Information_marked_R26.docx"),
            "RT": ("response", "response", "00_Response_to_Reviewers_R26.docx"),
            "TABLES_CLEAN": ("clean", "tables", "tables/10_Tables_1-3_clean_R26.docx"),
            "TABLES_MARKED": ("marked", "tables", "tables/10_Tables_1-3_marked_R26.docx"),
        }
        # Fail loudly if a different version is supplied; never silently bless it.
        for key, (_, _, relative) in cls.sources.items():
            source = cls.source_root / relative
            actual = hashlib.sha256(source.read_bytes()).hexdigest()
            if actual != PROVENANCE["sources"][key]["sha256"]:
                raise AssertionError(f"Original R26 hash mismatch: {source.name}")
        cls.temp = tempfile.TemporaryDirectory(prefix="r26-original-preparation-")
        cls.addClassCleanup(cls.temp.cleanup)
        manifest = {"schema_version": 1, "bundle_id": "authentic-r26-local", "documents": [
            {"id": identifier, "role": role, "path": relative, "view": "accepted"}
            for identifier, role, relative in cls.sources.values()
        ]}
        cls.bundle = prepare_bundle(manifest, cls.source_root, Path(cls.temp.name) / "prepared", render=False)

    def test_source_hashes_are_preserved(self):
        for key, (identifier, _, relative) in self.sources.items():
            doc = next(d for d in self.bundle["documents"] if d["id"] == identifier)
            expected = PROVENANCE["sources"][key]["sha256"]
            self.assertEqual(doc["source_sha256"], expected)
            self.assertEqual(hashlib.sha256((self.source_root / relative).read_bytes()).hexdigest(), expected)

    def test_all_429_main_table_cells_agree(self):
        rules = [{"id": f"ORIGINAL-R26-TABLE-{table}", "type": "table_equality", "tables": [
            {"document": identifier, "table": table} for identifier in ("ms", "clean", "marked")
        ]} for table in (1, 2, 3)]
        result = run_checks(self.bundle, rules)
        self.assertEqual([c["status"] for c in result["checks"]], ["PASS"] * 3, result)
        for identifier in ("ms", "clean", "marked"):
            doc = next(d for d in self.bundle["documents"] if d["id"] == identifier)
            cells = [b for b in doc["blocks"] if b["kind"] == "table_cell"]
            self.assertEqual(len(cells), 429)
            self.assertEqual([sum(b["table"] == table for b in cells) for table in (1, 2, 3)], [144, 189, 96])

    def test_eight_current_figures_and_correct_figure5_source(self):
        assets = [a for a in self.bundle["assets"] if a["document_id"] == "ms" and a["kind"] == "figure"]
        self.assertEqual(len(assets), 8)
        parts = {a["source_part"] for a in assets}
        self.assertFalse(parts & {"word/media/image3.png", "word/media/image4.png", "word/media/image5.png"})
        current = next(a for a in assets if a["source_part"] == "word/media/image_r10_fig5.png")
        self.assertEqual(current["source_sha256"], PROVENANCE["sources"]["FIGURE_5"]["sha256"])
        doc = next(d for d in self.bundle["documents"] if d["id"] == "ms")
        self.assertEqual(doc["tracked_changes"]["del"], 383)
        self.assertEqual(doc["tracked_changes"]["ins"], 343)

    def test_original_paragraph_mark_revisions_remain_an_explicit_gap(self):
        doc = next(d for d in self.bundle["documents"] if d["id"] == "ms")
        self.assertFalse(doc["accepted_view_complete"])
        self.assertTrue(any(g["document_id"] == "ms" and "paragraph-mark-revision" in g["reason"]
                            for g in self.bundle["gaps"]))

    def test_actual_response_hc_mismatches(self):
        observations = [
            ("LS500", r"0\.54 elemental, (?P<value>\d+\.\d+) combustion", "T003:R012:C004"),
            ("CC700", r"class on both \(0\.23 and (?P<value>\d+\.\d+)\)", "T003:R007:C004"),
        ]
        rules = [{"id": "ORIGINAL-R26-" + name, "type": "numeric_consistency", "observations": [
            observation("response", "P076", "combustion", "molar ratio", pattern=pattern),
            observation("clean", locator, "combustion", "molar ratio")
        ]} for name, pattern, locator in observations]
        result = run_checks(self.bundle, rules)
        self.assertEqual([c["status"] for c in result["checks"]], ["FAIL", "FAIL"], result)
        self.assertEqual(result["gaps"], [])

    def test_actual_seven_ash_mismatches(self):
        rules = []
        for index, pair in enumerate(CASES["ash_pairs"], 1):
            def locator(value):
                return ":".join(part[0] + f"{int(part[1:]):03d}" for part in value.split("/"))
            rules.append({"id": f"ORIGINAL-R26-ASH-{index}", "type": "numeric_consistency", "observations": [
                observation("clean", locator(pair["main_location"])),
                observation("si", locator(pair["si_location"]))
            ]})
        result = run_checks(self.bundle, rules)
        self.assertEqual(len(result["findings"]), 7, result)
        self.assertEqual(result["gaps"], [])

    def test_actual_yield_replication_error_and_correct_total(self):
        rules = [
            {"id": "ORIGINAL-R26-S12-N", "type": "numeric_consistency", "observations": [
                observation("si", "T012:R002:C004", "per condition", "count"),
                observation("si", "T012:R002:C003", "per condition", "count",
                            pattern=r"(?P<value>3) independent")
            ]},
            {"id": "ORIGINAL-R26-S12-TOTAL", "type": "product", "factors": [
                observation("si", "T012:R002:C002", "conditions", "count",
                            pattern=r"= (?P<value>50) conditions"),
                observation("si", "T012:R002:C003", "per condition", "count",
                            pattern=r"(?P<value>3) independent")
            ], "total": observation("si", "P005", "total runs", "count",
                                    pattern=r"n = (?P<value>150) runs")},
        ]
        result = run_checks(self.bundle, rules)
        self.assertEqual([c["status"] for c in result["checks"]], ["FAIL", "PASS"], result)
        self.assertEqual(result["gaps"], [])

    def test_actual_raw_rice_husk_closure(self):
        rule = {"id": "ORIGINAL-R26-RH-CLOSURE", "type": "sum", "terms": [
            observation("clean", f"T002:R002:C{column:03d}") for column in (2, 3, 4)
        ], "expected": "100", "absolute_tolerance": "0.015"}
        result = run_checks(self.bundle, [rule])
        self.assertEqual(result["checks"][0]["status"], "FAIL", result)
        self.assertIn("99.97", result["checks"][0]["detail"])
        self.assertEqual(result["gaps"], [])


if __name__ == "__main__":
    unittest.main()
