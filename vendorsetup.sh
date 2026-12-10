#!/bin/sh
# Platform patches
x663_patch_top="${ANDROID_BUILD_TOP:-}"
if [ -z "$x663_patch_top" ]; then
    x663_patch_dir=$(pwd)
    while [ "$x663_patch_dir" != "/" ]; do
        if [ -f "$x663_patch_dir/build/make/core/envsetup.mk" ]; then
            x663_patch_top="$x663_patch_dir"
            break
        fi
        x663_patch_dir=$(dirname "$x663_patch_dir")
    done
fi
if [ -n "$x663_patch_top" ] && [ -x "$x663_patch_top/device/infinix/X663/patches/apply.sh" ]; then
    "$x663_patch_top/device/infinix/X663/patches/apply.sh"
fi
unset x663_patch_dir
