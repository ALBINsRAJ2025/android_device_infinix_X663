#!/system/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Shared helpers

ROOT="${X663_ROOT:-}"
LOG_BASE="${X663_LOG_BASE:-$ROOT/data/local/x663-logs}"
EARLY_BASE="${X663_EARLY_BASE:-$ROOT/metadata/x663-logs}"
FILE_MODE="${X663_FILE_MODE:-0600}"
DIR_MODE="${X663_DIR_MODE:-0700}"
OWNER="${X663_OWNER:-}"

num_or() {
    _value=$1
    _default=$2
    case "$_value" in
        ''|*[!0-9]*) printf '%s\n' "$_default" ;;
        *) printf '%s\n' "$_value" ;;
    esac
}

BUDGET_KB=$(num_or "${X663_BUDGET_KB:-}" 65536)
KEEP_ATTEMPTS=$(num_or "${X663_KEEP_ATTEMPTS:-}" 5)
LOGCAT_KB=$(num_or "${X663_LOGCAT_KB:-}" 2048)
LOGCAT_FILES=$(num_or "${X663_LOGCAT_FILES:-}" 4)
LOW_SPACE_KB=$(num_or "${X663_LOW_SPACE_KB:-}" 131072)
LOW_SPACE_SLEEP=$(num_or "${X663_LOW_SPACE_SLEEP:-}" 600)
EARLY_BUDGET_KB=$(num_or "${X663_EARLY_BUDGET_KB:-}" 6144)
EARLY_KEEP=$(num_or "${X663_EARLY_KEEP:-}" 3)
EARLY_MIN_FREE_KB=$(num_or "${X663_EARLY_MIN_FREE_KB:-}" 6144)
RECOVERY_BUDGET_KB=$(num_or "${X663_RECOVERY_BUDGET_KB:-}" 4096)
RECOVERY_KEEP=$(num_or "${X663_RECOVERY_KEEP:-}" 2)
RECOVERY_MIN_FREE_KB=$(num_or "${X663_RECOVERY_MIN_FREE_KB:-}" 6144)
MIRROR_MIN_KB=$(num_or "${X663_MIRROR_MIN_KB:-}" 16384)
MIRROR_INTERVAL=$(num_or "${X663_MIRROR_INTERVAL:-}" 60)
MIRROR_SYNC_EVERY=$(num_or "${X663_MIRROR_SYNC_EVERY:-}" 10)

iso_now() {
    date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || printf '%s\n' 1970-01-01T00:00:00Z
}

boot_id() {
    _bid=
    if [ -r "$ROOT/proc/sys/kernel/random/boot_id" ]; then
        read -r _bid < "$ROOT/proc/sys/kernel/random/boot_id" 2>/dev/null || _bid=
    fi
    printf '%s\n' "$_bid"
}

prop() {
    getprop "$1" 2>/dev/null || true
}

log_kmsg() {
    [ -w "$ROOT/dev/kmsg" ] || return 0
    printf '<6>x663: %s\n' "$*" > "$ROOT/dev/kmsg" 2>/dev/null || true
}

cmd_exists() {
    command -v "$1" >/dev/null 2>&1
}

secure_file() {
    chmod "$FILE_MODE" "$1" 2>/dev/null || true
    if [ -n "$OWNER" ]; then
        chown "$OWNER" "$1" 2>/dev/null || true
    fi
}

mkdir_private() {
    mkdir -p "$1" 2>/dev/null || return 1
    chmod "$DIR_MODE" "$1" 2>/dev/null || true
    if [ -n "$OWNER" ]; then
        chown "$OWNER" "$1" 2>/dev/null || true
    fi
    return 0
}

read_int() {
    _n=$(cat "$1" 2>/dev/null) || _n=
    case "$_n" in
        ''|*[!0-9]*) _n=0 ;;
    esac
    printf '%s\n' "$_n"
}

write_int() {
    _out=$1
    _val=$2
    _tmp="$_out.tmp.$$"
    printf '%s\n' "$_val" > "$_tmp" 2>/dev/null || {
        rm -f "$_tmp" 2>/dev/null
        return 1
    }
    mv -f "$_tmp" "$_out" 2>/dev/null || {
        rm -f "$_tmp" 2>/dev/null
        return 1
    }
    secure_file "$_out"
}

write_kv() {
    _out=$1
    shift
    _tmp="$_out.tmp.$$"
    : > "$_tmp" 2>/dev/null || return 1
    for _line in "$@"; do
        printf '%s\n' "$_line" >> "$_tmp" 2>/dev/null || {
            rm -f "$_tmp" 2>/dev/null
            return 1
        }
    done
    mv -f "$_tmp" "$_out" 2>/dev/null || {
        rm -f "$_tmp" 2>/dev/null
        return 1
    }
    secure_file "$_out"
}

ensure_issue_file() {
    _f=$1
    [ -n "$_f" ] || return 0
    [ -f "$_f" ] || : > "$_f" 2>/dev/null || true
    secure_file "$_f"
}

record_issue() {
    [ -n "${ISSUES:-}" ] || return 0
    printf '%s %s\n' "$(iso_now)" "$*" >> "$ISSUES" 2>/dev/null || true
    secure_file "$ISSUES"
}

mark_absent() {
    printf '%s\n' "$2" > "$1.absent" 2>/dev/null || true
    secure_file "$1.absent"
    record_issue "absent $1: $2"
}

capture_cmd() {
    _out=$1
    shift
    if ! cmd_exists "$1"; then
        mark_absent "$_out" "command not found: $1"
        return 0
    fi
    if "$@" > "$_out" 2>&1; then
        :
    else
        _rc=$?
        record_issue "command rc=$_rc: $*"
        if [ ! -s "$_out" ]; then
            printf 'exit=%s\n' "$_rc" > "$_out" 2>/dev/null || true
        fi
    fi
    secure_file "$_out"
}

capture_file() {
    _src=$1
    _out=$2
    if [ -d "$_src" ]; then
        mark_absent "$_out" "is a directory: $_src"
        return 0
    fi
    if [ ! -e "$_src" ]; then
        mark_absent "$_out" "missing: $_src"
        return 0
    fi
    if cp "$_src" "$_out" 2>/dev/null; then
        secure_file "$_out"
    else
        rm -f "$_out" 2>/dev/null
        mark_absent "$_out" "unreadable: $_src"
    fi
}

capture_file_capped() {
    _src=$1
    _out=$2
    _cap=$(num_or "${3:-}" 1048576)
    if [ -d "$_src" ]; then
        mark_absent "$_out" "is a directory: $_src"
        return 0
    fi
    if [ ! -e "$_src" ]; then
        mark_absent "$_out" "missing: $_src"
        return 0
    fi
    if ! cmd_exists tail; then
        capture_file "$_src" "$_out"
        return 0
    fi
    if tail -c "$_cap" "$_src" > "$_out" 2>/dev/null; then
        secure_file "$_out"
    else
        rm -f "$_out" 2>/dev/null
        mark_absent "$_out" "unreadable: $_src"
    fi
}

capture_getprop() {
    _out=$1
    if ! cmd_exists getprop; then
        mark_absent "$_out" "command not found: getprop"
        return 0
    fi
    if getprop > "$_out" 2>/dev/null; then
        :
    else
        _rc=$?
        record_issue "getprop rc=$_rc"
        if [ ! -s "$_out" ]; then
            printf 'exit=%s\n' "$_rc" > "$_out" 2>/dev/null || true
        fi
    fi
    secure_file "$_out"
}

capture_getprop_filtered() {
    _out=$1
    _pattern=$2
    if ! cmd_exists getprop; then
        mark_absent "$_out" "command not found: getprop"
        return 0
    fi
    getprop 2>/dev/null | grep -E "$_pattern" > "$_out" 2>/dev/null || true
    secure_file "$_out"
}

capture_dmesg() {
    _out=$1
    if ! cmd_exists dmesg; then
        mark_absent "$_out" "command not found: dmesg"
        return 0
    fi
    _raw="$_out.raw"
    if dmesg > "$_raw" 2>/dev/null; then
        if cmd_exists tail; then
            tail -c 1048576 "$_raw" > "$_out" 2>/dev/null || cp "$_raw" "$_out" 2>/dev/null
        else
            cp "$_raw" "$_out" 2>/dev/null
        fi
        rm -f "$_raw" 2>/dev/null
        secure_file "$_out"
    else
        _rc=$?
        rm -f "$_raw" 2>/dev/null
        record_issue "dmesg rc=$_rc"
        mark_absent "$_out" "dmesg failed"
    fi
}

capture_avc() {
    _out=$1
    if ! cmd_exists dmesg || ! cmd_exists grep; then
        mark_absent "$_out" "dmesg or grep not found"
        return 0
    fi
    dmesg 2>/dev/null | grep 'avc: ' > "$_out" 2>/dev/null || true
    secure_file "$_out"
}

capture_selinux() {
    _out=$1
    {
        if cmd_exists getenforce; then
            printf 'getenforce='
            getenforce 2>/dev/null || true
        fi
        if [ -r "$ROOT/sys/fs/selinux/enforce" ]; then
            printf 'enforce='
            cat "$ROOT/sys/fs/selinux/enforce" 2>/dev/null || true
        fi
        if [ -r "$ROOT/sys/fs/selinux/policyvers" ]; then
            printf 'policyvers='
            cat "$ROOT/sys/fs/selinux/policyvers" 2>/dev/null || true
        fi
    } > "$_out" 2>&1
    secure_file "$_out"
}

is_mounted() {
    _want=$1
    [ -r "$ROOT/proc/mounts" ] || return 1
    while read -r _src _mp _rest; do
        [ "$_mp" = "$_want" ] && return 0
    done < "$ROOT/proc/mounts"
    return 1
}

free_kb() {
    df -k "$1" 2>/dev/null | while read -r _fs _total _used _avail _rest; do
        case "$_avail" in
            ''|*[!0-9]*) continue ;;
        esac
        printf '%s\n' "$_avail"
        break
    done
}

du_kb() {
    du -sk "$1" 2>/dev/null | while read -r _size _path; do
        case "$_size" in
            ''|*[!0-9]*) continue ;;
        esac
        printf '%s\n' "$_size"
        break
    done
}

same_fs() {
    _a=$(stat -c %d "$1" 2>/dev/null) || return 1
    _b=$(stat -c %d "$2" 2>/dev/null) || return 1
    [ -n "$_a" ] && [ "$_a" = "$_b" ]
}

rotate_dirs() {
    _base=$1
    _pattern=$2
    _keep=$3
    _budget=$4
    _current=$5
    [ -d "$_base" ] || return 0
    _count=0
    _total=0
    set -- "$_base"/$_pattern
    for _dir in "$@"; do
        [ -d "$_dir" ] || continue
        _size=$(du_kb "$_dir")
        case "$_size" in
            ''|*[!0-9]*) _size=0 ;;
        esac
        _count=$((_count + 1))
        _total=$((_total + _size))
    done
    [ "$_count" -gt 0 ] || return 0
    for _dir in "$@"; do
        [ -d "$_dir" ] || continue
        [ "$_dir" = "$_current" ] && continue
        if [ "$_count" -le "$_keep" ] && [ "$_total" -le "$_budget" ]; then
            break
        fi
        _size=$(du_kb "$_dir")
        case "$_size" in
            ''|*[!0-9]*) _size=0 ;;
        esac
        rm -rf "$_dir" 2>/dev/null || continue
        _count=$((_count - 1))
        _total=$((_total - _size))
    done
}

capture_pstore() {
    _dir=$1
    if ! is_mounted "$ROOT/sys/fs/pstore"; then
        mark_absent "$_dir" "pstore not mounted"
        return 0
    fi
    if ! cmd_exists tail && ! cmd_exists dd; then
        mark_absent "$_dir" "tail and dd not found"
        return 0
    fi
    mkdir_private "$_dir" || {
        mark_absent "$_dir" "cannot create pstore directory"
        return 0
    }
    _count=0
    _total=0
    set -- "$ROOT"/sys/fs/pstore/*
    for _file in "$@"; do
        [ -f "$_file" ] || continue
        _name=${_file##*/}
        _out="$_dir/$_name"
        _ok=0
        if cmd_exists tail; then
            tail -c 1048576 "$_file" > "$_out" 2>/dev/null && _ok=1
        else
            dd if="$_file" of="$_out" bs=65536 count=16 2>/dev/null && _ok=1
        fi
        if [ "$_ok" = 1 ]; then
            secure_file "$_out"
            _count=$((_count + 1))
            _size=$(stat -c %s "$_out" 2>/dev/null)
            case "$_size" in
                ''|*[!0-9]*) _size=0 ;;
            esac
            _total=$((_total + _size))
            [ "$_total" -ge 1048576 ] && break
        else
            rm -f "$_out" 2>/dev/null
            record_issue "pstore read failed: $_file"
        fi
    done
    if [ "$_count" -eq 0 ]; then
        mark_absent "$_dir" "pstore empty"
    else
        write_int "$_dir/count" "$_count"
    fi
}

resolve_attempt() {
    STATE_DIR="${X663_STATE_DIR:-$EARLY_BASE/state}"
    X663_BOOT_ID=$(boot_id)
    _state_attempt=$(read_int "$STATE_DIR/attempt")
    _state_boot=$(cat "$STATE_DIR/boot_id" 2>/dev/null)
    _max=0
    for _dir in "$LOG_BASE"/attempt-*; do
        [ -d "$_dir" ] || continue
        _n=${_dir##*attempt-}
        case "$_n" in
            ''|*[!0-9]*) continue ;;
        esac
        [ "$_n" -gt "$_max" ] && _max=$_n
    done
    if [ -n "$_state_boot" ] && [ "$_state_boot" = "$X663_BOOT_ID" ] && [ "$_state_attempt" -gt 0 ]; then
        X663_ATTEMPT=$_state_attempt
        [ "$_max" -gt "$X663_ATTEMPT" ] && X663_ATTEMPT=$_max
    else
        X663_ATTEMPT=$((_max + 1))
        [ "$X663_ATTEMPT" -gt 0 ] || X663_ATTEMPT=1
    fi
    write_int "$STATE_DIR/attempt" "$X663_ATTEMPT" 2>/dev/null || true
    write_kv "$STATE_DIR/boot_id" "$X663_BOOT_ID" 2>/dev/null || true
}

prepare_attempt() {
    resolve_attempt
    X663_DIR="$LOG_BASE/attempt-$(printf '%04d' "$X663_ATTEMPT")"
    mkdir_private "$X663_DIR" || return 1
    if [ ! -f "$X663_DIR/meta.txt" ] || ! grep -q "^boot_id=$X663_BOOT_ID$" "$X663_DIR/meta.txt" 2>/dev/null; then
        write_kv "$X663_DIR/meta.txt" \
            "attempt=$X663_ATTEMPT" \
            "boot_id=$X663_BOOT_ID" \
            "started=$(iso_now)" \
            "bootreason=$(prop ro.boot.bootreason)" \
            "verifiedbootstate=$(prop ro.boot.verifiedbootstate)" \
            "veritymode=$(prop ro.boot.veritymode)" \
            "slot=$(prop ro.boot.slot_suffix)" \
            "uptime=$(cat "$ROOT/proc/uptime" 2>/dev/null)" || true
    fi
    return 0
}

copy_tree() {
    _src=$1
    _dst=$2
    _manifest=$3
    _err=$4
    [ -d "$_src" ] || return 1
    mkdir -p "$_dst" 2>/dev/null || return 1
    _new="$_manifest.new"
    : > "$_new" 2>/dev/null || return 1
    find "$_src" -type f 2>/dev/null | while IFS= read -r _file; do
        _rel=${_file#"$_src"/}
        case "$_rel" in
            *.tmp.*|.mirror-*|mirror-status.txt|mirror-errors.txt) continue ;;
        esac
        _size=$(stat -c %s "$_file" 2>/dev/null) || continue
        _out="$_dst/$_rel"
        if [ -f "$_manifest" ] && [ -f "$_out" ] && grep -Fqx "$_rel $_size" "$_manifest" 2>/dev/null; then
            _dsize=$(stat -c %s "$_out" 2>/dev/null)
            if [ "$_dsize" = "$_size" ]; then
                printf '%s %s\n' "$_rel" "$_size" >> "$_new"
                continue
            fi
        fi
        mkdir -p "${_out%/*}" 2>/dev/null || {
            [ -n "$_err" ] && printf '%s mkdir %s\n' "$(iso_now)" "$_out" >> "$_err" 2>/dev/null
            continue
        }
        _tmp="$_out.tmp.$$"
        if cp "$_file" "$_tmp" 2>/dev/null && mv -f "$_tmp" "$_out" 2>/dev/null; then
            secure_file "$_out"
            printf '%s %s\n' "$_rel" "$_size" >> "$_new"
        else
            rm -f "$_tmp" 2>/dev/null
            [ -n "$_err" ] && printf '%s copy %s\n' "$(iso_now)" "$_file" >> "$_err" 2>/dev/null
        fi
    done
    mv -f "$_new" "$_manifest" 2>/dev/null || rm -f "$_new" 2>/dev/null
    return 0
}

find_ext() {
    for _mp in "$ROOT"/storage/* "$ROOT"/mnt/media_rw/*; do
        [ -d "$_mp" ] || continue
        case "${_mp##*/}" in
            emulated|self|enc_emulated|runtime) continue ;;
        esac
        is_mounted "$_mp" || continue
        if [ "${X663_MIRROR_ALLOW_SAME_FS:-0}" != 1 ] && same_fs "$_mp" "$LOG_BASE"; then
            continue
        fi
        _free=$(free_kb "$_mp")
        case "$_free" in
            ''|*[!0-9]*) _free=0 ;;
        esac
        [ "$_free" -ge "$MIRROR_MIN_KB" ] || continue
        _probe="$_mp/.x663-write-test"
        : > "$_probe" 2>/dev/null || continue
        rm -f "$_probe" 2>/dev/null
        printf '%s\n' "$_mp"
        return 0
    done
    return 1
}

write_scope() {
    _out=$1
    {
        printf '%s\n' "visible: kernel ring buffer, pstore, logcat after logd, properties, init service state, mounts, free space"
        printf '%s\n' "not visible: output before early-fs, output after the logger stops, evicted logd buffers, a boot that never reaches early-fs"
    } > "$_out" 2>/dev/null || return 1
    secure_file "$_out"
}

write_mirror_readme() {
    _out=$1
    [ -f "$_out" ] && return 0
    {
        printf '%s\n' "X663 device logs"
        printf '%s\n' "Primary copy: /data/local/x663-logs"
        printf '%s\n' "This card is an optional mirror, not the only copy."
        printf '%s\n' "Files are written by root; a FAT card may not honor modes."
    } > "$_out" 2>/dev/null || return 1
    secure_file "$_out"
}
