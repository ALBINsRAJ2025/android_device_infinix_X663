#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEBUG = HERE.parent
DEVICE = DEBUG.parent
LIB = DEBUG / "x663-loglib.sh"
MOCK = HERE / "device-mock"
SCRIPTS = [
    "x663-loglib.sh",
    "x663-logd-early.sh",
    "x663-logd.sh",
    "x663-logmirror.sh",
    "x663-logreport.sh",
    "x663-recovery-log.sh",
]
RC_FILES = [
    DEBUG / "x663-logd.rc",
    DEBUG / "x663-usb.rc",
    DEVICE / "recovery" / "root" / "init.recovery.mt6768.rc",
]
FORBIDDEN = [
    "0777",
    "chmod -R 0777",
    "fmask=0000",
    "dmask=0000",
    "mount -t vfat",
    "mmcblk1",
    "/proc/kmsg",
    "settings put",
    "adb_enabled",
    "development_settings_enabled",
    "rm -rf /data/local/tmp",
]
MOCK_COMMANDS = [
    "getprop",
    "dmesg",
    "logcat",
    "df",
    "ps",
    "getenforce",
    "restorecon",
    "settings",
    "mount",
    "sync",
]


class DeviceLoggingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="x663-devlog-")
        base = Path(self.tmp.name)
        self.root = base / "root"
        self.bin = base / "bin"
        self.props = base / "props"
        self.dmesg = base / "dmesg"
        self.mocklog = base / "mock.log"
        self.root.mkdir()
        self.bin.mkdir()
        for name in MOCK_COMMANDS:
            (self.bin / name).symlink_to(MOCK)
        self.write_fixtures()
        self.env = os.environ.copy()
        self.env.update({
            "PATH": str(self.bin) + ":" + self.env.get("PATH", "/usr/bin:/bin"),
            "X663_ROOT": str(self.root),
            "X663_LIB": str(LIB),
            "MOCK_PROPS": str(self.props),
            "MOCK_DMESG": str(self.dmesg),
            "MOCK_LOG": str(self.mocklog),
            "MOCK_FREE_KB": "1000000",
            "X663_SNAPSHOT_DELAY": "0",
            "X663_LOW_SPACE_SLEEP": "0",
        })

    def tearDown(self):
        self.tmp.cleanup()

    def write_fixtures(self):
        for path in (
            "proc/sys/kernel/random",
            "sys/fs/pstore",
            "sys/fs/selinux",
            "dev",
            "metadata",
            "data/local",
            "tmp",
            "storage/ABCD-1234",
            "mnt/media_rw",
            "cache/recovery",
        ):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        (self.root / "proc/sys/kernel/random/boot_id").write_text("11111111-2222-3333-4444-555555555555\n")
        (self.root / "proc/cmdline").write_text("androidboot.hardware=mt6768\n")
        (self.root / "proc/uptime").write_text("10.00 20.00\n")
        (self.root / "proc/last_kmsg").write_text("last kmsg\n")
        (self.root / "proc/mounts").write_text(self.mounts_text(self.root))
        (self.root / "sys/fs/pstore/console-ramoops-0").write_text("previous console\n")
        (self.root / "sys/fs/selinux/enforce").write_text("1\n")
        (self.root / "sys/fs/selinux/policyvers").write_text("31\n")
        (self.root / "tmp/recovery.log").write_text("recovery ui log\n")
        self.props.write_text(
            "ro.boot.bootreason=reboot\n"
            "ro.boot.verifiedbootstate=orange\n"
            "ro.debuggable=1\n"
            "sys.boot_completed=0\n"
            "init.svc.logd=running\n"
        )
        self.dmesg.write_text("kernel line one\nkernel line two\n")

    @staticmethod
    def mounts_text(root):
        return (
            "rootfs / rootfs rw 0 0\n"
            "mock %s/metadata ext4 rw 0 0\n"
            "mock %s/sys/fs/pstore pstore rw 0 0\n"
            "mock %s/storage/ABCD-1234 vfat rw 0 0\n"
        ) % (root, root, root)

    def run_script(self, name, *args, env=None, check=True):
        merged = dict(self.env)
        if env:
            merged.update(env)
        proc = subprocess.run(
            ["sh", str(DEBUG / name), *args],
            env=merged,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if check:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def early(self, env=None):
        return self.run_script("x663-logd-early.sh", env=env)

    def main(self, mode="run", env=None):
        return self.run_script("x663-logd.sh", mode, env=env)

    def report(self, env=None):
        return self.run_script("x663-logreport.sh", env=env)

    def recovery(self, env=None):
        return self.run_script("x663-recovery-log.sh", env=env)

    def mirror(self, env=None):
        extra = {"X663_ONCE": "1", "X663_MIRROR_ALLOW_SAME_FS": "1"}
        if env:
            extra.update(env)
        return self.run_script("x663-logmirror.sh", env=extra)

    def early_dir(self, number=1):
        return self.root / "metadata/x663-logs/early" / ("%04d" % number)

    def attempt_dir(self, number=1):
        return self.root / ("data/local/x663-logs/attempt-%04d" % number)

    def mode(self, path):
        return os.stat(str(path)).st_mode & 0o777

    def set_boot(self, boot_id):
        (self.root / "proc/sys/kernel/random/boot_id").write_text(boot_id + "\n")

    def test_scripts_parse(self):
        for name in SCRIPTS:
            proc = subprocess.run(["sh", "-n", str(DEBUG / name)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, name + ": " + proc.stderr)
        self.assertTrue(os.access(str(MOCK), os.X_OK))

    def test_forbidden_patterns(self):
        for path in [DEBUG / name for name in SCRIPTS] + RC_FILES:
            text = path.read_text()
            for pattern in FORBIDDEN:
                self.assertNotIn(pattern, text, "%s contains %s" % (path, pattern))

    def test_services_and_start_targets(self):
        logd_rc = (DEBUG / "x663-logd.rc").read_text()
        usb_rc = (DEBUG / "x663-usb.rc").read_text()
        services = set(re.findall(r"^service\s+(\S+)", logd_rc, re.M))
        starts = set(re.findall(r"^\s+start\s+(\S+)", logd_rc, re.M))
        self.assertTrue(starts)
        self.assertEqual(starts - services, set())
        self.assertNotIn("sys.usb", logd_rc)
        self.assertNotIn("x663-log", usb_rc)
        self.assertEqual(services, {"x663-logd-early", "x663-logd", "x663-snapshot", "x663-logreport", "x663-logmirror"})

    def test_recovery_rc_gate(self):
        text = (DEVICE / "recovery" / "root" / "init.recovery.mt6768.rc").read_text()
        self.assertIn("service x663-recovery-log", text)
        self.assertIn("on post-fs && property:ro.debuggable=1", text)
        self.assertIn("mount pstore pstore /sys/fs/pstore", text)

    def test_build_copies(self):
        mk = (DEBUG / "debug-bootloop.mk").read_text()
        for name in SCRIPTS + ["x663-logd.rc", "x663-usb.rc"]:
            self.assertIn("debug/" + name, mk)
        self.assertIn("TARGET_COPY_OUT_RECOVERY", mk)

    def test_early_capture(self):
        self.early()
        number = (self.root / "metadata/x663-logs/state/attempt").read_text().strip()
        self.assertEqual(number, "1")
        stage = (self.root / "metadata/x663-logs/state/stage").read_text()
        self.assertTrue(stage.startswith("early-done"), stage)
        meta = (self.early_dir() / "meta.txt").read_text()
        self.assertIn("attempt=1", meta)
        self.assertIn("prev_completed=no", meta)
        self.assertIn("bootreason=reboot", meta)
        self.assertEqual((self.early_dir() / "dmesg.txt").read_text(), "kernel line one\nkernel line two\n")
        self.assertEqual((self.early_dir() / "pstore/console-ramoops-0").read_text(), "previous console\n")
        self.assertIn("[ro.boot.bootreason]: [reboot]", (self.early_dir() / "getprop.txt").read_text())
        selinux = (self.early_dir() / "selinux.txt").read_text()
        self.assertIn("getenforce=Enforcing", selinux)
        self.assertIn("enforce=1", selinux)
        self.assertIn("policyvers=31", selinux)
        self.assertEqual(self.mode(self.early_dir()), 0o700)
        self.assertEqual(self.mode(self.early_dir() / "meta.txt"), 0o600)
        self.assertEqual(self.mode(self.early_dir() / "pstore/console-ramoops-0"), 0o600)

    def test_same_boot_is_idempotent(self):
        self.early()
        self.early()
        self.assertEqual((self.root / "metadata/x663-logs/state/attempt").read_text().strip(), "1")
        dirs = list((self.root / "metadata/x663-logs/early").glob("[0-9][0-9][0-9][0-9]"))
        self.assertEqual(len(dirs), 1)

    def test_next_boot_marks_previous_complete(self):
        self.early()
        self.main()
        self.report()
        self.set_boot("22222222-3333-4444-5555-666666666666")
        self.early()
        self.assertEqual((self.root / "metadata/x663-logs/state/attempt").read_text().strip(), "2")
        meta = (self.early_dir(2) / "meta.txt").read_text()
        self.assertIn("prev_attempt=1", meta)
        self.assertIn("prev_completed=yes", meta)

    def test_early_rotation(self):
        env = {"X663_EARLY_KEEP": "2", "X663_EARLY_BUDGET_KB": "65536"}
        for index in range(4):
            self.set_boot("%08d-0000-0000-0000-000000000000" % (index + 1))
            self.early(env=env)
        dirs = sorted(p.name for p in (self.root / "metadata/x663-logs/early").glob("[0-9][0-9][0-9][0-9]"))
        self.assertEqual(dirs, ["0003", "0004"])

    def test_main_creates_attempt(self):
        self.early()
        self.main()
        self.assertTrue((self.attempt_dir() / "meta.txt").is_file())
        self.assertTrue((self.attempt_dir() / "scope.txt").is_file())
        self.assertTrue((self.attempt_dir() / "logcat").is_file())
        self.assertEqual(self.mode(self.root / "data/local/x663-logs"), 0o750)
        self.assertEqual(self.mode(self.attempt_dir()), 0o750)
        self.assertEqual(self.mode(self.attempt_dir() / "meta.txt"), 0o640)
        self.assertEqual(self.mode(self.attempt_dir() / "logcat"), 0o640)
        calls = self.mocklog.read_text()
        self.assertIn("logcat -b all", calls)
        self.assertIn("-r 2048 -n 4", calls)
        self.assertNotIn("settings", calls)

    def test_snapshot_writes(self):
        self.early()
        self.main("snapshot")
        for suffix in ("dmesg", "getprop", "ps", "mounts", "df", "selinux", "avc", "tail"):
            self.assertTrue((self.attempt_dir() / ("snapshot-0s-" + suffix + ".txt")).is_file(), suffix)

    def test_report_marks_completed(self):
        self.early()
        self.main()
        self.report()
        state = (self.root / "metadata/x663-logs/state/completed").read_text()
        self.assertIn("attempt=1", state)
        self.assertIn("boot_id=11111111-2222-3333-4444-555555555555", state)
        self.assertTrue((self.attempt_dir() / "completed.txt").is_file())
        self.assertTrue((self.attempt_dir() / "report.txt").is_file())
        self.assertTrue((self.attempt_dir() / "report-logcat.txt").is_file())
        self.assertTrue((self.attempt_dir() / "report-getprop.txt").is_file())
        self.assertTrue((self.root / "data/local/x663-logs/.mirror-now").is_file())
        self.assertIn("boot-completed", (self.root / "metadata/x663-logs/state/stage").read_text())
        self.assertNotIn("settings", self.mocklog.read_text())

    def test_report_keeps_earlier_issues(self):
        self.early()
        self.main()
        issues = self.attempt_dir() / "issues.txt"
        issues.write_text("2026-01-01T00:00:00Z early issue\n")
        self.report()
        self.assertIn("early issue", issues.read_text())

    def test_mirror_copies_and_is_incremental(self):
        self.early()
        self.main()
        self.report()
        self.mirror()
        card = self.root / "storage/ABCD-1234/x663-logs"
        self.assertTrue((card / "README.txt").is_file())
        self.assertTrue((card / "data/attempt-0001/meta.txt").is_file())
        self.assertTrue((card / "metadata/early/0001/meta.txt").is_file())
        self.assertTrue((self.root / "data/local/x663-logs/.mirror-manifest-data").is_file())
        before = os.stat(str(card / "data/attempt-0001/meta.txt"))
        self.mirror()
        after = os.stat(str(card / "data/attempt-0001/meta.txt"))
        self.assertEqual(before.st_ino, after.st_ino)
        self.assertEqual(before.st_mtime_ns, after.st_mtime_ns)

    def test_mirror_refuses_same_fs(self):
        self.early()
        self.main()
        self.run_script("x663-logmirror.sh", env={"X663_ONCE": "1"})
        self.assertFalse((self.root / "storage/ABCD-1234/x663-logs").exists())

    def test_mirror_low_space(self):
        self.early()
        self.main()
        self.mirror(env={"MOCK_FREE_KB": "8192"})
        self.assertFalse((self.root / "storage/ABCD-1234/x663-logs").exists())

    def test_recovery_collects(self):
        self.recovery()
        base = self.root / "metadata/x663-logs/recovery/0001"
        self.assertTrue((base / "recovery.log").is_file())
        self.assertIn("recovery ui log", (base / "recovery.log").read_text())
        self.assertTrue((base / "dmesg.txt").is_file())
        self.assertTrue((base / "getprop.txt").is_file())
        self.assertTrue((base / "pstore/console-ramoops-0").is_file())
        self.assertIn("debuggable=1", (base / "meta.txt").read_text())
        self.assertEqual(self.mode(base), 0o700)
        self.assertEqual(self.mode(base / "recovery.log"), 0o600)

    def test_recovery_debug_gate(self):
        self.props.write_text("ro.debuggable=0\n")
        self.recovery()
        self.assertFalse((self.root / "metadata/x663-logs/recovery").exists())

    def test_recovery_low_space(self):
        self.recovery(env={"MOCK_FREE_KB": "1024"})
        base = self.root / "metadata/x663-logs/recovery/0001"
        self.assertTrue((base / "low-space.txt").is_file())
        self.assertFalse((base / "recovery.log").exists())

    def test_recovery_fallback(self):
        (self.root / "proc/mounts").write_text(self.mounts_text(self.root).replace(
            "mock %s/metadata ext4 rw 0 0\n" % self.root, ""))
        self.recovery(env={"X663_RECOVERY_TMP": str(self.root / "tmp")})
        base = self.root / "tmp/x663-logs/recovery/0001"
        self.assertTrue((base / "recovery.log").is_file())
        self.assertIn("source=%s" % (self.root / "tmp/x663-logs/recovery"), (base / "meta.txt").read_text())

    def test_recovery_rotation(self):
        env = {"X663_RECOVERY_KEEP": "2", "X663_RECOVERY_BUDGET_KB": "65536"}
        for index in range(4):
            self.set_boot("%08d-1111-2222-3333-444444444444" % (index + 1))
            self.recovery(env=env)
        dirs = sorted(p.name for p in (self.root / "metadata/x663-logs/recovery").glob("[0-9][0-9][0-9][0-9]"))
        self.assertEqual(dirs, ["0003", "0004"])

    def test_recovery_refresh_reuses_attempt(self):
        self.recovery()
        base = self.root / "metadata/x663-logs/recovery/0001"
        (self.root / "tmp/recovery.log").write_text("recovery ui log after action\n")
        self.recovery()
        self.assertEqual((self.root / "metadata/x663-logs/state/recovery-attempt").read_text().strip(), "1")
        dirs = sorted(p.name for p in (self.root / "metadata/x663-logs/recovery").glob("[0-9][0-9][0-9][0-9]"))
        self.assertEqual(dirs, ["0001"])
        self.assertTrue((base / "refresh.txt").is_file())
        self.assertIn("after action", (base / "recovery.log").read_text())

    def test_recovery_log_is_capped(self):
        (self.root / "tmp/recovery.log").write_bytes(b"x" * (3 * 1024 * 1024))
        self.recovery()
        captured = self.root / "metadata/x663-logs/recovery/0001/recovery.log"
        self.assertEqual(captured.stat().st_size, 2 * 1024 * 1024)

    def test_no_world_access(self):
        self.early()
        self.main()
        self.report()
        self.mirror()
        roots = [
            self.root / "data/local/x663-logs",
            self.root / "metadata/x663-logs",
            self.root / "storage/ABCD-1234/x663-logs",
        ]
        for root in roots:
            for path in [root] + list(root.rglob("*")):
                if path.is_symlink():
                    continue
                mode = self.mode(path)
                self.assertEqual(mode & 0o007, 0, "%s mode %04o" % (path, mode))

    def test_early_low_space(self):
        self.early(env={"MOCK_FREE_KB": "100"})
        self.assertTrue((self.root / "metadata/x663-logs/state/low-space").is_file())
        self.assertFalse(self.early_dir().exists())

    def test_logcat_missing(self):
        (self.bin / "logcat").unlink()
        self.early()
        self.main()
        self.assertIn("command not found: logcat", (self.attempt_dir() / "issues.txt").read_text())

    def test_pstore_absent(self):
        (self.root / "proc/mounts").write_text(self.mounts_text(self.root).replace(
            "mock %s/sys/fs/pstore pstore rw 0 0\n" % self.root, ""))
        self.early()
        self.assertTrue((self.early_dir() / "pstore.absent").is_file())

    def test_recovery_missing_log(self):
        (self.root / "tmp/recovery.log").unlink()
        self.recovery()
        self.assertTrue((self.root / "metadata/x663-logs/recovery/0001/recovery.log.absent").is_file())


if __name__ == "__main__":
    unittest.main()
