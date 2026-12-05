#!/usr/bin/env python3
"""Deliberately fake Codex process for transport/validation tests, never a model.

The runner is under test; no model or scientific review is performed here.
FAKE_CODEX_MODE injects transport and response failures. Every invocation records
the exact argv and attached images in FAKE_CODEX_LOG for coverage assertions.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time


def flag_value(flag: str) -> str:
    return sys.argv[sys.argv.index(flag) + 1]


def main() -> int:
    args = sys.argv[1:]
    if args == ["--version"]:
        print("FAKE codex-cli test stub; not a real model")
        return 0
    if args == ["login", "status"]:
        print("FAKE login status: test stub only")
        return 0
    work = Path(flag_value("-C"))
    output = Path(flag_value("-o"))
    schema = json.loads(Path(flag_value("--output-schema")).read_text())
    bundle = json.loads((work / "bundle.json").read_text())
    prompt = sys.stdin.read()
    images = [Path(args[i + 1]).resolve() for i, arg in enumerate(args) if arg in ("--image", "-i")]
    phase = "final" if "documents" in schema.get("properties", {}) else "visual"
    assets = bundle.get("assets", [])
    if phase == "visual":
        assets = [a for a in assets if (work / a["path"]).resolve() in images]
    log = os.environ.get("FAKE_CODEX_LOG")
    if log:
        with Path(log).open("a", encoding="utf-8") as out:
            out.write(json.dumps({"fake": True, "phase": phase, "argv": args,
                                  "images": [str(p) for p in images],
                                  "asset_ids": [a["id"] for a in assets],
                                  "stdin_prompt": prompt}, ensure_ascii=False) + "\n")
    mode = os.environ.get("FAKE_CODEX_MODE", "ok")
    if mode == "runtime-readonly":
        print("Error: failed to initialize in-process app-server client: Read-only file system (os error 30)", file=sys.stderr)
        return 1
    if mode == "nonzero":
        print("FAKE transport failure, deliberately injected", file=sys.stderr)
        return 17
    if mode == "timeout":
        time.sleep(30)
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    if mode == "invalid-json":
        output.write_text("not valid JSON; FAKE response", encoding="utf-8")
        return 0
    if mode == "empty":
        output.write_text("", encoding="utf-8")
        return 0
    coverage = [{"asset_id": a["id"], "status": "reviewed",
                 "observations": "FAKE fixture coverage only; no model reviewed this image."}
                for a in assets]
    if (mode == "unreadable" or mode == "visual-unreadable-final-pass" and phase == "visual") and coverage:
        coverage[0]["status"] = "unreadable"
    if mode == "missing-coverage" and coverage:
        coverage.pop()
    if mode == "unknown-asset":
        coverage.append({"asset_id": "INVENTED-ASSET", "status": "reviewed",
                         "observations": "FAKE unknown asset injection."})
    if mode == "duplicate-coverage" and coverage:
        coverage.append(dict(coverage[0]))
    findings = []
    add_high = mode == "fake-pass-high" and phase == "final"
    add_high = add_high or mode in ("visual-high-final-pass", "visual-high-final-downgrade") and phase == "visual"
    add_downgrade = mode == "visual-high-final-downgrade" and phase == "final"
    if add_high or add_downgrade:
        doc = bundle["documents"][0]
        locator = doc["blocks"][0]["locator"] if doc.get("blocks") else (assets[0]["locator"] if assets else "IMAGE001")
        findings = [{"id": "V001-F-FAKE-HIGH" if add_downgrade else "F-FAKE-HIGH",
                     "severity": "low" if add_downgrade else "high", "category": "cross_file",
                     "description": "FAKE deliberate high finding to test a contradictory PASS.",
                     "evidence": [{"document_id": doc["id"], "locator": locator,
                                   "asset_id": assets[0]["id"] if assets else None,
                                   "quote": "FAKE fixture evidence"}],
                     "fix": "Resolve the deliberate test discrepancy."}]
    result = {"assets": coverage, "findings": findings}
    if phase == "final":
        if mode == "preflight-downgrade":
            preflight = json.loads((work / "preflight.json").read_text())
            result["findings"] = [dict(f, severity="low") for f in preflight["findings"]]
        docs = [{"document_id": d["id"], "status": "reviewed",
                 "observations": "FAKE transport fixture only; not a real document review."}
                for d in bundle["documents"]]
        if mode == "missing-documents" and docs:
            docs.pop()
        if mode == "wrong-document" and docs:
            docs[0]["document_id"] = "INVENTED-DOCUMENT"
        previous = []
        previous_path = work / "previous-review.json"
        if mode in ("previous-fixed", "previous-fixed-forged") and previous_path.exists():
            prior = json.loads(previous_path.read_text())
            for finding in prior.get("findings", []):
                cited_doc_id = finding["evidence"][0]["document_id"]
                cited_doc = next(d for d in bundle["documents"] if d["id"] == cited_doc_id)
                current_assets = [a for a in assets if a["document_id"] == cited_doc_id]
                if current_assets:
                    asset = current_assets[0]
                    evidence = {"document_id": cited_doc_id, "locator": asset["locator"],
                                "asset_id": asset["id"], "quote": ""}
                else:
                    block = next(b for b in cited_doc["blocks"] if b["text"].strip())
                    evidence = {"document_id": cited_doc_id, "locator": block["locator"],
                                "asset_id": None, "quote": block["text"][:160]}
                if mode == "previous-fixed-forged":
                    evidence["asset_id"] = "INVENTED-CLOSURE-ASSET"
                previous.append({"id": finding["id"], "status": "fixed", "evidence": [evidence],
                                 "explanation": "FAKE closure fixture citing current source evidence; no model review performed."})
        result.update({"verdict": "PASS", "summary": "FAKE model output used only to test the runner.",
                       "documents": docs, "strengths": ["FAKE test fixture."],
                       "previous_findings": previous})
        if "journal_assessment" in schema.get("properties", {}):
            result["journal_assessment"] = json.loads((work / "journal-assessment-template.json").read_text())
            if mode == "journal-personal-no":
                result["journal_assessment"][12].update(status="assessed", answers=["No"])
            if mode == "journal-missing-question":
                result["journal_assessment"].pop()
    output.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
