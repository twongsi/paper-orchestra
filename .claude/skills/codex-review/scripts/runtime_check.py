#!/usr/bin/env python3
"""Inspect Codex runtime storage without changing settings or reading credentials."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path


def inspect_runtime_home(home=None):
    root = Path(home) if home is not None else Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
    result = {"runtime_home": str(root), "exists": root.is_dir(),
              "mount_readonly": None, "writable_access": os.access(root, os.W_OK),
              "installation_id_exists": (root / "installation_id").is_file(),
              "credential_contents_read": False, "configuration_changed": False,
              "live_inference_tested": False, "exact_failing_syscall_observed": False}
    try:
        result["mount_readonly"] = bool(os.statvfs(root).f_flag & os.ST_RDONLY)
    except (AttributeError, OSError):
        pass
    if result["mount_readonly"] is True:
        result.update(status="BLOCKED_RUNTIME_HOME", reason="Codex runtime home is on a read-only filesystem.")
    elif not result["exists"]:
        result.update(status="UNVERIFIED_RUNTIME_HOME", reason="Runtime home is absent; initialize the supported CLI normally on the intended machine.")
    elif not result["writable_access"]:
        result.update(status="BLOCKED_RUNTIME_HOME", reason="Current process lacks write access to Codex runtime home.")
    else:
        result.update(status="LIVE_PROBE_REQUIRED", reason="Storage checks alone do not establish authentication, inference, or review readiness.")
    result["next_action"] = "Use an authorized Codex installation on the intended execution machine with writable runtime storage; retain the review sandbox and run a synthetic live probe before any manuscript review."
    return result


def diagnose_startup_failure(log_path, home=None):
    """Recognize only this observed startup error; do not expose arbitrary log text."""
    try:
        with Path(log_path).open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(0, stream.tell() - 65536))
            tail = stream.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    if "failed to initialize in-process app-server client" not in tail or "Read-only file system" not in tail:
        return None
    result = inspect_runtime_home(home)
    result["failure_category"] = "runtime_initialization_read_only"
    result["observed_error"] = "failed to initialize in-process app-server client: Read-only file system"
    result["live_probe_failed_before_model_output"] = True
    result["note"] = "The observed storage state is consistent with this startup failure; the exact failing write was not traced. Relocating only SQLite/log paths does not relocate all runtime state."
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Write a new JSON diagnostic file; refuse overwrite")
    args = parser.parse_args(argv)
    result = inspect_runtime_home()
    result["checked_at_utc"] = datetime.now(timezone.utc).isoformat()
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open("x", encoding="utf-8") as output:
            output.write(encoded)
    print(encoded, end="")
    return 2 if result["status"].startswith("BLOCKED") else 0


if __name__ == "__main__":
    raise SystemExit(main())
