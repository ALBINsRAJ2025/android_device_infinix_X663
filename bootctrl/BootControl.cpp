// SPDX-License-Identifier: Apache-2.0

#define LOG_TAG "android.hardware.boot@1.2-impl-x663"

#include "BootControl.h"

#include <errno.h>
#include <fcntl.h>
#include <linux/mmc/ioctl.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <android-base/unique_fd.h>
#include <log/log.h>

namespace android {
namespace hardware {
namespace boot {
namespace V1_2 {
namespace implementation {

namespace {

constexpr const char* kEmmcBlockDev = "/dev/block/mmcblk0";
constexpr size_t kExtCsdSize = 512;
constexpr size_t kExtCsdPartConfigIdx = 179;
constexpr uint32_t kMmcSendExtCsd = 8;
constexpr uint32_t kMmcSwitch = 6;
constexpr uint32_t kMmcCmdAdtcR1 = 0x35;
constexpr uint32_t kMmcCmdAcR1b = 0x1d;
constexpr uint32_t kMmcSwitchWriteByte = 3;
constexpr uint32_t kMmcCmdSetNormal = 1;

bool SetBootRegionSlot(uint32_t slot) {
    if (slot >= 2) {
        ALOGE("Invalid slot for eMMC boot region: %u", slot);
        return false;
    }

    const uint8_t target_part = (slot == 0) ? 1 : 2;
    android::base::unique_fd fd(open(kEmmcBlockDev, O_RDWR | O_CLOEXEC));
    if (fd.get() < 0) {
        ALOGE("Failed to open %s: %s", kEmmcBlockDev, strerror(errno));
        return false;
    }

    uint8_t ext_csd[kExtCsdSize] = {};
    struct mmc_ioc_cmd cmd = {};
    cmd.opcode = kMmcSendExtCsd;
    cmd.arg = 0;
    cmd.flags = kMmcCmdAdtcR1;
    cmd.blksz = kExtCsdSize;
    cmd.blocks = 1;
    mmc_ioc_cmd_set_data(cmd, ext_csd);

    if (ioctl(fd.get(), MMC_IOC_CMD, &cmd) < 0) {
        ALOGE("MMC_SEND_EXT_CSD failed on %s: %s", kEmmcBlockDev, strerror(errno));
        return false;
    }

    const uint8_t cur_cfg = ext_csd[kExtCsdPartConfigIdx];
    const uint8_t cur_part = (cur_cfg >> 3) & 0x7;
    if (cur_part == target_part) {
        ALOGI("eMMC boot partition already set to %u (slot %u)", target_part, slot);
        return true;
    }

    const uint8_t new_cfg = (cur_cfg & 0xc7u) | ((target_part & 0x7u) << 3);
    struct mmc_ioc_cmd switch_cmd = {};
    switch_cmd.opcode = kMmcSwitch;
    switch_cmd.arg = (kMmcSwitchWriteByte << 24) |
                     (static_cast<uint32_t>(kExtCsdPartConfigIdx) << 16) |
                     (static_cast<uint32_t>(new_cfg) << 8) |
                     kMmcCmdSetNormal;
    switch_cmd.flags = kMmcCmdAcR1b;
    mmc_ioc_cmd_set_data(switch_cmd, ext_csd);

    if (ioctl(fd.get(), MMC_IOC_CMD, &switch_cmd) < 0) {
        ALOGE("MMC_SWITCH PART_CONFIG failed (0x%02x -> 0x%02x): %s",
              cur_cfg, new_cfg, strerror(errno));
        return false;
    }

    ALOGI("Switched eMMC boot partition to %u for slot %u (PART_CONFIG 0x%02x -> 0x%02x)",
          target_part, slot, cur_cfg, new_cfg);
    return true;
}

}

using ::android::hardware::boot::V1_0::CommandResult;

bool BootControl::Init() {
    return impl_.Init();
}

Return<uint32_t> BootControl::getNumberSlots() {
    return impl_.GetNumberSlots();
}

Return<uint32_t> BootControl::getCurrentSlot() {
    return impl_.GetCurrentSlot();
}

Return<void> BootControl::markBootSuccessful(markBootSuccessful_cb _hidl_cb) {
    struct CommandResult cr;
    if (impl_.MarkBootSuccessful()) {
        cr.success = true;
        cr.errMsg = "Success";
    } else {
        cr.success = false;
        cr.errMsg = "Operation failed";
    }
    _hidl_cb(cr);
    return Void();
}

Return<void> BootControl::setActiveBootSlot(uint32_t slot, setActiveBootSlot_cb _hidl_cb) {
    struct CommandResult cr;
    if (impl_.SetActiveBootSlot(slot) && SetBootRegionSlot(slot)) {
        cr.success = true;
        cr.errMsg = "Success";
    } else {
        cr.success = false;
        cr.errMsg = "Operation failed";
    }
    _hidl_cb(cr);
    return Void();
}

Return<void> BootControl::setSlotAsUnbootable(uint32_t slot, setSlotAsUnbootable_cb _hidl_cb) {
    struct CommandResult cr;
    if (impl_.SetSlotAsUnbootable(slot)) {
        cr.success = true;
        cr.errMsg = "Success";
    } else {
        cr.success = false;
        cr.errMsg = "Operation failed";
    }
    _hidl_cb(cr);
    return Void();
}

Return<BoolResult> BootControl::isSlotBootable(uint32_t slot) {
    if (!impl_.IsValidSlot(slot)) {
        return BoolResult::INVALID_SLOT;
    }
    return impl_.IsSlotBootable(slot) ? BoolResult::TRUE : BoolResult::FALSE;
}

Return<BoolResult> BootControl::isSlotMarkedSuccessful(uint32_t slot) {
    if (!impl_.IsValidSlot(slot)) {
        return BoolResult::INVALID_SLOT;
    }
    return impl_.IsSlotMarkedSuccessful(slot) ? BoolResult::TRUE : BoolResult::FALSE;
}

Return<void> BootControl::getSuffix(uint32_t slot, getSuffix_cb _hidl_cb) {
    hidl_string ans;
    const char* suffix = impl_.GetSuffix(slot);
    if (suffix) {
        ans = suffix;
    }
    _hidl_cb(ans);
    return Void();
}

Return<bool> BootControl::setSnapshotMergeStatus(MergeStatus status) {
    return impl_.SetSnapshotMergeStatus(status);
}

Return<MergeStatus> BootControl::getSnapshotMergeStatus() {
    return impl_.GetSnapshotMergeStatus();
}

Return<uint32_t> BootControl::getActiveBootSlot() {
    return impl_.GetActiveBootSlot();
}

IBootControl* HIDL_FETCH_IBootControl(const char* /* hal */) {
    auto module = std::make_unique<BootControl>();
    if (!module->Init()) {
        ALOGE("Could not initialize BootControl module");
        return nullptr;
    }
    return module.release();
}

}
}
}
}
}
