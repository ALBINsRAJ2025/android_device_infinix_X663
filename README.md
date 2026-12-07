<p align="center">
  <img src="https://raw.githubusercontent.com/ALBINsRAJ2025/android_device_infinix_X663/lineage-19.1/assets/banner.png" width="100%" alt="LineageOS Banner"/>
</p>

# 📱 Infinix Note 11 X663

**Device tree for the Infinix Note 11 — MediaTek MT6768 / Helio G88 (MT6769H), Android 12.**

<p align="center">
  <img src="assets/infinix-note-11-x663-github.png" alt="Infinix Note 11 X663" width="800" style="border-radius: 14px; box-shadow: 0 18px 40px rgba(0,0,0,0.45);" />
</p>

---

## Device Specifications

| | |
| --- | --- |
| **Model** | Infinix Note 11 (X663) |
| **SoC** | MediaTek MT6768 / Helio G88 (MT6769H) (2× Cortex-A75 + 6× Cortex-A55) |
| **Display** | 6.7" 1080×2400, 393 dpi, 60 Hz |
| **Stock ROM** | XOS 10.6.0, Android 12, `X663-H6915ABCEFGHIO-S-GL-230918V670` |
| **Partitions** | Virtual A/B, dynamic (`system`, `system_ext`, `product`, `vendor`) |
| **First API level** | 30 |
| **Vendor VNDK** | 31 |

## 🚦 Current State / Status

- **Compilation**: **Build completed successfully** — `mka bacon` produces a flashable zip.
- **Boot Status**: **Boots** on hardware, from this branch (`lineage-19.1-working`), confirmed by the device owner on 2026-12-07.
- **Working on the device**: camera, RIL, audio, calls, touch, fingerprint, lockscreen, flashlight, and other core features.
- **Not reported**: features beyond the list above have no explicit test result yet (VoLTE, Bluetooth, Wi-Fi, hotspot, NFC, SD card).

## 🔨 Build

Build with the official LineageOS guide, cloning the two repositories into the source tree.
The prebuilt kernel payload (`Image.gz`, `dtb/`, `dtbo.img`, `defconfig`) ships inside this
tree under `kernel/`, so no separate kernel repository is needed:

```bash
mkdir -p ~/android/lineage
cd ~/android/lineage

repo init -u https://github.com/LineageOS/android.git -b lineage-19.1 --git-lfs
repo sync -c -j$(nproc --all) --force-sync --no-clone-bundle --no-tags

git clone https://github.com/ALBINsRAJ2025/android_device_infinix_X663 \
    -b lineage-19.1 device/infinix/X663
git clone https://github.com/ALBINsRAJ2025/android_vendor_infinix_X663 \
    -b lineage-19.1 vendor/infinix/X663

source build/envsetup.sh
lunch lineage_X663-userdebug
mka bacon -j$(nproc --all)
```

## ⚖️ Licensing

Original device-tree files are licensed under **Apache-2.0** (see `LICENSE` and `NOTICE`).
