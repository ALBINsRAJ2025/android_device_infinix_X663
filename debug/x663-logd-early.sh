#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Early boot snapshot

umask 077
. "${X663_LIB:-/system/bin/x663-loglib.sh}"

STATE="$EARLY_BASE/state"
DIRS="$EARLY_BASE/early"
ISSUES=

_i=0
while ! is_mounted "$ROOT/metadata" && [ "$_i" -lt 10 ]; do
    sleep 1
    _i=$((_i + 1))
done
is_mounted "$ROOT/metadata" || exit 0

mkdir_private "$EARLY_BASE" 2>/dev/null || exit 0
mkdir_private "$STATE" 2>/dev/null || exit 0
mkdir_private "$DIRS" 2>/dev/null || exit 0

BID=$(boot_id)
[ -n "$BID" ] || BID=unknown
PREV_BID=$(cat "$STATE/boot_id" 2>/dev/null)
if [ -n "$PREV_BID" ] && [ "$BID" != unknown ] && [ "$PREV_BID" = "$BID" ]; then
    exit 0
fi

PREV_ATTEMPT=$(read_int "$STATE/attempt")
PREV_DONE=no
[ -f "$STATE/completed" ] && PREV_DONE=yes
ATTEMPT=$((PREV_ATTEMPT + 1))
[ "$ATTEMPT" -gt 0 ] || ATTEMPT=1

write_int "$STATE/attempt" "$ATTEMPT" 2>/dev/null || exit 0
write_kv "$STATE/boot_id" "$BID" 2>/dev/null || true
write_kv "$STATE/stage" "early-fs $(iso_now)" 2>/dev/null || true
rm -f "$STATE/completed" 2>/dev/null

FREE=$(free_kb "$ROOT/metadata")
case "$FREE" in
    ''|*[!0-9]*) FREE=0 ;;
esac
if [ "$FREE" -lt "$EARLY_MIN_FREE_KB" ]; then
    write_kv "$STATE/low-space" "early $(iso_now) free_kb=$FREE" 2>/dev/null || true
    exit 0
fi

rotate_dirs "$DIRS" '[0-9][0-9][0-9][0-9]' "$EARLY_KEEP" "$EARLY_BUDGET_KB" ""

DIR="$DIRS/$(printf '%04d' "$ATTEMPT")"
mkdir_private "$DIR" 2>/dev/null || exit 0
ISSUES="$DIR/issues.txt"
ensure_issue_file "$ISSUES"

write_kv "$DIR/meta.txt" \
    "attempt=$ATTEMPT" \
    "boot_id=$BID" \
    "started=$(iso_now)" \
    "prev_attempt=$PREV_ATTEMPT" \
    "prev_completed=$PREV_DONE" \
    "bootreason=$(prop ro.boot.bootreason)" \
    "verifiedbootstate=$(prop ro.boot.verifiedbootstate)" \
    "veritymode=$(prop ro.boot.veritymode)" \
    "slot=$(prop ro.boot.slot_suffix)" \
    "hardware=$(prop ro.hardware)" \
    "date=$(date 2>/dev/null)" \
    "uptime=$(cat "$ROOT/proc/uptime" 2>/dev/null)" || true

capture_pstore "$DIR/pstore"
capture_dmesg "$DIR/dmesg.txt"
capture_file "$ROOT/proc/cmdline" "$DIR/cmdline.txt"
capture_getprop_filtered "$DIR/getprop.txt" '^\[(ro\.boot\.|ro\.revision|ro\.hardware|ro\.product\.(device|name|model)|ro\.build\.fingerprint|ro\.debuggable|sys\.|init\.svc\.)'
capture_file "$ROOT/proc/mounts" "$DIR/mounts.txt"
capture_cmd "$DIR/df.txt" df -k
capture_selinux "$DIR/selinux.txt"
capture_avc "$DIR/avc.txt"
capture_file_capped "$ROOT/proc/last_kmsg" "$DIR/last_kmsg.txt" 1048576

write_kv "$DIR/tail.txt" \
    "free_kb=$(free_kb "$ROOT/metadata")" \
    "finished=$(iso_now)" || true

rotate_dirs "$DIRS" '[0-9][0-9][0-9][0-9]' "$EARLY_KEEP" "$EARLY_BUDGET_KB" "$DIR"
write_kv "$STATE/stage" "early-done $(iso_now)" 2>/dev/null || true
log_kmsg "early attempt=$ATTEMPT boot_id=$BID prev=$PREV_ATTEMPT prev_done=$PREV_DONE"
exit 0
