# R26 regression evidence and reconstructed examples

`provenance.json` records twelve cases independently checked against original
R26 DOCX files, actual embedded figure bytes, and a prior derived accepted-text
PDF. It preserves original basenames, SHA-256 values, short excerpts, and precise
locators. It does not distribute the original documents or figure binaries.

`cases.json` contains bounded values for deterministic regression checks.
`test_r26_regressions.py` creates miniature DOCX and PNG inputs in a temporary
directory using python-docx, lxml-backed OOXML, and Pillow. These generated files
are explicitly **reconstructed test fixtures**, not original R26 submissions.
Corrected variants are synthetic software controls, not approved paper edits.

## Test coverage

The public suite exercises the two stale response H/C values, legitimate rounding,
seven ash display discrepancies, the raw rice-husk closure and its rounding bound,
the distinction between per-condition and total sample counts, analytical-basis
mismatches, ambiguous selectors, table agreement, accepted tracked text/images,
and packaging of all five requested document roles.

Optional tests read authentic originals from `R26_SOURCE_ROOT`. They verify the
recorded source hashes before extraction, run the real numerical cases, compare
all 429 main-table cells, and check the eight current manuscript images and the
current Figure 5 source hash. Unsupported paragraph-mark revisions remain an
explicit acceptance/rendering gap. Source files are never modified.

```bash
python3 -m unittest discover -s tests/codex_review -p test_r26_regressions.py -v

# Optional: point at the existing private r26_read directory.
R26_SOURCE_ROOT=/path/to/r26_read \
  python3 -m unittest discover -s tests/codex_review -p test_r26_regressions.py -v
```

An optional source-hash mismatch fails rather than silently treating a different
revision as R26. Without the environment variable, authentic-file tests are
reported as skipped; their success must not be inferred from reconstructed tests.

## What these passing tests do not establish

- They do not establish that live Codex visually recognizes Figure 5's mixed
  gated/ungated labels or Figure 8's abbreviation issue. Packaging an image is
  distinct from reviewing its content.
- They do not establish an approved LP/LS/CH abbreviation key. The observed
  Figure 8 labels are LSH/LSD/CP; replacements require an approved naming map.
- They do not resolve the original Singh publication's numerical mapping.
- They do not certify final native-clean pagination. The known line drift was
  verified against a derived accepted-text render, not a final Word export.
- They do not establish reviewer-response adequacy, independent model
  reproducibility, or successful real Codex CLI authentication and execution.

Record those as separate live-Codex/manual acceptance checks in the test report.
