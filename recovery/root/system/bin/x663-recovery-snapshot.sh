#!/system/bin/sh
# Snapshot this recovery boot's evidence into a world-readable directory.

sleep 5

BASE=/tmp/x663-logs
if [ -d /metadata ] && [ -w /metadata ]; then
    BASE=/metadata/x663-logs/current
fi
mkdir -p "$BASE" 2>/dev/null || exit 0

for f in /tmp/recovery.log /tmp/recovery.log.1; do
    [ -f "$f" ] || continue
    chmod 0644 "$f" 2>/dev/null
    cp "$f" "$BASE/$(basename "$f")" 2>/dev/null
done

dmesg > "$BASE/dmesg.txt" 2>/dev/null
getprop > "$BASE/getprop.txt" 2>/dev/null
cat /proc/cmdline > "$BASE/cmdline.txt" 2>/dev/null
cat /proc/mounts > "$BASE/mounts.txt" 2>/dev/null
cat /proc/last_kmsg > "$BASE/last_kmsg.txt" 2>/dev/null
df -k > "$BASE/df.txt" 2>/dev/null

mkdir -p "$BASE/pstore" 2>/dev/null
for f in /sys/fs/pstore/*; do
    [ -f "$f" ] || continue
    cp "$f" "$BASE/pstore/$(basename "$f")" 2>/dev/null
done

chmod 0755 "$BASE" "$BASE/pstore" 2>/dev/null
chmod 0644 "$BASE"/*.txt "$BASE"/pstore/* 2>/dev/null

[ -d /metadata/x663-logs ] && chmod -R a+rX /metadata/x663-logs 2>/dev/null
exit 0
