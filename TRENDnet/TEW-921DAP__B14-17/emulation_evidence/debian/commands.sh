#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-17/out/debian/commands.sh'
# Each replay keeps new evidence under out/replay-...; archived logs are never overwritten.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B14-17"
B=$PWD
S=$B/out/debian
W=$B/_work
mkdir "$W" || { echo "_work already exists. No files changed." >&2; exit 1; }
O=$(mktemp -d "$S/replay-XXXXXXXX")
echo "$O"
cleanup_run() {
    local rc=$?
    trap - EXIT
    if pgrep -a qemu-system | grep -F "$W/initrd." >/dev/null; then
        echo "QEMU still running. Keeping $W." >&2
        exit 1
    fi
    rm -rf -- "$W"
    { date -Is; sha256sum sample.fw; pgrep -a qemu-system | cut -d' ' -f1-2 || :; } >"$O/cleanup.txt"
    exit "$rc"
}
trap cleanup_run EXIT
mkdir -p "$W"/{tmp,home,cache}
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1 GOCACHE=$W/gocache GOPATH=$W/go GOTELEMETRY=off
for f in pack.py early.sh watch.sh run.py verify.py; do cp "$S/$f" "$O/"; done
echo 'f2398e28a58594820f09cd883f179d41b73c9eae035c928bda5d5227a3b24d3b  sample.fw' | sha256sum -c -
cat emu_boot_probe.py >/dev/null


{ date -Is; sha256sum sample.fw; file sample.fw; od -Ax -t x1z -N 192 sample.fw; HOME=$PWD/_work/home binwalk sample.fw; } >"$O/inspect.log" 2>&1

7z x -o"$W/archive" sample.fw >"$O/extract.log" 2>&1
F=$W/archive/TEW921DAP_FW2.17B02.bin
{ file "$F"; od -Ax -t x1z -N 160 "$F"; HOME="$W/home" binwalk "$F"; } >"$O/inner.log" 2>&1

dd if="$F" of="$W/flash.ubi" bs=131072 iflag=skip_bytes skip=2136 count=260 status=none
ubireader_display_info "$W/flash.ubi" >"$O/ubi.log" 2>&1
ubireader_extract_images -o "$W/volumes" "$W/flash.ubi" >>"$O/extract.log" 2>&1

R=$W/rootfs
for v in ubi_rootfs wifi_fw; do
    d=$v; if [ "$v" = ubi_rootfs ]; then d=rootfs; fi
    unsquashfs -no-progress -processors 2 -d "$W/$d" "$W"/volumes/*/*_vol-"$v".ubifs >>"$O/extract.log" 2>&1 || { rc=$?; echo "unsquashfs $v exit=$rc" >>"$O/extract.log"; [ "$rc" = 2 ]; }
done

{
    cat "$O/inspect.log" "$O/inner.log"
    file "$W"/volumes/*/*
    head -c 240 "$W"/volumes/*/*-kernel.ubifs | strings
    (cd "$R"
     for f in init sbin/init sbin/procd sbin/ubusd bin/busybox usr/nginx/sbin/nginx usr/sbin/uhttpd www/cgi/ssi; do
         echo "=== /$f ==="; file "$f"
         if [ "$f" != init ]; then readelf -h "$f"; fi
     done
     cat etc/openwrt_release etc/inittab
     echo '=== /www/index.html /www/main.html ==='
     sha256sum www/index.html www/main.html)
    for v in ubi_rootfs wifi_fw; do
        echo "=== $v (on-disk metadata) ==="
        unsquashfs -lln "$W"/volumes/*/*_vol-"$v".ubifs
    done
} >"$O/layout.txt" 2>&1

# The shipped probe returns before --json on UnsupportedArch. Keep its stdout verbatim.

probe_status=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B14-17/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || probe_status=$?
echo "$probe_status" > "$O/boot.exit"
if [ ! -f "$O/boot.json" ]; then
    python -m json.tool "$O/boot.log" >/dev/null && cp "$O/boot.log" "$O/boot.json"
fi

grep -Fq 'UnsupportedArch' "$O/boot.log" || { echo 'Different probe outcome, inspect boot.log'; exit 1; }

# Package filenames and hashes pinned from bookworm/main/binary-arm64/Packages.xz.

K=6.1.0-50-cloud-arm64
M=https://mirrors.tuna.tsinghua.edu.cn/debian
P=pool/main/l/linux-signed-arm64/linux-image-6.1.0-50-cloud-arm64_6.1.176-1_arm64.deb
H=9d41a53f5d687ae1a33cf546d0ed8be955f72e5f9e97b2b4e45e41dff3353b97
{
  echo "$M/$P"; echo "$H"
  curl -q -fsSL --max-time 150 --retry 2 "$M/$P" -o "$W/kernel.deb" || curl -q -fsSL --max-time 150 --retry 2 "https://deb.debian.org/debian/$P" -o "$W/kernel.deb"
  echo "$H  $W/kernel.deb" | sha256sum -c -
  dpkg-deb -x "$W/kernel.deb" "$W/deb"
  file "$W/deb/boot/vmlinuz-$K"
  sha256sum "$W/deb/boot/vmlinuz-$K"
  grep -E '^CONFIG_(VIRTIO.*|DEVTMPFS.*|BRIDGE|VLAN_8021Q|SERIAL_AMBA_PL011.*|SQUASHFS.*|BLK_DEV_INITRD|RD_GZIP|IP_PNP)=' "$W/deb/boot/config-$K"
  qemu-system-aarch64 --version
} >"$O/kernel.txt" 2>&1

P=pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_arm64.deb
H=732c9135564fc71337e0e05fb4da4d11e6c28c1834bce3e405e575afef2a52f5
{
  echo "$M/$P"; echo "$H"
  curl -q -fsSL --max-time 90 --retry 2 "$M/$P" -o "$W/bb.deb" || curl -q -fsSL --max-time 90 --retry 2 "https://deb.debian.org/debian/$P" -o "$W/bb.deb"
  echo "$H  $W/bb.deb" | sha256sum -c -
  dpkg-deb -x "$W/bb.deb" "$W/bb"
  file "$W/bb/bin/busybox"
} >>"$O/kernel.txt" 2>&1

python "$O/pack.py" "$W" "$O" "$K" >"$O/pack.log" 2>&1

python "$O/run.py" "$W" "$O" "$K"

python "$O/verify.py" "$R" "$O" >"$O/verify.txt"
cat "$O/verify.txt"
