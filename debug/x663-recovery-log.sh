#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Recovery evidence collector

umask 077
[ -r "${X663_LIB:-/system/bin/x663-loglib.sh}" ] || exit 0
. "${X663_LIB:-/system/bin/x663-loglib.sh}"

[ "$(prop ro.debuggable)" = 1 ] || exit 0

TARGET=
if is_mounted "$ROOT/metadata"; then
    if mkdir_private "$ROOT/metadata/x663-logs" 2>/dev/null; then
        if mkdir_private "$ROOT/metadata/x663-logs/recovery" 2>/dev/null; then
            TARGET="$ROOT/metadata/x663-logs/recovery"
        fi
    fi
fi
if [ -z "$TARGET" ]; then
    TARGET="${X663_RECOVERY_TMP:-$ROOT/tmp}/x663-logs/recovery"
    mkdir_private "$TARGET" 2>/dev/null || exit 0
fi

BASE="$TARGET"
STATE="${BASE%/recovery}/state"
mkdir_private "$STATE" 2>/dev/null || true

BID=$(boot_id)
[ -n "$BID" ] || BID=unknown
PREV_BID=$(cat "$STATE/recovery-boot_id" 2>/dev/null)
ATTEMPT=$(read_int "$STATE/recovery-attempt")
NEW=0
if [ -n "$PREV_BID" ] && [ "$PREV_BID" = "$BID" ] && [ "$ATTEMPT" -gt 0 ]; then
    :
else
    ATTEMPT=$((ATTEMPT + 1))
    [ "$ATTEMPT" -gt 0 ] || ATTEMPT=1
    NEW=1
    write_int "$STATE/recovery-attempt" "$ATTEMPT" 2>/dev/null || true
    write_kv "$STATE/recovery-boot_id" "$BID" 2>/dev/null || true
fi

DIR="$BASE/$(printf '%04d' "$ATTEMPT")"
mkdir_private "$DIR" 2>/dev/null || exit 0

if [ "$NEW" = 1 ]; then
    rotate_dirs "$BASE" '[0-9][0-9][0-9][0-9]' "$RECOVERY_KEEP" "$RECOVERY_BUDGET_KB" "$DIR"
fi

ISSUES="$DIR/issues.txt"
ensure_issue_file "$ISSUES"

if [ "$NEW" = 1 ] || [ ! -f "$DIR/meta.txt" ]; then
    write_kv "$DIR/meta.txt" \
        "attempt=$ATTEMPT" \
        "started=$(iso_now)" \
        "source=$BASE" \
        "boot_id=$BID" \
        "bootreason=$(prop ro.boot.bootreason)" \
        "verifiedbootstate=$(prop ro.boot.verifiedbootstate)" \
        "veritymode=$(prop ro.boot.veritymode)" \
        "slot=$(prop ro.boot.slot_suffix)" \
        "debuggable=$(prop ro.debuggable)" \
        "date=$(date 2>/dev/null)" \
        "uptime=$(cat "$ROOT/proc/uptime" 2>/dev/null)" || true
else
    write_kv "$DIR/refresh.txt" \
        "at=$(iso_now)" \
        "boot_id=$BID" \
        "uptime=$(cat "$ROOT/proc/uptime" 2>/dev/null)" || true
fi

FREE=$(free_kb "$BASE")
case "$FREE" in
    ''|*[!0-9]*) FREE=0 ;;
esac
if [ "$FREE" -lt "$RECOVERY_MIN_FREE_KB" ]; then
    write_kv "$DIR/low-space.txt" \
        "at=$(iso_now)" \
        "free_kb=$FREE" \
        "limit_kb=$RECOVERY_MIN_FREE_KB" || true
    log_kmsg "recovery low space free_kb=$FREE attempt=$ATTEMPT"
    exit 0
fi
rm -f "$DIR/low-space.txt" 2>/dev/null

capture_pstore "$DIR/pstore"
capture_dmesg "$DIR/dmesg.txt"
capture_getprop "$DIR/getprop.txt"
capture_file "$ROOT/proc/cmdline" "$DIR/cmdline.txt"
capture_file "$ROOT/proc/mounts" "$DIR/mounts.txt"
capture_cmd "$DIR/df.txt" df -k
capture_selinux "$DIR/selinux.txt"
capture_avc "$DIR/avc.txt"
capture_file_capped "$ROOT/proc/last_kmsg" "$DIR/last_kmsg.txt" 1048576
capture_file_capped "$ROOT/tmp/recovery.log" "$DIR/recovery.log" 2097152
capture_file_capped "$ROOT/tmp/recovery.log.1" "$DIR/recovery.log.1" 1048576
capture_file_capped "$ROOT/cache/recovery/last_log" "$DIR/last_log.txt" 1048576

write_kv "$DIR/tail.txt" \
    "free_kb=$(free_kb "$BASE")" \
    "finished=$(iso_now)" || true

if [ "$NEW" = 1 ]; then
    rotate_dirs "$BASE" '[0-9][0-9][0-9][0-9]' "$RECOVERY_KEEP" "$RECOVERY_BUDGET_KB" "$DIR"
fi
log_kmsg "recovery attempt=$ATTEMPT boot_id=$BID source=$BASE"
exit 0
