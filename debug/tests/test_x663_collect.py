#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
import json
import os
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent / "x663-collect"
MOCK = HERE / "adb-mock"
SERIAL = "X663TEST0001"


def load_tool_module():
    loader = SourceFileLoader("x663_collect_under_test", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="x663-collect-test-")
        self.base = Path(self.tmp.name)
        self.state = self.base / "state"
        self.state.mkdir()
        self.out = self.base / "captures"
        self.write_state({})

    def tearDown(self):
        self.tmp.cleanup()

    def write_state(self, config):
        (self.state / "config.json").write_text(json.dumps(config), encoding="utf-8")
        for name in ("calls.log", "polls", "connections"):
            path = self.state / name
            if path.exists():
                path.unlink()

    def run_tool(self, *args, timeout=60, stdin_text=None):
        env = os.environ.copy()
        env["MOCK_ADB_STATE"] = str(self.state)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        argv = [str(TOOL), "--adb", str(MOCK), "-o", str(self.out)] + [str(item) for item in args]
        return subprocess.run(
            argv,
            input=stdin_text,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            env=env,
        )

    def captures(self, prefix=""):
        if not self.out.exists():
            return []
        return sorted(path for path in self.out.iterdir()
                      if path.is_dir() and path.name.startswith(prefix))

    def only_capture(self, prefix=""):
        entries = self.captures(prefix)
        self.assertEqual(len(entries), 1, entries)
        return entries[0]

    def metadata(self, capture):
        return json.loads((capture / "metadata.json").read_text(encoding="utf-8"))

    def issues(self, capture):
        return (capture / "issues.log").read_text(encoding="utf-8")

    def calls(self):
        path = self.state / "calls.log"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    def verify_manifest(self, capture):
        lines = (capture / "manifest.sha256").read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines)
        for line in lines:
            digest, rel = line.split("  ", 1)
            target = capture / rel
            self.assertTrue(target.exists(), rel)
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            self.assertEqual(digest, actual, rel)

    def test_no_device_exits_three(self):
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("no usable device", result.stderr)

    def test_unauthorized_exits_three(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tunauthorized usb:1-1"]}})
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("unauthorized", result.stderr)

    def test_offline_exits_three(self):
        self.write_state({"devices": {"lines": [SERIAL + "\toffline usb:1-1"]}})
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 3, result.stderr)

    def test_multiple_devices_exits_four(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice", "X663TEST0002\tdevice"]}})
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 4, result.stderr)
        self.assertIn("multiple devices", result.stderr)

    def test_serial_selects_one_of_multiple(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice", "X663TEST0002\tdevice"]}})
        result = self.run_tool("-s", SERIAL, "booted")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("booted-")
        self.assertEqual(self.metadata(capture)["serial"], SERIAL)
        shell_calls = [call for call in self.calls() if len(call) > 1 and call[1] == SERIAL]
        self.assertTrue(shell_calls)

    def test_booted_capture_full(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice product:X663 model:Infinix_X663"]}})
        result = self.run_tool("booted", "--bugreport", "--archive")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("booted-")
        meta = self.metadata(capture)
        self.assertEqual(meta["state"], "complete")
        self.assertEqual(meta["serial"], SERIAL)
        self.assertFalse(meta["interrupted"])
        self.assertGreater(meta["counts"]["commands"], 10)
        for name in ("metadata.json", "capture-scope.txt", "device.txt", "issues.log",
                     "commands.log", "manifest.sha256", "manifest.summary", "access.json",
                     "snapshot/getprop.txt", "snapshot/logcat-all.txt", "snapshot/dmesg.txt",
                     "snapshot/pstore/console-ramoops-0.txt", "bugreport/bugreport.status"):
            self.assertTrue((capture / name).exists(), name)
        self.verify_manifest(capture)
        status = (capture / "bugreport/bugreport.status").read_text(encoding="utf-8")
        self.assertIn("code=0", status)
        self.assertTrue((capture / "bugreport/bugreport-mock.zip").exists())
        archive = Path(str(capture) + ".tar.gz")
        self.assertTrue(archive.exists())
        with tarfile.open(archive, "r:gz") as tar:
            names = tar.getnames()
        self.assertIn(capture.name + "/metadata.json", names)
        self.assertEqual(stat.S_IMODE(os.stat(capture).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(capture / "metadata.json").st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(archive).st_mode), 0o600)

    def test_missing_files_recorded_absent(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice"]}})
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("booted-")
        self.assertTrue((capture / "snapshot/last-kmsg.txt.absent").exists())
        self.assertNotIn("ERROR", self.issues(capture))

    def test_permission_denied_recorded(self):
        self.write_state({
            "devices": {"lines": [SERIAL + "\tdevice"]},
            "shell": {"cat /proc/last_kmsg": {
                "code": 1,
                "err": "cat: /proc/last_kmsg: Permission denied\n",
            }},
        })
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("booted-")
        self.assertTrue((capture / "snapshot/last-kmsg.txt.failed").exists())
        self.assertIn("Permission denied", (capture / "snapshot/last-kmsg.txt.failed").read_text(encoding="utf-8"))
        self.assertIn("optional_command_failed", self.issues(capture))

    def test_booted_without_root_warns(self):
        self.write_state({
            "devices": {"lines": [SERIAL + "\tdevice"]},
            "props": {"ro.debuggable": "0"},
            "id": "uid=2000(shell) gid=2000(shell)",
        })
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("booted-")
        issues = self.issues(capture)
        self.assertIn("root_unavailable", issues)
        self.assertIn("root_only_evidence_skipped", issues)
        self.assertFalse((capture / "snapshot/last-kmsg.txt").exists())

    def test_timeout_recorded(self):
        module = load_tool_module()
        capture = module.Capture(str(self.out), "booted", SERIAL, "host")
        runner = module.Runner(sys.executable, SERIAL, capture, 1)
        code, _out, err, elapsed = runner.exec(
            [sys.executable, "-c", "import time; time.sleep(10)"], timeout=1)
        self.assertEqual(code, 124)
        self.assertLess(elapsed, 8)
        self.assertIn(b"timeout", err)
        self.assertIn("command_timeout", Path(capture.dir, "issues.log").read_text(encoding="utf-8"))
        self.assertEqual(capture.errors, 1)
        capture.finalize()

    def test_missing_adb_binary(self):
        result = self.run_tool("--adb", str(self.base / "not-adb"), "booted")
        self.assertEqual(result.returncode, 5, result.stderr)
        self.assertIn("adb not found", result.stderr)

    def test_output_path_is_file(self):
        blocked = self.base / "blocked"
        blocked.write_text("x", encoding="utf-8")
        env = os.environ.copy()
        env["MOCK_ADB_STATE"] = str(self.state)
        result = subprocess.run(
            [str(TOOL), "--adb", str(MOCK), "-o", str(blocked), "booted"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(result.returncode, 5, result.stderr)
        self.assertIn("cannot create", result.stderr)

    def test_splash_captures_recovery(self):
        self.write_state({
            "devices": {"lines": [SERIAL + "\tdevice"]},
            "props": {"ro.bootmode": "recovery"},
            "recovery": True,
            "present": ["/tmp/recovery.log"],
        })
        result = self.run_tool("splash", "--yes", "--wait", "2", "--archive")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("splash-")
        meta = self.metadata(capture)
        self.assertEqual(meta["state"], "recovery-captured")
        self.assertTrue((capture / "pre-reboot/getprop.txt").exists())
        self.assertTrue((capture / "recovery/tmp_recovery.log").exists())
        paths = json.loads((capture / "recovery/paths.json").read_text(encoding="utf-8"))
        present = [item["path"] for item in paths if item["present"]]
        self.assertEqual(present, ["/tmp/recovery.log"])
        self.assertTrue((capture / "reboot-command.txt").exists())
        self.verify_manifest(capture)

    def test_splash_declines_reboot(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice"]}})
        result = self.run_tool("splash", "--wait", "1", stdin_text="n\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("splash-")
        self.assertEqual(self.metadata(capture)["state"], "reboot-declined")
        self.assertFalse((capture / "reboot-command.txt").exists())
        reboot_calls = [call for call in self.calls() if "reboot" in call]
        self.assertEqual(reboot_calls, [])

    def test_splash_without_device_waits(self):
        result = self.run_tool("splash", "--wait", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("splash-")
        self.assertEqual(self.metadata(capture)["state"], "recovery-not-detected")
        self.assertIn("recovery_adb_not_detected", self.issues(capture))

    def test_bootloop_reconnects(self):
        self.write_state({
            "devices": {"sequence": [
                [],
                [SERIAL + "\tdevice"],
                [],
                [SERIAL + "\tdevice"],
            ]},
            "boot_ids": ["boot-a", "boot-b"],
        })
        result = self.run_tool("bootloop", "--poll", "0.05", "--duration", "8", "--archive",
                               timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr)
        capture = self.only_capture("bootloop-")
        meta = self.metadata(capture)
        self.assertEqual(meta["session_count"], 2)
        self.assertEqual(len(meta["sessions"]), 2)
        sessions = sorted(path.name for path in capture.iterdir() if path.name.startswith("session-"))
        self.assertEqual(len(sessions), 2)
        issues = self.issues(capture)
        self.assertIn("disconnected", issues)
        self.assertIn("duration_reached", issues)
        self.verify_manifest(capture)

    def test_bootloop_multiple_requires_serial(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice", "X663TEST0002\tdevice"]}})
        result = self.run_tool("bootloop", "--duration", "1")
        self.assertEqual(result.returncode, 4, result.stderr)
        capture = self.only_capture("bootloop-")
        self.assertEqual(self.metadata(capture)["state"], "failed")
        self.assertTrue((capture / "manifest.sha256").exists())

    def test_bootloop_interrupt_keeps_evidence(self):
        env = os.environ.copy()
        env["MOCK_ADB_STATE"] = str(self.state)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.Popen(
            [str(TOOL), "--adb", str(MOCK), "-o", str(self.out), "bootloop", "--poll", "0.1"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        time.sleep(0.8)
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 130, err)
        self.assertIn("interrupted", err)
        capture = self.only_capture("bootloop-")
        meta = self.metadata(capture)
        self.assertTrue(meta["interrupted"])
        self.assertEqual(meta["state"], "interrupted")
        self.assertTrue((capture / "manifest.sha256").exists())
        self.assertIn("interrupted_by_user", self.issues(capture))

    def test_second_capture_gets_suffix(self):
        module = load_tool_module()
        first = module.unique_dir(str(self.out), "booted-x")
        os.makedirs(first)
        second = module.unique_dir(str(self.out), "booted-x")
        self.assertEqual(os.path.basename(second), "booted-x-2")

    def test_cleanup_dry_run_keeps_captures(self):
        older = self.out / "bootloop-20260101-000000"
        newer = self.out / "booted-20260102-000000"
        older.mkdir(parents=True)
        newer.mkdir(parents=True)
        (older / "a.txt").write_text("a", encoding="utf-8")
        (newer / "b.txt").write_text("b", encoding="utf-8")
        archive = Path(str(older) + ".tar.gz")
        archive.write_text("archive", encoding="utf-8")
        os.utime(older, (1000, 1000))
        os.utime(newer, (2000, 2000))
        result = self.run_tool("cleanup", "--keep", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("dry run", result.stdout)
        self.assertIn("1 archive", result.stdout)
        self.assertTrue(older.exists())
        self.assertTrue(newer.exists())
        self.assertTrue(archive.exists())
        result = self.run_tool("cleanup", "--keep", "1", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(older.exists())
        self.assertTrue(newer.exists())
        self.assertFalse(archive.exists())

    def test_cleanup_never_runs_implicitly(self):
        self.write_state({"devices": {"lines": [SERIAL + "\tdevice"]}})
        capture = self.out / "bootloop-20260101-000000"
        capture.mkdir(parents=True)
        (capture / "a.txt").write_text("a", encoding="utf-8")
        result = self.run_tool("booted")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(capture.exists())
        result = self.run_tool("cleanup")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(capture.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
