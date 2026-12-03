# Regression and live CLI validation

## Deterministic tests

From the repository root:

```bash
python3 -m unittest discover -s tests/codex_review -v
```

Without original R26 files, the authentic-original tests are explicitly skipped. All other tests use bounded reconstructed fixtures or a deliberately fake Codex process. The fake process validates command construction, image transport, structured output validation, timeout/failure handling, round limits, prior-finding closure, and false-PASS prevention. It does not model scientific judgment.

To additionally run original-file extraction/numeric checks:

```bash
R26_SOURCE_ROOT=/absolute/path/r26_read \
python3 -m unittest discover -s tests/codex_review -v
```

Expected source paths and SHA-256 hashes are in `tests/codex_review/fixtures/r26/provenance.json`; the original files are not committed. Do not replace them with reconstructed files and call the result original-file validation.

## Required live acceptance cases

Run with the real authenticated CLI on a machine whose runtime can initialize. Save version, command, source hashes, image coverage, logs, original model outputs and final reports.

| Case | Acceptance criterion | What automated tests establish |
|---|---|---|
| Full bundle round 1 | Model reads all intended documents and traces source-backed cross-file findings | All files retain identity; every prepared image is dispatched; schemas/locators validated |
| Current Figure 5 | Inspect actual current image and explain gated QOCY versus ungated hatched 300°C bars, including the caption qualification | Current image is selected; deleted predecessor excluded; bytes/hashes verified |
| Figure 8 | Read LSH/LSD/CP and reconcile with an explicitly approved key or request one | Asset is included; a canonical LP/LS/CH key is not invented |
| Rendered pages | Inspect real page images for clipping, alignment, glyphs and cross-reference drift | Real page rendering and counts succeed; omitted/failed pages block PASS |
| R1.7 H/C | Identify 0.65 vs 0.617 and 0.28 vs 0.254 without confusing analytical bases | Deterministic defects and corrected rounding controls pass |
| SI S12 replication | Distinguish 3 per condition from 150 total and analytical replication | Declared-source comparisons and total calculation pass |
| Reviewer responses | Evaluate adequacy against original requests, actual changes and available evidence | Coverage/traceability structure is enforced; substantive adequacy is not certified |
| Round 2 | Re-read changed bytes and explicitly close or retain every prior issue | Matching bundle/roles, structured current closure evidence and changed source hashes for fixed findings are enforced |
| Unavailable image/model | Return INCOMPLETE or fail, never manufacture an independent PASS | Failure and false-PASS regressions pass with injected failures |
| Real environment | Exercise supported CLI flags, schema/image transport, read-only behavior, authentication and timeout behavior | Local help/version/auth can be checked separately; fake process is insufficient |

For native page/line certification, obtain the final clean submission PDF and compare response locators against that exact hash. Existing R26 marked files contain paragraph-mark revisions, so their derivative accepted view remains a documented verification gap.

The current execution report under `docs/testing/` states exactly which tests ran and whether real CLI inference was possible. Do not copy its pass counts into future runs without executing them again.
