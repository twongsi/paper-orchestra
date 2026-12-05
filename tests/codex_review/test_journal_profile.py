"""Source-derived profile and adversarial synthetic contract tests; no model review."""
import copy
import json
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/codex-review/scripts"
sys.path.insert(0, str(SCRIPTS))
import codex_review as runner
import journal_profile as journal
import test_runner as runner_helpers


class JournalContractTests(unittest.TestCase):
    def setUp(self):
        self.profile = journal.load_profile("energy-technology")
        self.bundle = {"documents": [
            {"id": "MS", "role": "manuscript", "blocks": [{"locator": "L0001", "text": "Synthetic study with test data."}]},
            {"id": "LIT", "role": "supporting", "blocks": [{"locator": "L0001", "text": "Synthetic comparison source; not a real publication."}]},
            {"id": "SCOPE", "role": "supporting", "blocks": [{"locator": "L0001", "text": "Synthetic scope; not a real journal."}]}
        ], "assets": []}
        self.manifest = {"journal_context": {"is_revision": False, "literature_document_ids": ["LIT"], "scope_document_ids": ["SCOPE"]}}
        self.identity = journal.prepare_profile(self.profile, self.manifest, self.bundle, None)
        self.findings = []
        self.records = []
        for q in self.profile["questions"]:
            answers = [] if q["kind"] in {"reviewer", "multiple", "text"} else ["Yes"]
            if q["id"] in {"ET01", "ET02"}:
                answers = ["Considerable (Top 50%)"]
            elif q["id"] == "ET03":
                answers = ["No"]
            elif q["id"] == "ET16":
                answers = ["Not applicable"]
            self.records.append({"id": q["id"], "status": "reviewer_required" if q["kind"] == "reviewer" else "assessed",
                                 "answers": answers, "rationale": "Synthetic contract case, not scientific judgment.",
                                 "evidence": [] if q["kind"] == "reviewer" or q["id"] == "ET16" else [self.ev("MS")],
                                 "comparison_evidence": [self.ev("LIT")] if q["id"] in journal.COMPARATIVE else [],
                                 "finding_ids": []})

    def ev(self, document):
        block = next(d for d in self.bundle["documents"] if d["id"] == document)["blocks"][0]
        return {"document_id": document, "locator": block["locator"], "asset_id": None, "quote": block["text"]}

    def validate(self):
        return journal.validate_assessment(self.records, self.profile, self.identity, self.bundle, self.findings, runner.validate_findings)

    def test_source_question_count_scales_required_markers_and_unknown_dropdown(self):
        self.assertEqual([q["id"] for q in self.profile["questions"]], [f"ET{i:02}" for i in range(1, 18)])
        self.assertEqual([q["id"] for q in self.profile["questions"] if q["required"]], ["ET01", "ET02", "ET03", "ET13", "ET14", "ET15", "ET16"])
        self.assertEqual(len(self.profile["scales"]["rank"]), 5)
        self.assertEqual(self.profile["scales"]["revision"], ["Yes", "Mostly", "Partially", "No", "Not applicable"])
        self.assertIsNone(self.profile["additional_fields"]["recommendation"]["options"])

    def test_complete_scientific_contract_keeps_human_completion_pending(self):
        audit = self.validate()
        self.assertEqual(audit["status"], "ASSESSED")
        self.assertFalse(audit["submission_ready"])
        self.assertEqual(audit["human_declarations_pending"], ["ET13", "ET14", "ET15"])

    def test_all_personal_no_defaults_rejected(self):
        for index in (12, 13, 14):
            with self.subTest(index=index):
                old = copy.deepcopy(self.records[index])
                self.records[index].update(status="assessed", answers=["No"])
                with self.assertRaisesRegex(ValueError, "human declaration"):
                    self.validate()
                self.records[index] = old

    def test_unknown_duplicate_or_missing_questions_rejected(self):
        for mode in ("unknown", "duplicate", "missing"):
            with self.subTest(mode=mode):
                saved = copy.deepcopy(self.records)
                if mode == "missing":
                    self.records.pop()
                else:
                    self.records[-1]["id"] = "ET00" if mode == "unknown" else "ET01"
                with self.assertRaisesRegex(ValueError, "17 unique"):
                    self.validate()
                self.records = saved

    def test_ranking_and_reference_freshness_require_comparison_evidence(self):
        for index in (0, 1, 10):
            with self.subTest(index=index):
                self.records[index]["comparison_evidence"] = []
                with self.assertRaisesRegex(ValueError, "comparison-source"):
                    self.validate()
                self.records[index].update(status="cannot_assess", answers=[])
                self.assertEqual(self.validate()["status"], "INCOMPLETE")

    def test_manuscript_self_citation_cannot_replace_external_comparator(self):
        self.records[0]["comparison_evidence"] = [self.ev("MS")]
        with self.assertRaisesRegex(ValueError, "comparison-source"):
            self.validate()

    def test_forged_quote_or_unknown_locator_rejected(self):
        for change in ({"quote": "Invented result"}, {"locator": "L9999"}):
            with self.subTest(change=change):
                self.records[4]["evidence"] = [dict(self.ev("MS"), **change)]
                with self.assertRaises(runner.ReviewError):
                    self.validate()

    def test_non_source_option_and_scalar_multiple_answers_rejected(self):
        self.records[3]["answers"] = ["Mostly"]
        with self.assertRaisesRegex(ValueError, "not observed"):
            self.validate()
        self.records[3]["answers"] = ["Yes", "No"]
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.validate()

    def test_cannot_assess_is_not_a_wiley_choice(self):
        self.records[4].update(status="cannot_assess", answers=["Not applicable"])
        with self.assertRaisesRegex(ValueError, "must not contain"):
            self.validate()

    def test_quality_concern_needs_fix_and_keeps_revision_open(self):
        self.records[7]["answers"] = ["Somewhat"]
        with self.assertRaisesRegex(ValueError, "supported finding"):
            self.validate()
        self.findings = [{"id": "F1", "severity": "medium", "category": "statistics", "description": "Synthetic incomplete uncertainty.", "fix": "Document uncertainty.", "evidence": [self.ev("MS")]}]
        self.records[7]["finding_ids"] = ["F1"]
        self.assertEqual(self.validate()["status"], "REVISE")

    def test_initial_revision_na_requires_explicit_initial_context(self):
        self.identity["context"]["is_revision"] = None
        self.records[15]["evidence"] = [self.ev("MS")]
        with self.assertRaisesRegex(ValueError, "cannot infer"):
            self.validate()

    def test_revision_answer_requires_request_response_and_revised_source(self):
        self.identity["context"]["is_revision"] = True
        self.records[15].update(answers=["Yes"], evidence=[self.ev("MS")])
        with self.assertRaisesRegex(ValueError, "request, response"):
            self.validate()
        for docid, role in (("RC", "reviewer_comments"), ("RT", "response")):
            self.bundle["documents"].append({"id": docid, "role": role, "blocks": [{"locator": "L0001", "text": "Synthetic revision evidence."}]})
            self.records[15]["evidence"].append(self.ev(docid))
        self.assertEqual(self.validate()["status"], "ASSESSED")

    def test_named_alternative_requires_supplied_scope_evidence(self):
        self.records[16]["answers"] = ["Synthetic Journal"]
        with self.assertRaisesRegex(ValueError, "comparison-source"):
            self.validate()
        self.records[16]["comparison_evidence"] = [self.ev("SCOPE")]
        self.assertEqual(self.validate()["status"], "ASSESSED")

    def test_context_rejects_invalid_roles_types_and_initial_conflict(self):
        for context in ({"literature_document_ids": ["MS"]}, {"is_revision": "false"}, {"is_revision": 0}, {"scope_document_ids": ["MISSING"]}, {"literature_document_ids": ["LIT", "LIT"]}):
            with self.subTest(context=context), self.assertRaises(ValueError):
                journal.prepare_profile(self.profile, {"journal_context": context}, self.bundle, None)
        self.bundle["documents"].append({"id": "RT", "role": "response"})
        with self.assertRaisesRegex(ValueError, "conflicts"):
            journal.prepare_profile(self.profile, self.manifest, self.bundle, None)

    def test_round_two_cannot_remove_add_or_change_criteria(self):
        previous = {"journal_profile": self.identity}
        self.assertEqual(journal.prepare_profile(self.profile, self.manifest, self.bundle, previous), self.identity)
        with self.assertRaisesRegex(ValueError, "cannot remove"):
            journal.prepare_profile(None, self.manifest, self.bundle, previous)
        changed = copy.deepcopy(self.profile)
        changed["questions"][0]["label"] += " changed"
        with self.assertRaisesRegex(ValueError, "same journal"):
            journal.prepare_profile(changed, self.manifest, self.bundle, previous)
        with self.assertRaisesRegex(ValueError, "same journal"):
            journal.prepare_profile(self.profile, self.manifest, self.bundle, {"round": 1})

    def test_author_export_excludes_known_confidential_ethics_and_declarations(self):
        self.records[2]["rationale"] = "EDITOR-ONLY TEST SENTINEL"
        author, editor = journal.report_sections({"journal_assessment": self.records, "findings": []}, self.profile)
        self.assertNotIn("EDITOR-ONLY TEST SENTINEL", author)
        self.assertNotIn("ET13", author)
        self.assertIn("EDITOR-ONLY TEST SENTINEL", editor)
        self.assertIn("ET14", editor)
        self.assertIn("ET01", author)

    def test_extended_schema_does_not_mutate_legacy_contract(self):
        schema = journal.extend_schema(runner.FINAL_SCHEMA, runner.EVIDENCE)
        self.assertNotIn("journal_assessment", runner.FINAL_SCHEMA["properties"])
        schema["properties"]["journal_assessment"]["items"]["properties"]["rationale"]["type"] = "string"
        self.assertIn("journal_assessment", schema["required"])


# Reuse helper methods without inheriting/rerunning the entire legacy test suite.
class JournalRunnerTests(unittest.TestCase):
    setUp = runner_helpers.RunnerTests.setUp
    make_manifest = runner_helpers.RunnerTests.make_manifest
    text = runner_helpers.RunnerTests.text
    run_cli = runner_helpers.RunnerTests.run_cli
    assert_ok = runner_helpers.RunnerTests.assert_ok
    status = runner_helpers.RunnerTests.status
    calls = runner_helpers.RunnerTests.calls
    report_json = runner_helpers.RunnerTests.report_json
    assert_no_final = runner_helpers.RunnerTests.assert_no_final

    def prepare_source(self):
        path = self.text()
        self.make_manifest([{"id": "MS", "role": "manuscript", "path": str(path)}])

    def test_prepare_snapshots_profile_schema_prompt_and_17_unanswered_records(self):
        self.prepare_source()
        self.assert_ok(self.run_cli("--journal-profile", "energy-technology", "--prepare-only"))
        work = Path(self.status()["work_dir"])
        template = json.loads((work / "journal-assessment-template.json").read_text())
        self.assertEqual(len(template), 17)
        self.assertTrue(all(r["answers"] == [] for r in template))
        self.assertEqual(template[12]["status"], "reviewer_required")
        self.assertIn("journal_assessment", json.loads((work / "review-schema.json").read_text())["required"])
        self.assertIn("journal-profile.json", (work / "review-prompt.md").read_text())
        self.assert_no_final()
        self.assertEqual(self.calls(), [])

    def test_stub_pass_with_unassessed_criteria_becomes_incomplete_and_exports_split(self):
        self.prepare_source()
        self.assert_ok(self.run_cli("--journal-profile", "energy-technology"))
        result = self.report_json()
        self.assertEqual(result["model_verdict"], "PASS")
        self.assertEqual(result["verdict"], "INCOMPLETE")
        self.assertFalse(result["journal_audit"]["submission_ready"])
        self.assertIn("ET01", (self.report / "journal-author-report-round1.md").read_text())
        self.assertIn("ET14", (self.report / "journal-editor-note-round1.md").read_text())
        self.assert_ok(self.run_cli("--journal-profile", "energy-technology", round_no=2))
        self.assertEqual(self.report_json(2)["verdict"], "INCOMPLETE")

    def test_model_attestation_or_omitted_question_fails_without_final_report(self):
        self.prepare_source()
        for mode in ("journal-personal-no", "journal-missing-question"):
            with self.subTest(mode=mode):
                self.assertEqual(self.run_cli("--journal-profile", "energy-technology", mode=mode).returncode, 3)
                self.assert_no_final()

    def test_round_two_profile_removal_fails_before_invocation(self):
        self.prepare_source()
        self.assert_ok(self.run_cli("--journal-profile", "energy-technology"))
        count = len(self.calls())
        self.assertEqual(self.run_cli(round_no=2).returncode, 2)
        self.assertEqual(len(self.calls()), count)


if __name__ == "__main__":
    unittest.main()
