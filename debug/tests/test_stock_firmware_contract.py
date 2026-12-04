#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import re
import unittest
from pathlib import Path


DEVICE = Path(__file__).resolve().parents[2]


class StockFirmwareContractTest(unittest.TestCase):
    def read(self, relative):
        return (DEVICE / relative).read_text()

    def test_stock_identity_and_partition_layout(self):
        board = self.read("BoardConfig.mk")
        device = self.read("device.mk")

        self.assertIn("X663-H6915ABCEFGHIO-S-GL-230918V670", board)
        self.assertIn("BOARD_BOOTIMAGE_PARTITION_SIZE := 33554432", board)
        self.assertIn("BOARD_DTBOIMG_PARTITION_SIZE := 8388608", board)
        self.assertIn("BOARD_BOOT_HEADER_VERSION := 2", board)
        self.assertIn("BOARD_SUPER_PARTITION_SIZE := 7755374592", board)
        self.assertIn("BOARD_USES_RECOVERY_AS_BOOT := true", board)
        self.assertIn("AB_OTA_UPDATER := true", board)
        self.assertIn("TARGET_COPY_OUT_VENDOR := vendor", board)
        self.assertIn("inherit-product, vendor/infinix/X663/X663-vendor.mk", device)

    def test_stock_boot_offsets_and_render_engine_workaround(self):
        board = self.read("BoardConfig.mk")
        system = self.read("system.prop")

        required = (
            "BOARD_KERNEL_BASE := 0x40078000",
            "BOARD_KERNEL_OFFSET := 0x00008000",
            "BOARD_RAMDISK_OFFSET := 0x07c08000",
            "BOARD_KERNEL_TAGS_OFFSET := 0x0bc08000",
            "BOARD_DTB_OFFSET := 0x0bc08000",
            'BOARD_KERNEL_CMDLINE := bootopt=64S3,32N2,64N2 androidboot.hardware=mt6768',
            'BOARD_BOOTIMAGE_PARTITION_SIZE := 33554432',
        )
        for value in required:
            self.assertIn(value, board)
        self.assertNotIn("androidboot.selinux=permissive", board)

        self.assertIn(
            "debug.renderengine.backend=skiaglthreaded",
            system,
            "threaded RenderEngine prevents the stock Mali EGL context crash in RegionSamplingThread",
        )
        self.assertNotRegex(
            system,
            r"^debug\.renderengine\.backend=skiagl\s*$",
            re.M,
        )

    def test_boot_hal_recovery_and_sideload_contract(self):
        board = self.read("BoardConfig.mk")
        device = self.read("device.mk")
        recovery = self.read("recovery/root/init.recovery.mt6768.rc")

        self.assertIn("TARGET_RECOVERY_UI_BLANK_UNBLANK_ON_INIT := false", board)
        self.assertIn("android.hardware.boot@1.2-impl-x663", device)
        self.assertIn("android.hardware.boot@1.2-impl-x663", self.read("bootctrl/Android.bp"))
        self.assertIn("SetBootRegionSlot", self.read("bootctrl/BootControl.cpp"))
        self.assertIn("mount ext4 /dev/block/by-name/md_udc /metadata", recovery)
        self.assertIn("/metadata/ota/snapshots", recovery)

    def test_vendor_policy_is_enabled_as_source_and_not_precompiled(self):
        board = self.read("BoardConfig.mk")
        product = self.read("device.mk")

        self.assertIn("X663_SEPOLICY_PORT ?= true", board)
        self.assertIn("$(DEVICE_PATH)/sepolicy", board)
        self.assertIn("$(DEVICE_PATH)/sepolicy/vendor", board)
        self.assertIn("BOARD_VENDOR_SEPOLICY_DIRS := $(X663_SEPOLICY_DIRS)", board)
        self.assertIn("PRODUCT_PRECOMPILED_SEPOLICY := false", product)

        for source in (
            "sepolicy/vendor.te",
            "sepolicy/vendor/genfs_contexts",
            "sepolicy/file_contexts",
            "sepolicy/property_contexts",
            "sepolicy/service_contexts",
            "sepolicy/hwservice_contexts",
            "sepolicy/seapp_contexts",
            "sepolicy/vndservice_contexts",
        ):
            self.assertTrue(
                (DEVICE / source).is_file(),
                "missing source policy input: %s" % source,
            )


if __name__ == "__main__":
    unittest.main()
