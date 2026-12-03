#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Boot completed report

umask 077
X663_FILE_MODE=${X663_FILE_MODE:-0640}
X663_DIR_MODE=${X663_DIR_MODE:-0750}
X663_OWNER=${X663_OWNER:-0:2000}
. "${X663_LIB:-/system/bin/x663-loglib.sh}"

STATE="$EARLY_BASE/state"
ISSUES=

mkdir_private "$LOG_BASE" 2>/dev/null || true
prepare_attempt || exit 1
DIR="$X663_DIR"
ISSUES="$DIR/issues.txt"
ensure_issue_file "$ISSUES"

COMPLETED_AT=$(iso_now)
write_kv "$STATE/completed" \
    "attempt=$X663_ATTEMPT boot_id=$X663_BOOT_ID completed=$COMPLETED_AT" 2>/dev/null || true
write_kv "$DIR/completed.txt" \
    "attempt=$X663_ATTEMPT" \
    "boot_id=$X663_BOOT_ID" \
    "completed=$COMPLETED_AT" 2>/dev/null || true
EARLY_ATTEMPT_DIR="$EARLY_BASE/early/$(printf '%04d' "$X663_ATTEMPT")"
if [ -d "$EARLY_ATTEMPT_DIR" ]; then
    write_kv "$EARLY_ATTEMPT_DIR/completed.txt" \
        "attempt=$X663_ATTEMPT" \
        "boot_id=$X663_BOOT_ID" \
        "completed=$COMPLETED_AT" 2>/dev/null || true
fi

capture_cmd "$DIR/report-logcat.txt" logcat -b all -d -v threadtime
capture_dmesg "$DIR/report-dmesg.txt"
capture_getprop "$DIR/report-getprop.txt"
capture_cmd "$DIR/report-ps.txt" ps -A -T -Z
capture_file "$ROOT/proc/mounts" "$DIR/report-mounts.txt"
capture_cmd "$DIR/report-df.txt" df -k
capture_selinux "$DIR/report-selinux.txt"
capture_avc "$DIR/report-avc.txt"
capture_file "$ROOT/proc/bootprof" "$DIR/report-bootprof.txt"
capture_file "$ROOT/proc/uptime" "$DIR/report-uptime.txt"

if [ ! -d "$EARLY_ATTEMPT_DIR/pstore" ] || [ -f "$EARLY_ATTEMPT_DIR/pstore.absent" ]; then
    capture_pstore "$DIR/pstore"
fi

write_kv "$DIR/report.txt" \
    "attempt=$X663_ATTEMPT" \
    "boot_id=$X663_BOOT_ID" \
    "completed=$COMPLETED_AT" \
    "bootreason=$(prop ro.boot.bootreason)" \
    "verifiedbootstate=$(prop ro.boot.verifiedbootstate)" \
    "veritymode=$(prop ro.boot.veritymode)" \
    "slot=$(prop ro.boot.slot_suffix)" \
    "free_data_kb=$(free_kb "$LOG_BASE")" \
    "free_metadata_kb=$(free_kb "$EARLY_BASE")" \
    "primary=$LOG_BASE" \
    "early=$EARLY_BASE" || true

rotate_dirs "$LOG_BASE" 'attempt-*' "$KEEP_ATTEMPTS" "$BUDGET_KB" "$DIR"
rotate_dirs "$EARLY_BASE/early" '[0-9][0-9][0-9][0-9]' "$EARLY_KEEP" "$EARLY_BUDGET_KB" ""

: > "$LOG_BASE/.mirror-now" 2>/dev/null
secure_file "$LOG_BASE/.mirror-now"
write_kv "$STATE/stage" "boot-completed $COMPLETED_AT" 2>/dev/null || true
log_kmsg "report attempt=$X663_ATTEMPT boot_id=$X663_BOOT_ID completed=$COMPLETED_AT"
exit 0
