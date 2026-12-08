#!/system/bin/sh
# Snapshot this recovery boot's evidence for adb pull.

# adbd (shell uid) can read only shell_data_file; tmpfs has no xattr here.
PULL_DIR=/tmp/x663-logs
STORE_DIR=/metadata/x663-logs/current

collect() {
    dir="$1"
    mkdir -p "$dir/pstore" 2>/dev/null

    for f in /tmp/recovery.log /tmp/recovery.log.1; do
        [ -f "$f" ] && cp -f "$f" "$dir/$(basename "$f")" 2>/dev/null
    done
    dmesg > "$dir/dmesg.txt" 2>/dev/null
    getprop > "$dir/getprop.txt" 2>/dev/null
    cat /proc/cmdline > "$dir/cmdline.txt" 2>/dev/null
    cat /proc/mounts > "$dir/mounts.txt" 2>/dev/null
    cat /proc/last_kmsg > "$dir/last_kmsg.txt" 2>/dev/null
    df -k > "$dir/df.txt" 2>/dev/null

    for f in /sys/fs/pstore/*; do
        [ -f "$f" ] && cp -f "$f" "$dir/pstore/$(basename "$f")" 2>/dev/null
    done

    chmod 0755 "$dir" "$dir/pstore" 2>/dev/null
    chmod 0644 "$dir"/*.txt "$dir"/recovery.log* "$dir"/pstore/* 2>/dev/null
}

mkdir -p "$PULL_DIR" 2>/dev/null
if ! grep -q " $PULL_DIR " /proc/mounts; then
    mount -t tmpfs -o context=u:object_r:shell_data_file:s0,size=32m,mode=0755 \
        tmpfs "$PULL_DIR" 2>/dev/null
    if grep -q " $PULL_DIR " /proc/mounts; then
        echo "<6>x663: snapshot tmpfs mounted as shell_data_file" > /dev/kmsg 2>/dev/null
    else
        echo "<6>x663: snapshot tmpfs mount failed" > /dev/kmsg 2>/dev/null
    fi
fi

collect "$PULL_DIR/current"

if [ -d /metadata ] && [ -w /metadata ]; then
    collect "$STORE_DIR"
fi

exit 0
