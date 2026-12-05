"""Non-secret runtime diagnostics and failure integration; no real model inference."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / ".claude/skills/codex-review/scripts"
sys.path.insert(0, str(SCRIPTS))
import runtime_check
import test_runner as runner_helpers


class RuntimeDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_readonly_mount_is_blocked_even_if_access_check_says_writable(self):
        with mock.patch.object(runtime_check.os, "statvfs", return_value=SimpleNamespace(f_flag=os.ST_RDONLY)), \
             mock.patch.object(runtime_check.os, "access", return_value=True):
            result = runtime_check.inspect_runtime_home(self.root)
        self.assertEqual(result["status"], "BLOCKED_RUNTIME_HOME")
        self.assertFalse(result["live_inference_tested"])

    def test_writable_storage_is_not_a_live_pass(self):
        with mock.patch.object(runtime_check.os, "statvfs", return_value=SimpleNamespace(f_flag=0)), \
             mock.patch.object(runtime_check.os, "access", return_value=True):
            result = runtime_check.inspect_runtime_home(self.root)
        self.assertEqual(result["status"], "LIVE_PROBE_REQUIRED")

    def test_missing_home_does_not_create_or_authenticate(self):
        target = self.root / "not-created"
        result = runtime_check.inspect_runtime_home(target)
        self.assertEqual(result["status"], "UNVERIFIED_RUNTIME_HOME")
        self.assertFalse(target.exists())

    def test_no_credential_read_or_configuration_change(self):
        (self.root / "auth.json").write_text("SECRET_SENTINEL")
        (self.root / "config.toml").write_text("CONFIG_SENTINEL")
        with mock.patch.object(Path, "read_text", side_effect=AssertionError("No file contents should be read")):
            result = runtime_check.inspect_runtime_home(self.root)
        self.assertNotIn("SENTINEL", json.dumps(result))
        self.assertEqual((self.root / "config.toml").read_text(), "CONFIG_SENTINEL")

    def test_unknown_mount_metadata_does_not_become_readonly(self):
        with mock.patch.object(runtime_check.os, "statvfs", side_effect=OSError("unavailable")), \
             mock.patch.object(runtime_check.os, "access", return_value=True):
            result = runtime_check.inspect_runtime_home(self.root)
        self.assertIsNone(result["mount_readonly"])
        self.assertEqual(result["status"], "LIVE_PROBE_REQUIRED")

    def test_failure_classifier_requires_startup_and_filesystem_signals(self):
        log = self.root / "run.log"
        for text in ("FAKE transport failure", "Read-only file system during document reading", "failed to initialize in-process app-server client: different error"):
            log.write_text(text)
            self.assertIsNone(runtime_check.diagnose_startup_failure(log, self.root))

    def test_classification_does_not_copy_log_secrets_or_claim_exact_syscall(self):
        log = self.root / "run.log"
        log.write_text("SECRET_SENTINEL\nfailed to initialize in-process app-server client: Read-only file system (os error 30)\n")
        result = runtime_check.diagnose_startup_failure(log, self.root)
        self.assertEqual(result["failure_category"], "runtime_initialization_read_only")
        self.assertNotIn("SECRET_SENTINEL", json.dumps(result))
        self.assertFalse(result["exact_failing_syscall_observed"])

    def test_missing_log_is_not_diagnosed(self):
        self.assertIsNone(runtime_check.diagnose_startup_failure(self.root / "absent", self.root))


class RuntimeFailureIntegrationTests(unittest.TestCase):
    setUp = runner_helpers.RunnerTests.setUp
    make_manifest = runner_helpers.RunnerTests.make_manifest
    text = runner_helpers.RunnerTests.text
    run_cli = runner_helpers.RunnerTests.run_cli
    status = runner_helpers.RunnerTests.status
    assert_no_final = runner_helpers.RunnerTests.assert_no_final

    def test_startup_failure_records_diagnosis_and_no_false_final(self):
        source = self.text()
        self.make_manifest([{"id": "MS", "role": "manuscript", "path": str(source)}])
        result = self.run_cli("--journal-profile", "energy-technology", mode="runtime-readonly")
        self.assertEqual(result.returncode, 3)
        self.assert_no_final()
        status = self.status()
        self.assertFalse(status["codex_reviewed"])
        self.assertEqual(status["runtime_diagnostics"]["failure_category"], "runtime_initialization_read_only")
        self.assertFalse((self.report / "journal-author-report-round1.md").exists())


if __name__ == "__main__":
    unittest.main()
