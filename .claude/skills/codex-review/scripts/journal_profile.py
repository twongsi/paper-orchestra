"""Evidence-bound journal questions; no editorial decisions or personal attestations."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path


PROFILE_DIR = Path(__file__).resolve().parents[1] / "references" / "journals"
PERSONAL = {"ET13", "ET14", "ET15"}
COMPARATIVE = {"ET01", "ET02", "ET11"}
QUALITY = {f"ET{i:02}" for i in range(4, 12)}


def load_profile(name):
    if name is None:
        return None
    if name != "energy-technology":
        raise ValueError("Unknown journal profile")
    return json.loads((PROFILE_DIR / (name + ".json")).read_text(encoding="utf-8"))


def prepare_profile(profile, manifest, bundle, previous):
    """Pin the source-derived profile and explicit context across review rounds."""
    old = previous.get("journal_profile") if previous else None
    if profile is None:
        if old:
            raise ValueError("Round 2 cannot remove the journal profile")
        return None
    context = manifest.get("journal_context", {})
    if not isinstance(context, dict) or set(context) - {"is_revision", "literature_document_ids", "scope_document_ids"}:
        raise ValueError("Invalid journal_context fields")
    revision = context.get("is_revision")
    if revision is not None and type(revision) is not bool:
        raise ValueError("journal_context.is_revision must be true, false or null")
    docs = {d["id"]: d for d in bundle["documents"]}
    context = dict(context, is_revision=revision)
    for key in ("literature_document_ids", "scope_document_ids"):
        ids = context.get(key, [])
        if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids) or len(ids) != len(set(ids)):
            raise ValueError(key + " must contain unique document IDs")
        if any(i not in docs or docs[i]["role"] != "supporting" for i in ids):
            raise ValueError(key + " must identify supplied supporting documents")
        context[key] = ids
    if revision is False and any(d["role"] in {"response", "reviewer_comments"} for d in docs.values()):
        raise ValueError("Initial-submission context conflicts with supplied revision documents")
    digest = hashlib.sha256(json.dumps(profile, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    identity = {"id": profile["id"], "version": profile["version"], "sha256": digest, "context": context}
    if previous and old != identity:
        raise ValueError("Round 2 must retain the same journal profile and context; start a new cycle for changed criteria")
    return identity


def extend_schema(base, evidence_schema):
    schema = copy.deepcopy(base)
    fields = {
        "id": {"type": "string"},
        "status": {"type": "string", "enum": ["assessed", "cannot_assess", "reviewer_required"]},
        "answers": {"type": "array", "items": {"type": "string"}},
        "rationale": {"type": "string"},
        "evidence": {"type": "array", "items": evidence_schema},
        "comparison_evidence": {"type": "array", "items": evidence_schema},
        "finding_ids": {"type": "array", "items": {"type": "string"}}
    }
    schema["properties"]["journal_assessment"] = {"type": "array", "items": {
        "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}
    schema["required"].append("journal_assessment")
    return schema


def prompt():
    return """
Read journal-profile.json and bundle.json.journal_profile.context. Address exactly
the 17 profile question IDs in journal_assessment. Use only the observed choice
labels; multiple choices are allowed only for ET12. ET17 accepts zero or one text
answer. Every record needs a rationale. cannot_assess is an INTERNAL evidence
state, NOT a Wiley answer. Never substitute Not applicable for missing evidence.
ET13/14/15 must be reviewer_required with empty answers/evidence/comparison_evidence/
finding_ids. Do not attest to conflicts, GenAI use or assistance for the reviewer.
For an assessed scientific answer, cite current manuscript/bundle evidence. For
ET01/02/11 also cite comparison_evidence from context.literature_document_ids:
supplied dated searches, verifiable primary-source excerpts and comparable work.
Inspect their dates, coverage and comparability; IDs alone do not prove adequacy.
Absent adequate comparators means cannot_assess, never an invented percentile.
Rank labels are qualitative journal options, not measured percentiles or scores.
For ET17 named alternatives require comparison_evidence from scope_document_ids;
an empty assessed answer with rationale may mean no alternative is proposed.
For ET16, N/A requires is_revision=false. Other assessed choices require
is_revision=true and source evidence from reviewer_comments, response and the
revised manuscript/SI/tables/figures. Unknown revision status means cannot_assess.
Link every substantive concern (No/Somewhat quality, ethics Yes, incomplete
revision, or selected improvement) to supported finding IDs with actionable fixes.
No ethics concern observed is not ethical clearance. Route ethics concerns to
confidential editorial discussion without alleging proven misconduct.
Do not invent a Recommendation option: its dropdown is not visible in the source.
Do not calculate a weighted score or convert PASS to a journal acceptance decision.
"""


def validate_assessment(records, profile, identity, bundle, findings, validate_evidence):
    """Return a conservative internal audit state, separate from editorial choice."""
    questions = {q["id"]: q for q in profile["questions"]}
    ids = [r["id"] for r in records]
    if len(ids) != len(set(ids)) or set(ids) != set(questions):
        raise ValueError("Journal assessment must cover exactly all 17 unique question IDs")
    findings_by_id = {f["id"]: f for f in findings}
    roles = {d["id"]: d["role"] for d in bundle["documents"]}
    context = identity["context"]
    incomplete, revise = [], []
    for record in records:
        qid, answers = record["id"], record["answers"]
        question = questions[qid]
        if not record["rationale"].strip():
            raise ValueError(qid + " requires a rationale")
        if qid in PERSONAL:
            if record["status"] != "reviewer_required" or any(record[k] for k in ("answers", "evidence", "comparison_evidence", "finding_ids")):
                raise ValueError(qid + " is a human declaration, never an automated answer")
            continue
        if record["status"] == "reviewer_required":
            raise ValueError(qid + " is not a personal declaration")
        if len(record["finding_ids"]) != len(set(record["finding_ids"])) or any(f not in findings_by_id for f in record["finding_ids"]):
            raise ValueError(qid + " cites duplicate or unknown findings")
        for field in ("evidence", "comparison_evidence"):
            if record[field]:
                validate_evidence([{"id": qid, "description": record["rationale"],
                                    "fix": "Check journal criterion", "evidence": record[field]}], bundle)
        if record["status"] == "cannot_assess":
            if answers:
                raise ValueError(qid + " cannot_assess must not contain a Wiley answer")
            if qid != "ET17":
                incomplete.append(qid)
            continue
        if record["status"] != "assessed":
            raise ValueError(qid + " has an invalid status")
        if len(answers) != len(set(answers)):
            raise ValueError(qid + " contains duplicate answers")
        if question["kind"] == "single" and len(answers) != 1:
            raise ValueError(qid + " requires exactly one answer")
        if question["kind"] == "text":
            if len(answers) > 1 or any(not a.strip() for a in answers):
                raise ValueError(qid + " expects zero or one nonempty text answer")
        elif any(a not in profile["scales"][question["scale"]] for a in answers):
            raise ValueError(qid + " contains an option not observed in the source form")
        cited_roles = {roles[e["document_id"]] for e in record["evidence"]}
        initial = qid == "ET16" and answers == ["Not applicable"] and context["is_revision"] is False
        if not initial and not cited_roles.intersection({"manuscript", "si", "tables", "figures", "response", "reviewer_comments"}):
            raise ValueError(qid + " requires current submission evidence")
        if qid in COMPARATIVE or qid == "ET17" and answers:
            key = "scope_document_ids" if qid == "ET17" else "literature_document_ids"
            compared = {e["document_id"] for e in record["comparison_evidence"]}
            if not compared or not compared.issubset(set(context[key])):
                raise ValueError(qid + " requires designated comparison-source evidence")
        if qid == "ET16" and not initial:
            if context["is_revision"] is not True or answers == ["Not applicable"]:
                raise ValueError("ET16 cannot infer revision status or use N/A for absent material")
            if not {"reviewer_comments", "response"}.issubset(cited_roles) or not cited_roles.intersection({"manuscript", "si", "tables", "figures"}):
                raise ValueError("ET16 requires request, response and revised-source evidence")
        concern = ((qid in QUALITY and answers[0] in {"No", "Somewhat"})
                   or (qid == "ET03" and answers == ["Yes"])
                   or (qid == "ET16" and answers[0] in {"Mostly", "Partially", "No"})
                   or (qid == "ET12" and bool(answers)))
        if concern:
            if not record["finding_ids"]:
                raise ValueError(qid + " needs a supported finding and actionable fix")
            revise.append(qid)
    return {"status": "INCOMPLETE" if incomplete else "REVISE" if revise else "ASSESSED",
            "unassessed_questions": incomplete, "concern_questions": revise,
            "human_declarations_pending": sorted(PERSONAL),
            "recommendation_status": "unverified_options_human_decision_required",
            "submission_ready": False}


def report_sections(result, profile):
    """Keep the author-facing export separate from known confidential fields."""
    records = {r["id"]: r for r in result["journal_assessment"]}
    confidential_ids = set(records["ET03"]["finding_ids"])
    author, editor = [], []
    findings = {f["id"]: f for f in result["findings"]}
    for question in profile["questions"]:
        record = records[question["id"]]
        target = editor if question["id"] in PERSONAL | {"ET03"} else author
        target.extend([f"### {question['id']} — {question['label']}", "",
                       "Answer: " + ("; ".join(record["answers"]) or "—") + " | Status: " + record["status"], "", record["rationale"], ""])
        for ev in record["evidence"] + record["comparison_evidence"]:
            target.append(f"- Evidence: {ev['document_id']} {ev['locator']}" + (f" ({ev['asset_id']})" if ev["asset_id"] else ""))
        for fid in record["finding_ids"]:
            if target is author and fid in confidential_ids:
                continue
            finding = findings[fid]
            target.append(f"- {fid} [{finding['severity']}]: {finding['description']} Fix: {finding['fix']}")
        target.append("")
    editor += ["### Human completion", "",
               "Recommendation: source dropdown choices remain unverified; select manually after checking the live form.",
               "GenAI: a live run of this reviewer uses GenAI. Declare the actual use before reusing any review text.",
               "Confirm conflicts, assistance, applicable journal instructions and Web of Science recognition preference.",
               "Tooltips and conditional follow-up questions have not been captured. No form has been submitted.", ""]
    prefix = f"# {profile['journal']} — draft review\n\nHuman verification required. Internal audit verdict is not an editorial recommendation.\n\n"
    return prefix + "\n".join(author), prefix + "CONFIDENTIAL — editorial notes and reviewer declarations.\n\n" + "\n".join(editor)
