---
name: codex-review
description: Review a manuscript submission bundle across Manuscript, Supplementary Information (SI), Tables, Figures, and Response to Reviewers with independent Codex CLI text and visual review. Use after finishing or revising DOCX, PDF, PPTX, Markdown, TeX, QMD, CSV, or figure deliverables, or when asked to review with Codex, check reviewer responses, compare numerical values across files, inspect rendered pages, or ให้ Codex ตรวจ.
---

# Codex Review

Review the complete supplied submission bundle, preserve source evidence, fix authorized findings, and perform at most two review rounds. A round may include several image batches and one cross-file synthesis.

**The independent reviewer is the invoked Codex CLI. Preparation, deterministic checks, fake-CLI tests, and your own observations are distinct evidence. Never call them a completed Codex review.**

## Establish scope and versions

1. Identify the current Manuscript, SI, Tables, Figures, Response to Reviewers, and original reviewer comments when available. Use explicit document IDs and versions; never select the newest file by filename alone.
2. Create a JSON manifest using [bundle-format.md](references/bundle-format.md). Include every intended file. Missing original reviewer comments limit assessment of whether every request was answered. Mark limitations; never invent comments.
3. Select `accepted` view for current marked DOCX files. Keep `original` view only for an explicitly requested historical comparison; reject-all does not establish which historical revision it represents.
4. Preserve original bytes. The preparer creates derivative Office copies and hashes sources, active figures, rendered PDFs, and page images. Do not put original manuscripts or private review letters in public regression fixtures.

## Prepare and inspect coverage

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh   --manifest /absolute/path/bundle.json --round 1   --report-dir /absolute/path/review --prepare-only
```

Read `round1-status.json`, then `bundle.json` and `preflight.json` in its `work_dir`. Preparation does not need Codex authentication and does not produce a Codex verdict.

Inspect document roles, source hashes, text/table locators, active figure selection, page counts, caption associations, rendering errors, and coverage gaps. `Pnnn` and `Tnnn:Rnnn:Cnnn` are extraction locators, not printed manuscript lines. Track images by asset ID and source hash, not basename.

Treat unsupported tracked revisions, missing renders, unreadable images, skipped pages/frames, and substantial render-text drift as incomplete coverage. Tracked paragraph-mark changes can affect paragraph merging and pagination; obtain a clean native export for final verification. A LibreOffice render cannot certify Word page/line numbers. Never silently downgrade these gaps into PASS.

Dependencies: Python 3.10+, the packages in `scripts/requirements.txt`, and LibreOffice (`soffice`) for Office page renders. PDF rendering uses PyMuPDF. SVG requires an exported PNG/PDF. Text-only inputs are reviewed as text; supply their final PDF for layout review. Do not execute TeX/QMD or follow document links during preparation.

## Run round 1

Check `codex --version`, `codex exec --help`, and `codex login status`. Use the machine's authorized Codex authentication; never print credentials or change protected configuration to force a run.

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh   --manifest /absolute/path/bundle.json --round 1   --report-dir /absolute/path/review --image-batch-size 6 --timeout 900
```

The runner attaches every prepared page/figure to bounded `codex exec --image` batches in a read-only sandbox. Each image must receive an explicit review status and observation. It then asks Codex to reconcile all source text, visual findings, deterministic evidence, and reviewer responses. It validates JSON structure, identifiers, source quotations, exact coverage, and verdict consistency before writing the final report.

Check the generated Markdown/JSON report and logs. Compare quantities only when sample, condition, unit, analytical basis, statistic, and experimental unit match. For plots inspect axes, legends, hatching, gates, error bars, panels, labels, captions and relationships to tables/prose. For responses trace request -> response -> claimed change -> actual supporting location; assess adequacy and scientific justification, not wording alone.

`PASS` requires complete reported coverage and no unresolved high/medium finding. `REVISE` means supported issues remain. `INCOMPLETE` means coverage or verification is missing, even if issues were also detected. The runner preserves mandatory findings and does not allow synthesis to erase or downgrade them by reusing their IDs.

## Fix and re-review

1. Fix high/medium findings when the user authorized editing. Preserve scientific uncertainty; do not invent data, substitute an unverified literature value, or change a measurement merely to make files agree. Record reasons for disputes and unresolved needs.
2. Update the manifest to the actual revised files with the same bundle ID and document IDs/roles. Use the same report directory.
3. Run the command with `--round 2`. It requires a completed matching round-1 report, re-prepares current sources, and requires structured current evidence for every prior finding ID. A `fixed` closure additionally requires changed bytes in a source cited by that original finding. Keep disagreements open with their evidence and reasons.
4. Stop after round 2. If authorized high-severity fixes are made afterward, label them **changed after last review; not re-reviewed**. Do not imply the earlier verdict covers those edits.

Legacy single-file invocation remains supported:

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh manuscript.docx 1 /absolute/path/review
```

A single-file review covers that file only. Never present it as a full submission audit.

## Failure and reporting

Exit 2 denotes invalid inputs/preparation or a missing CLI; exit 3 denotes a failed, timed-out, empty, or invalid Codex response. Read `roundN-status.json` and the retained phase logs. No final success report is written on a model/validation failure. Existing completed reports are protected against silent overwrite. Use a fresh directory for an independent repeat, not to evade the two-round limit for one review cycle.

If Codex cannot run, provide the requested deliverable plus an explicit statement that independent Codex review is incomplete. Preserve completed preprocessing/tests. Do not substitute your review or a stub response for a live model result.

Report in the user's language: files/versions covered; round verdicts; fixed and unresolved findings with source locators; visual/page coverage and omissions; test evidence actually executed; and remaining live CLI checks. See [cli-validation.md](references/cli-validation.md) for reproducible tests and the R26 scope boundaries.
