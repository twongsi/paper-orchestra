---
name: codex-review
description: Use when a document or presentation deliverable (docx, pptx, pdf, md, tex, qmd) has just been finished or revised and must be checked by an independent reviewer before it is handed to the user. Also use when the user says "ให้ Codex ตรวจ", "review with Codex", or asks for a second-opinion review of a document.
---

# Codex Review

Independent review of a finished document by OpenAI Codex CLI, fix, one re-review, then a summary. Two rounds maximum.

**Core principle:** the reviewer is Codex, not you. If Codex cannot run, report that. Never present your own review as the Codex review.

## Setup (once per machine)

- Install: `npm i -g @openai/codex`
- Auth: on a local machine run `codex login` (ChatGPT account) or export an OpenAI API key in the shell environment. In a Claude Code cloud environment the key must be a Network secret for `api.openai.com` in the environment settings; without it round 1 fails with 401.
- Check: `codex login status`

## Workflow

1. **Round 1.** `bash .claude/skills/codex-review/scripts/codex_review.sh <file> 1 <report_dir>` where `report_dir` is the scratchpad directory. Read the report it prints.
2. **Fix.** Apply every high and medium finding to the document. Apply low findings when the fix is quick. If you disagree with a finding, leave it and record why for the summary.
3. **Round 2.** Same command with round `2`. This is the last round. Do not run a round 3, even if the verdict is still REVISE.
4. **Fix round-2 highs only**, then stop.
5. **Summary to the user**, in the user's language, in this shape:
   - Verdict round 1 → verdict round 2
   - Fixed: bullet per finding, one line each
   - Left open: bullet per finding, with the reason (disagree, out of scope, needs the user's input)
   - Paths of both report files

## If Codex fails

The script exits with code 2 (not installed, file missing) or 3 (codex exec failed, usually auth). Tell the user which, quote the last error line, and finish the deliverable without a Codex review. Say plainly that it was not reviewed by Codex.

## Common mistakes

| Mistake | Instead |
|---|---|
| Reviewing the document yourself and calling it a Codex review | Run the script; if it fails, say so |
| Running a third round because round 2 said REVISE | Stop at two rounds, list what is open |
| Fixing only what is easy | Every high and medium finding gets fixed or an explicit reason |
| Passing a .docx or .pptx path to Codex directly | The script converts to text; always go through the script |
