# Codex Review release and deployment handoff

## Current release status

Update, 5 December 2026: the user again authorizes merge and deployment only
after all tests and live integration pass. The Energy Technology profile is
stacked in PR #2. See [runtime readiness](CODEX_RUNTIME_READINESS_2026-12-05.md)
for the current environment diagnosis, runtime inspection command and the next
execution-host steps. Runtime diagnostics improve failure reporting; they do
not make this managed runtime writable or complete live acceptance.

The user has now selected Windows through WSL as the target. Follow the
[WSL2 setup guide in Thai](WSL_REVIEW_SETUP_TH.md); the machine is not yet
connected or verified. Historical target-unknown statements below describe
the 3 December investigation, not a new request for deployment permission.

As of 3 December 2026 (Asia/Bangkok), the user authorizes merge and deployment **after testing and integration pass**. That authorization supersedes the earlier instruction to keep the work unmerged. It does not turn a blocked test into a pass. Live Codex acceptance and identification of the intended deployment runtime remain prerequisites; this document records instructions, not a completed release.

The managed environment reports `codex-cli 0.172.0-alpha.2` and authenticated ChatGPT login, but real execution fails before model output:

```text
failed to initialize in-process app-server client: Read-only file system (os error 30)
```

See the [latest integration report](CODEX_REVIEW_INTEGRATION_REPORT_2026-12-03.md) and [recorded integration/runtime evidence](codex-review-integration-evidence-2026-12-03.json). The [related upstream report, openai/codex #51293](https://github.com/openai/codex/issues/51293), describes the same initialization failure in a managed container; it is not evidence of a working fix. Consult the [official configuration reference](https://developers.openai.com/codex/config-reference/) for the actual target installation. Use a supported, authenticated runtime whose state directories work normally. Do not copy protected authentication, change protected configuration, or weaken the review sandbox to force execution.

## Deployment scope and destination

This change is a repository-scoped skill at `.claude/skills/codex-review`, with invocation guidance in `CLAUDE.md`. Deploying it means making the verified files available in the **intended persistent working checkout** and exercising them there. No target host, installation path, production URL, or deployment workflow is identified in this repository. Repository and connected Sites discovery did not establish an existing Paper Orchestra deployment. Select the actual runtime and retain its existing access settings before installation; do not create an unrelated hosting project.

The optional Streamlit application is documented separately in [frontend/README.md](../../frontend/README.md). It launches `paper_writing_cli.py`; it does not automatically invoke Codex Review. Updating the skill therefore does not add review to the web generation flow. GitHub source publication, skill installation, and any frontend deployment are separate outcomes.

## Prepare a pinned checkout

Requirements: Git, Python 3.10+, LibreOffice (`soffice`) for Office page rendering, the review dependencies below, and a working authenticated Codex CLI. Keep original documents and generated review evidence outside the public repository. Use the machine's existing authorized authentication.

From an existing repository checkout, replace the example values with the actual candidate commit and an unused destination. An isolated worktree preserves other working files:

```bash
review_candidate_sha='REPLACE_WITH_FULL_CANDIDATE_COMMIT'
review_checkout='/absolute/path/paper-orchestra-release'
git fetch origin
git worktree add --detach "$review_checkout" "$review_candidate_sha"
cd "$review_checkout"
git rev-parse HEAD
git status --porcelain
git diff --exit-code "$review_candidate_sha" -- .claude/skills/codex-review CLAUDE.md tests/codex_review

python3 -m venv /absolute/path/codex-review-venv
source /absolute/path/codex-review-venv/bin/activate
python -m pip install -r .claude/skills/codex-review/scripts/requirements.txt
python --version
soffice --version
codex --version
codex login status
codex exec --help
```

Record the full commit, clean source state, dependency versions, and CLI version in the new execution record. Hash the original inputs before execution and compare them afterward; the prepared `bundle.json` also records source and asset hashes. For authentic R26, the expected original hashes are in [provenance.json](../../tests/codex_review/fixtures/r26/provenance.json). A filename match alone is insufficient.

## Run fresh regression and live acceptance

Run the suite on the pinned commit and retain its output and exit status:

```bash
python -m unittest discover -s tests/codex_review -v
```

With the existing private R26 originals available, use this command instead:

```bash
R26_SOURCE_ROOT=/absolute/path/r26_read \
python -m unittest discover -s tests/codex_review -v
```

Without that variable, authentic-original cases are explicitly skipped. Record fresh counts rather than copying a prior report. Reconstructed fixtures and fake-CLI transport tests establish program behavior; neither establishes live scientific or visual judgment.

Create a versioned manifest covering Manuscript, SI, Tables, Figures, and Response to Reviewers using [bundle-format.md](../../.claude/skills/codex-review/references/bundle-format.md). Include original reviewer comments when available. Use an appropriately authorized document bundle and a new evidence directory. Prepare first, then inspect the generated coverage and rendering gaps:

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh \
  --manifest /absolute/path/bundle.json --round 1 \
  --report-dir /absolute/path/review-acceptance --prepare-only
```

Then run the real CLI, leaving the runner's `--sandbox read-only` behavior intact:

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh \
  --manifest /absolute/path/bundle.json --round 1 \
  --report-dir /absolute/path/review-acceptance \
  --image-batch-size 6 --timeout 900
```

Inspect `round1-status.json`, `codex-review-round1.json`, its Markdown report, and the retained phase logs/model outputs. Verify that every intended source and prepared page/figure is represented, quotations and comparisons refer to the correct versions, and no model failure is represented as success. Exercise the [live acceptance cases](../../.claude/skills/codex-review/references/cli-validation.md), including Figure 5, Figure 8, rendered-page defects, reviewer-response adequacy, and source-backed cross-file findings. Authentic R26 contains known defects and revision/rendering gaps: correct `REVISE` or `INCOMPLETE` findings are expected where appropriate. Do not alter scientific data to obtain `PASS`.

After authorized corrections, update the manifest to the revised files while retaining bundle ID, document IDs, roles, and the report directory. A completed round 1 is required:

```bash
bash .claude/skills/codex-review/scripts/codex_review.sh \
  --manifest /absolute/path/bundle.json --round 2 \
  --report-dir /absolute/path/review-acceptance \
  --image-batch-size 6 --timeout 900
```

Confirm that every prior finding is explicitly resolved or retained using current evidence, with changed cited source bytes for findings marked fixed. Check source hashes again. Preserve incomplete coverage and unresolved issues. Stop after round 2; later changes must be labeled not re-reviewed. A blocked CLI, absent model output, or false-PASS discrepancy leaves live acceptance incomplete regardless of regression results.

## Release, verify, and roll back

Once the software regressions and live acceptance pass, merge through the repository's normal review process. Record the resulting full commit. If the merge changes tested implementation files, rerun the affected acceptance before installation. In the identified persistent target, install the verified commit and review dependencies, verify the deployed file hashes against the accepted tree, and run preparation plus a live review smoke test there. Retain command output, source/asset hashes, coverage, model outputs, and the target path/version as the deployment record. Do not claim deployment from a merge or a local server start alone.

Before replacing an existing installation, record its actual previous verified commit and dependency environment. Roll back by restoring that known version in the target's normal deployment mechanism; retain the failed release's evidence. If a source rollback is needed, use a new `git revert` commit: revert a squash commit normally, or use `git revert -m 1` only for a verified merge commit whose first parent is the intended base. Review and test the revert, then deploy that resulting commit. Do not force-push shared history or invent a previous successful release.

For a separately requested frontend deployment, its local startup is `streamlit run frontend/app.py` after installing the root `requirements.txt`. Full generation additionally needs model/search credentials and `pdflatex`/`bibtex`; the frontend can send notification email on success. Its hosting, email side effects, and integration with the review skill require their own concrete acceptance scope. They are not implied by the skill release commands above.
