#!/bin/sh
# Filter the stock init scripts
set -eu

if [ "$#" -ne 2 ]; then
	echo "usage: $0 <stock rc> <filtered rc>" >&2
	exit 2
fi

src=$1
out=$2

fail() {
	echo "init-rc-filter: $out $1" >&2
	rm -f "$out"
	exit 1
}

mkdir -p "$(dirname "$out")"

sed -e '/^on property:persist\.vendor\.tran\.wipedata=/ {N; d;}' \
	-e '/^on property:sys\.powerctl=\*/ {N; d;}' \
	"$src" > "$out"

if grep -Eq '^[[:space:]]*(tran_factory_reset|powerctl)' "$out"; then
	fail "still carries a command that init does not know"
fi

if [ "$(basename "$out")" != "init.mt6768.rc" ]; then
	exit 0
fi

sed -i -e '/mount_all \/vendor\/etc\/fstab\.mt6768 --late/i \    start mobicore\n    class_start early_hal\n    start vendor.keymaster-4-1-trustonic\n    start vendor.gatekeeper-1-0' "$out"

anchor='mount_all /vendor/etc/fstab.mt6768 --late'
wanted='    start mobicore
    class_start early_hal
    start vendor.keymaster-4-1-trustonic
    start vendor.gatekeeper-1-0'

anchors=$(grep -n -F "$anchor" "$out" | cut -d: -f1 || true)
if [ -z "$anchors" ]; then
	fail "has no '$anchor'"
fi

for line in $anchors; do
	first=$((line - 4))
	if [ "$first" -lt 1 ]; then
		fail "has no room for the late-fs block"
	fi
	if [ "$(sed -n "${first},$((line - 1))p" "$out")" != "$wanted" ]; then
		fail "lost the late-fs block above line $line"
	fi
done
