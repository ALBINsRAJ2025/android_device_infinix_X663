#!/bin/sh
# Platform patches
if [ -x "${ANDROID_BUILD_TOP}/device/infinix/X663/patches/apply.sh" ]; then
    "${ANDROID_BUILD_TOP}/device/infinix/X663/patches/apply.sh"
fi
