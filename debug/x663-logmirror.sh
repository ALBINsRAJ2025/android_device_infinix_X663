#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# External log mirror

umask 027
X663_FILE_MODE=${X663_FILE_MODE:-0640}
X663_DIR_MODE=${X663_DIR_MODE:-0750}
X663_OWNER=${X663_OWNER:-0:2000}
. "${X663_LIB:-/system/bin/x663-loglib.sh}"

STATUS="$LOG_BASE/mirror-status.txt"
ERRORS="$LOG_BASE/mirror-errors.txt"
CYCLE=0

mkdir_private "$LOG_BASE" 2>/dev/null || true

while :; do
    DEST_ROOT=$(find_ext)
    if [ -z "$DEST_ROOT" ]; then
        write_kv "$STATUS" \
            "at=$(iso_now)" \
            "state=no-external-storage" || true
        [ "${X663_ONCE:-0}" = 1 ] && exit 0
        sleep "$MIRROR_INTERVAL"
        continue
    fi

    DST="$DEST_ROOT/x663-logs"
    if ! mkdir -p "$DST/data" "$DST/metadata" 2>/dev/null; then
        write_kv "$STATUS" \
            "at=$(iso_now)" \
            "state=mkdir-failed" \
            "dest=$DST" || true
        [ "${X663_ONCE:-0}" = 1 ] && exit 0
        sleep "$MIRROR_INTERVAL"
        continue
    fi

    write_mirror_readme "$DST/README.txt" 2>/dev/null || true
    copy_tree "$LOG_BASE" "$DST/data" "$LOG_BASE/.mirror-manifest-data" "$ERRORS"
    copy_tree "$EARLY_BASE" "$DST/metadata" "$LOG_BASE/.mirror-manifest-metadata" "$ERRORS"
    write_kv "$STATUS" \
        "at=$(iso_now)" \
        "state=ok" \
        "dest=$DST" \
        "primary=$LOG_BASE" \
        "early=$EARLY_BASE" \
        "free_kb=$(free_kb "$DEST_ROOT")" || true

    CYCLE=$((CYCLE + 1))
    if [ "$CYCLE" -ge "$MIRROR_SYNC_EVERY" ]; then
        cmd_exists sync && sync 2>/dev/null
        CYCLE=0
    fi

    [ "${X663_ONCE:-0}" = 1 ] && exit 0
    if [ -f "$LOG_BASE/.mirror-now" ]; then
        rm -f "$LOG_BASE/.mirror-now" 2>/dev/null
        continue
    fi
    sleep "$MIRROR_INTERVAL"
done
