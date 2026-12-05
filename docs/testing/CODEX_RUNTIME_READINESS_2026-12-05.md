# Codex runtime readiness and release handoff — 5 December 2026

## Observed blocker

A fresh direct `codex exec --sandbox read-only --ephemeral` synthetic probe
exited 1 before the requested response. The installed CLI is
`0.172.0-alpha.2`. Its runtime home is on a read-only filesystem; the project
directory is writable. `installation_id` is absent. Filesystem syscall tracing
was unavailable because the environment denies ptrace, so the exact failing
write is **not established locally**.

The upstream maintainer explains that Codex still writes initialization state
under its home even in ephemeral mode; moving SQLite and log directories alone
does not cover that state:
[openai/codex #51293, maintainer response](https://github.com/openai/codex/issues/51293#issuecomment-6103901396).
The issue is closed as not planned, not a published fix. This agrees with the
local storage observations but does not constitute a traced local syscall.

## What changed in the repository

- `runtime_check.py` inspects storage and reports `BLOCKED_RUNTIME_HOME`,
  `UNVERIFIED_RUNTIME_HOME`, or `LIVE_PROBE_REQUIRED`. It does not read credential
  contents, change config, alter mounts, or claim a live model PASS.
- The review runner recognizes the matching startup error and preserves
  structured runtime diagnostics in `roundN-status.json`. It still returns
  failure with `codex_reviewed=false`, without creating final review reports.
- The combined integration case now exercises the journal profile through
  20 documents in supported formats, 17 visual assets, real Office/PDF rendering, cross-file
  checks, seven fake CLI invocations per round, both rounds and split exports.
  The synthetic journal case correctly remains `INCOMPLETE` where scientific
  evidence was not assessed. This is software integration, not live inference.

Inspect a prospective execution machine without submitting documents:

```bash
python3 .claude/skills/codex-review/scripts/runtime_check.py \
  --report /absolute/writable/path/runtime-inspection.json
```

Exit 2 means blocked storage. Exit 0 means the inspection ran, **not** that the
model or deployment passed. Read `status` and perform a live probe next. The
report path must be new, to avoid overwriting earlier evidence.

## Supported resolution requires an execution host

Use the intended user's normal, authorized Codex CLI installation on a machine
with writable runtime storage. A Windows WSL installation or an existing server
can serve this role after its access and capabilities are actually verified.
Authenticate through the CLI's ordinary sign-in on that machine. Do not copy
managed auth files, override protected runtime policy, disable the review
sandbox, or remount protected directories to force this cloud installation.
Check current official [CLI setup](https://developers.openai.com/codex/cli/)
and [non-interactive mode](https://developers.openai.com/codex/noninteractive/)
for the chosen installation.

The user selected their Windows machine through WSL as the target. See the
[Thai WSL2 setup guide](WSL_REVIEW_SETUP_TH.md). No remote execution connection,
confirmed installation directory or successful host probe is available yet.
Discovery of connected Sites did not identify a Paper Orchestra deployment;
those unrelated Sites are not deployment targets. Merge/deploy authorization
is already granted conditionally; access and acceptance evidence remain missing.

## Acceptance on the identified host

1. Check out the exact candidate commit from PR #2; keep the previous working
   release and dependency environment available for rollback. Install the
   existing review requirements and LibreOffice using the target's normal
   package management. Do not change the global managed configuration here.
2. Record `codex --version`, `codex login status`, runtime inspection and source
   hashes. Run all tests, with verified local R26 originals when available:

   ```bash
   R26_SOURCE_ROOT=/absolute/path/r26_read \
     python3 -m unittest discover -s tests/codex_review -v
   ```

   If original files are absent, omit the variable and record the eight skipped
   authentic-source cases. Do not call skipped cases passed.
3. Run a synthetic live prompt before using manuscripts:

   ```bash
   codex exec --sandbox read-only --skip-git-repo-check --ephemeral \
     'Synthetic readiness check only. Reply exactly READY. Do not use tools.'
   ```

   Require exit 0 and the actual model response; version/login success is not
   sufficient. No fake CLI may satisfy this step.
4. Run the real bundle workflow with `--journal-profile energy-technology`
   for an authorized versioned submission, including figures, tables, SI,
   response, original reviewer requests and dated comparison evidence. Inspect
   all prepared assets and the live report. Verify exact source evidence,
   negative cases, unknown evidence and all 17 criteria. Human declarations
   and unknown Recommendation choices remain pending, not model-filled.
5. Make authorized fixes and run round 2 in the same report directory. Confirm
   closure with current source evidence; compare sources before/after. A paper's
   supported REVISE/INCOMPLETE may be correct; acceptance concerns whether the
   system reports those states correctly, not forcing the paper to PASS.
6. Only after regression and live acceptance are complete, integrate PR #1 and
   PR #2 into `main` through the normal GitHub merge path (retarget PR #2 as
   necessary). Verify resulting file hashes. Install that exact merged commit
   at the confirmed target and rerun a live smoke test there. Record the target,
   deployed commit, result and rollback version before declaring deployment.

## Current outcome

The complete local suite passed **121/121 tests**, with zero failures, errors,
or skips, in 20.239 seconds. This includes the eight authentic R26 source cases
and ten new runtime/profile integration cases. Python compilation, shell syntax
and whitespace checks passed. The machine-readable record is
[`runtime-integration-tests-2026-12-05.json`](runtime-integration-tests-2026-12-05.json).

A fresh integrated run used exactly one synthetic text document containing:

> SYNTHETIC SOFTWARE TEST ONLY. This document contains no real research, personal data, or confidential information.

The actual CLI exited 1; the review runner exited 3, wrote
`status=failed`, `codex_reviewed=false` and `BLOCKED_RUNTIME_HOME`, and produced
no final scientific review or journal exports. This validates the failure
diagnostic on the installed CLI; it is **not successful live inference**.
An earlier attempt was interrupted by automatic approval review over possible
manuscript disclosure. Its payload was inspected, then the fully disclosed
synthetic-only fixture above was used successfully to reproduce the runtime
failure. No real manuscript was included in either live probe.

The managed-host runtime problem is **not repaired** by these code changes.
Live acceptance remains blocked and merge/deployment have not been performed.
This document is a concrete continuation path, not a deployment receipt.
