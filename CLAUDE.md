# Project rules

- After finishing or revising a document or submission deliverable, use `.claude/skills/codex-review/SKILL.md` for independent Codex review. Review Manuscript, SI, Tables, Figures and Response to Reviewers as one explicit versioned bundle when they belong to the same submission.
- Include rendered-page and active-figure coverage. Keep deterministic/preparation results, fake-CLI transport tests, and live Codex judgments separate. Never claim an independent PASS when Codex failed or coverage is incomplete.
- Preserve original files and source provenance. Limit a review cycle to round 1 and one re-review; label later edits as not re-reviewed. Do not publish private source files in regression fixtures.
- For Energy Technology criteria, add `--journal-profile energy-technology` to the existing review command and read `.claude/skills/codex-review/references/energy-technology.md`. Keep importance and novelty distinct, cite supplied comparison evidence, and leave personal declarations for the human reviewer. The captured Recommendation dropdown is incomplete; never invent choices or turn an internal PASS into an editorial acceptance.
