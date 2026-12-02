#!/usr/bin/env bash
# Ask Codex CLI to review one finished document or presentation.
# Usage: bash codex_review.sh <file> <round: 1|2> [report_dir]
# Writes <report_dir>/codex-review-round<N>.md and prints its path.
set -euo pipefail

FILE="${1:?usage: codex_review.sh <file> <round> [report_dir]}"
ROUND="${2:?usage: codex_review.sh <file> <round> [report_dir]}"
REPORT_DIR="${3:-${TMPDIR:-/tmp}/codex-review}"
mkdir -p "$REPORT_DIR"

command -v codex >/dev/null 2>&1 || { echo "ERROR: codex CLI not found. Install: npm i -g @openai/codex" >&2; exit 2; }
[ -f "$FILE" ] || { echo "ERROR: file not found: $FILE" >&2; exit 2; }
LOGIN_STATUS="$(codex login status </dev/null 2>&1 || true)"
if printf '%s' "$LOGIN_STATUS" | grep -qi "not logged in"; then
  echo "ERROR: codex is not logged in. Run 'codex login' or set an OpenAI API key (cloud: Network secret for api.openai.com)." >&2
  exit 3
fi
# Codex retries network errors indefinitely; cap a review at CODEX_TIMEOUT seconds (default 15 min).
CODEX_TIMEOUT="${CODEX_TIMEOUT:-900}"

# Codex reads files itself, so give it plain text. Convert binary formats first.
WORK="$(mktemp -d "$REPORT_DIR/work.XXXXXX")"
BASE="$(basename "$FILE")"
case "${FILE##*.}" in
  docx) pandoc "$FILE" -t gfm -o "$WORK/$BASE.md" ;;
  pptx) python3 - "$FILE" "$WORK/$BASE.md" <<'PY'
import sys
from pptx import Presentation
prs = Presentation(sys.argv[1])
with open(sys.argv[2], "w", encoding="utf-8") as out:
    for i, slide in enumerate(prs.slides, 1):
        out.write(f"\n## Slide {i}\n")
        for shape in slide.shapes:
            if shape.has_text_frame:
                for p in shape.text_frame.paragraphs:
                    t = "".join(r.text for r in p.runs).strip()
                    if t:
                        out.write(f"- {t}\n")
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            out.write(f"\nNotes: {slide.notes_slide.notes_text_frame.text.strip()}\n")
PY
        ;;
  pdf)  pdftotext -layout "$FILE" "$WORK/$BASE.txt" ;;
  *)    cp "$FILE" "$WORK/$BASE" ;;
esac

OUT="$REPORT_DIR/codex-review-round${ROUND}.md"
PREV=""
if [ "$ROUND" != "1" ] && [ -f "$REPORT_DIR/codex-review-round1.md" ]; then
  cp "$REPORT_DIR/codex-review-round1.md" "$WORK/previous-review.md"
  PREV="A previous review is in previous-review.md. First state which of its findings are now fixed, then report anything new or still open."
fi

read -r -d '' PROMPT <<EOP || true
You are an independent reviewer. Review the document in this directory (not previous-review.md) as a demanding reader would.
Check: factual and numerical consistency, logical structure and flow, unsupported or overstated claims, missing sections a reader expects, clarity and wording, formatting problems, and language errors (the document may be in Thai or English; review in the document's language).
Do not rewrite the document. Report findings only.
$PREV
Output format, exactly:
# Codex review, round ${ROUND}
## Verdict
PASS or REVISE (one word, then one sentence why)
## Findings
Numbered list. Each item: [severity: high|medium|low] [location: section/slide/page] problem, then "Fix:" and a concrete suggestion.
## Strengths
Two to four bullets.
EOP

timeout "$CODEX_TIMEOUT" codex exec --sandbox read-only -C "$WORK" --skip-git-repo-check --ephemeral --color never \
  -o "$OUT" "$PROMPT" </dev/null >"$REPORT_DIR/codex-round${ROUND}.log" 2>&1 \
  || { echo "ERROR: codex exec failed (see $REPORT_DIR/codex-round${ROUND}.log). Check auth: codex login status" >&2; tail -20 "$REPORT_DIR/codex-round${ROUND}.log" >&2; exit 3; }

echo "$OUT"
