#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-26/out/commands.sh'
# No arguments: repeat the probe and the instrumented full-system boot.
# --original: also run the original board kernel. --build: rebuild the BE8 kernel.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1
cd "$HOME/lab_runs/B09-26"
D="$PWD"
W="$D/_work"
O="$D/out"
P="$HOME/.conda/envs/iotverify/bin/python"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_RUNTIME_DIR="$W/run" PYTHONNOUSERSITE=1

BASE=$O
rebuild=0
vendor=0
for opt in "$@"; do
    case "$opt" in
        --build) rebuild=1 ;;
        --original) vendor=1 ;;
        *) echo 'Usage: commands.sh [--original] [--build]' >&2; exit 2 ;;
    esac
done
sha256sum -c "$BASE/sample.sha256"
(cd "$BASE" && sha256sum -c virt-be8.sha256)
if pgrep -a qemu-system | grep -F -- '-name B09-26-' >/dev/null; then
    echo "A B09-26 VM is already active" >&2; exit 1
fi
O=$(mktemp -d "$BASE/replay-$(date +%Y%m%d-%H%M%S)-XXXXXX")
echo "$O"
mkdir "$W" || { echo "Existing _work left untouched" >&2; exit 1; }
finish_replay() {
    cd "$D" || return
    rm -rf -- "$W"
    { date -Is; sha256sum -c "$BASE/sample.sha256"
      echo "pgrep -a qemu-system (filtered to B09-26)"
      (pgrep -a qemu-system || :) | awk '/-name B09-26-/ || /lab_runs\/B09-26\// {print; n++} END {print "matched=" n+0}'
      test ! -e "$W" && echo "_work removed"
    } > "$O/cleanup.txt"
}
trap finish_replay EXIT
trap 'exit 130' INT HUP TERM

mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR" "$W/home" "$W/archive"
sha256sum sample.fw > "$O/sample.sha256"
"$P" -m zipfile -e sample.fw "$W/archive"
IMG=$(printf '%s' "$W"/archive/*_nos.img)
{ date -Is
file sample.fw
"$P" -m zipfile -l sample.fw
file "$W"/archive/*
sha256sum "$W"/archive/*
od -Ax -tx1z -N 320 "$IMG"
HOME="$W/home" binwalk "$IMG"
} > "$O/container.txt" 2>&1
dd if="$IMG" of="$W/uImage" bs=256 skip=1 status=none
tail -c +65 "$W/uImage" | gzip -dc > "$W/Image"
{ file "$W/Image"; stat -c '%s bytes' "$W/Image"
od -Ax -tx1z -N 128 "$W/Image"
strings -a "$W/Image" | grep -m 10 -E '^Linux version |^console=|^root=|^Kernel command line|^Booting Linux |^Uncompressing Linux|^ARMv[5-8] '
HOME="$W/home" binwalk "$W/Image"
} > "$O/kernel.txt" 2>&1
"$P" - "$W" <<'PY' > "$O/initramfs.txt"
import pathlib,zlib,sys,struct
w=pathlib.Path(sys.argv[1])
u=(w/'uImage').read_bytes()
crc=struct.unpack('>I',u[24:28])[0]
assert zlib.crc32(u[64:]) == crc
print(f'uImage data CRC verified {crc:#010x}')
k=(w/'Image').read_bytes()
for off,name in [(3701072,'kconfig'),(5140120,'root.cpio')]:
    d=zlib.decompressobj(31)
    raw=d.decompress(k[off:])
    assert d.eof
    print(name, hex(off), 'compressed bytes',len(k)-off-len(d.unused_data),'unpacked',len(raw),raw[:32])
    (w/name).write_bytes(raw)
PY
file "$W/root.cpio" >> "$O/initramfs.txt"
cpio -itv < "$W/root.cpio" > "$W/list" 2>> "$O/initramfs.txt"
R="$W/rootfs"
mkdir -p "$R"
cd "$R"
cpio -idmu --no-absolute-filenames --no-preserve-owner --nonmatching 'dev/*' < "$W/root.cpio" 2>> "$O/initramfs.txt"
xz -dc --format=lzma nos.lzma > "$W/nos"
{ cat "$O/container.txt" "$O/initramfs.txt"
echo '==== Original initramfs entries (devices retained in cpio only) ===='
cat "$W/list"
echo '==== ELF headers and attributes ===='
for f in bin/busybox nos_console lib/ld-2.18.so lib/modules/cpld_kernel.ko "$W/nos"; do
 file "$f"; readelf -h "$f"; readelf -A "$f"; readelf -l "$f" | grep -F 'interpreter' || true
 readelf -d "$f" | grep NEEDED || true
done
file nos.lzma; sha256sum nos.lzma "$W/nos"
} > "$O/layout.txt"
{ for f in etc/inittab etc/init.sh etc/fstab etc/profile; do echo "===== $f"; cat "$f"; done
} > "$O/startup.txt"
cd "$D"
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B09-26/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json") > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -e "$O/boot.json" ] && "$P" -m json.tool "$O/boot.log" >/dev/null 2>&1; then
    cp "$O/boot.log" "$O/boot.json"
fi
# emu_boot_probe exits before writing a JSON file on UnsupportedArch.
# The original stdout is preserved verbatim as boot.log and boot.json.
if ((vendor)); then
    source "$BASE/original.sh"
fi
if ((rebuild)); then
    source "$BASE/rebuild.sh"
else
    cp "$BASE/virt-be8.uImage" "$W/virt.uImage"
fi
cp "$BASE/virt.py" "$BASE/lab_check.sh" "$O/"
cp "$O/lab_check.sh" "$O/lab_early.sh"
cd "$W"
mkdir -p overlay
cp "$O/lab_early.sh" overlay/lab_early
chmod 755 overlay/lab_early
cp root.cpio observed.cpio
(cd overlay && printf '%s\n' lab_early | cpio -o -H newc --owner=0:0) >> observed.cpio
cd "$D"
"$P" "$O/virt.py" "$W" "$O" observed 121
sha256sum -c "$BASE/sample.sha256"
