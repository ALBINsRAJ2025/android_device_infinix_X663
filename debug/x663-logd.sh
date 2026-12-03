#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Main log service

umask 027
X663_FILE_MODE=${X663_FILE_MODE:-0640}
X663_DIR_MODE=${X663_DIR_MODE:-0750}
X663_OWNER=${X663_OWNER:-0:2000}
. "${X663_LIB:-/system/bin/x663-loglib.sh}"

MODE=${1:-run}
STATE="$EARLY_BASE/state"
ISSUES=

if [ ! -d "$ROOT/data/local" ]; then
    mkdir -p "$ROOT/data/local" 2>/dev/null
    chmod 0751 "$ROOT/data/local" 2>/dev/null
fi
mkdir_private "$LOG_BASE" 2>/dev/null || exit 1

prepare_attempt || exit 1
DIR="$X663_DIR"
ISSUES="$DIR/issues.txt"
ensure_issue_file "$ISSUES"

rotate_dirs "$LOG_BASE" 'attempt-*' "$KEEP_ATTEMPTS" "$BUDGET_KB" "$DIR"

capture_snapshot() {
    _dir=$1
    _prefix=$2
    capture_dmesg "$_dir/$_prefix-dmesg.txt"
    capture_getprop "$_dir/$_prefix-getprop.txt"
    capture_cmd "$_dir/$_prefix-ps.txt" ps -A -T -Z
    capture_file "$ROOT/proc/mounts" "$_dir/$_prefix-mounts.txt"
    capture_cmd "$_dir/$_prefix-df.txt" df -k
    capture_selinux "$_dir/$_prefix-selinux.txt"
    capture_avc "$_dir/$_prefix-avc.txt"
    capture_file "$ROOT/proc/bootprof" "$_dir/$_prefix-bootprof.txt"
    write_kv "$_dir/$_prefix-tail.txt" \
        "free_kb=$(free_kb "$LOG_BASE")" \
        "finished=$(iso_now)" || true
}

if [ "$MODE" = snapshot ]; then
    DELAY=$(num_or "${X663_SNAPSHOT_DELAY:-}" 60)
    sleep "$DELAY"
    if [ -f "$STATE/completed" ] && grep -q "^attempt=$X663_ATTEMPT " "$STATE/completed" 2>/dev/null; then
        exit 0
    fi
    capture_snapshot "$DIR" "snapshot-${DELAY}s"
    rotate_dirs "$LOG_BASE" 'attempt-*' "$KEEP_ATTEMPTS" "$BUDGET_KB" "$DIR"
    log_kmsg "snapshot attempt=$X663_ATTEMPT delay=$DELAY"
    exit 0
fi

FREE=$(free_kb "$LOG_BASE")
case "$FREE" in
    ''|*[!0-9]*) FREE=$LOW_SPACE_KB ;;
esac
if [ "$FREE" -lt "$LOW_SPACE_KB" ]; then
    write_kv "$DIR/low-space.txt" \
        "at=$(iso_now)" \
        "free_kb=$FREE" \
        "limit_kb=$LOW_SPACE_KB" || true
    log_kmsg "logd low space free_kb=$FREE"
    exec sleep "$LOW_SPACE_SLEEP"
fi

rm -f "$DIR/low-space.txt" 2>/dev/null
write_scope "$DIR/scope.txt"
log_kmsg "logd attempt=$X663_ATTEMPT boot_id=$X663_BOOT_ID free_kb=$FREE"

if ! cmd_exists logcat; then
    record_issue "command not found: logcat"
    exec sleep "$LOW_SPACE_SLEEP"
fi

: > "$DIR/logcat" 2>/dev/null
secure_file "$DIR/logcat"
exec logcat -b all -v threadtime -f "$DIR/logcat" -r "$LOGCAT_KB" -n "$LOGCAT_FILES"
