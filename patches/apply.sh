#!/bin/bash
set -u

TOP="${ANDROID_BUILD_TOP:-$(cd "$(dirname "$0")/../../../.." && pwd)}"
SRC="${TOP}/frameworks/base"
DIR="$(cd "$(dirname "$0")" && pwd)/frameworks_base"

if [ ! -d "${SRC}" ]; then
    echo "apply.sh: ${SRC} is missing" >&2
    exit 1
fi

for p in "${DIR}"/*.patch; do
    [ -e "${p}" ] || continue
    name="$(basename "${p}")"
    if git -C "${SRC}" apply --check "${p}" 2>/dev/null; then
        git -C "${SRC}" apply "${p}" || exit 1
        echo "applied ${name}"
    elif git -C "${SRC}" apply --check --reverse "${p}" 2>/dev/null; then
        echo "already applied ${name}"
    else
        echo "apply.sh: cannot apply ${name}" >&2
        exit 1
    fi
done
