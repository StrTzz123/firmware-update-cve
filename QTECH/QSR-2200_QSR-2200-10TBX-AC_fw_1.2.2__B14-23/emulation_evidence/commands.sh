#!/usr/bin/env bash
# 在 Tsinghua 上执行。只在本实验目录内保存文件。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B14-23"
export B=$PWD O=$PWD/out/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$ W=$PWD/_work PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data PYTHONDONTWRITEBYTECODE=1
# Preserve prior logs. Do not reuse or clean an existing workspace.
mkdir "$W"
mkdir "$O"
# Default: final setup. B14_PROFILE=try4 reproduces the control without the synthetic board revision.
case "${B14_PROFILE:-final}" in
  final) cp out/{prepare.py,guest.sh,run_vm.py} "$O/" ;;
  try4) cp out/try4/{prepare.py,guest.sh,run_vm.py} "$O/" ;;
  *) echo "B14_PROFILE must be final or try4" >&2; rmdir "$W" "$O"; exit 2 ;;
esac
cp out/collect.py "$O/"
function list_lab_qemu() {
    pgrep -a qemu-system | grep -F -- "$W/" || true
}
function finish_b1423() {
    cd "$B"
    list_lab_qemu > "$O/pgrep.final"
    sha256sum -c "$O/sample.sha256" > "$O/sample.verify"
    date -u > "$O/end.utc"
    if [[ ! -s "$O/pgrep.final" && "$W" == "$HOME/lab_runs/B14-23/_work" ]]; then
        rm -rf -- "$W"
    else
        echo 'Check VM process before cleanup.' >&2
    fi
}
trap finish_b1423 EXIT
mkdir -p "$O" "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
date -u > "$O/start.utc"
list_lab_qemu > "$O/pgrep.before" || true
sha256sum sample.fw > "$O/sample.sha256"
cmp "$B/out/sample.sha256" "$O/sample.sha256"
"$PY" emu_boot_probe.py --help > "$O/probe-help.txt"
unzip -l sample.fw > "$O/archive.txt"
unzip -p sample.fw 'QSR-2200-10TBX-AC_1.2.2.bin' > "$W/firmware.bin"
file "$W/firmware.bin" > "$O/container.txt"
od -Ax -t x1z -N 256 "$W/firmware.bin" >> "$O/container.txt"
HOME=$W binwalk "$W/firmware.bin" > "$O/binwalk.txt" 2>&1 || true
tar -tvf "$W/firmware.bin" > "$O/tar.txt"
mkdir -p "$W/payload"
tar -xf "$W/firmware.bin" --no-same-owner -C "$W/payload" ./Image ./dtb ./METAINFO ./OPTMETA ./bootloader
file "$W"/payload/* > "$O/payload.txt"
cat "$W/payload/METAINFO" "$W/payload/OPTMETA" >> "$O/payload.txt"
od -Ax -t x1z -N 128 "$W/payload/Image" >> "$O/payload.txt"
HOME=$W binwalk "$W/payload/Image" > "$O/image-scan.txt" 2>&1 || true
head -40 "$O/image-scan.txt"
"$PY" - <<'PY' > "$O/image-layout.txt"
from pathlib import Path
import re,struct,zlib,os
p=Path('_work')
f=(p/'payload/Image').read_bytes()
start,size=struct.unpack_from('<II',f,8)
print('zimg start/size',hex(start),size)
d=zlib.decompress(f[start:start+size],31)
(p/'Image').write_bytes(d)
print('Image',len(d),d[:64].hex())
for pat in [b'Linux version ',b'IKCFG_ST',b'070701',b'TRAILER!!!',b'hsqs',b'\x1f\x8b\x08',b'\xfd7zXZ\x00',b'\x28\xb5\x2f\xfd',b'\x04\x22\x4d\x18']:
    offsets=[m.start() for m in re.finditer(re.escape(pat),d)]
    print(pat,len(offsets),offsets[:15],offsets[-4:])
    if pat==b'Linux version ' and offsets: print(d[offsets[0]:offsets[0]+240])
    if pat==b'IKCFG_ST' and offsets: (Path(os.environ['O'])/'kernel.config').write_bytes(zlib.decompress(d[offsets[0]+8:],31))
PY
file "$W/Image" >> "$O/image-layout.txt"
cat "$O/image-layout.txt"
"$PY" - <<'PY' >> "$O/image-layout.txt"
from pathlib import Path, PurePosixPath
import lzma,stat
p=Path('_work')
d=(p/'Image').read_bytes()
xz=lzma.LZMADecompressor()
offset=19564440
raw=xz.decompress(d[offset:])
assert xz.eof and raw.startswith(b'070701')
print('initramfs XZ offset/length, unpacked bytes',offset,len(d)-offset-len(xz.unused_data),len(raw))
(p/'root.cpio').write_bytes(raw)
i=0
seen=set()
links=set()
while raw[i:i+6]==b'070701':
    h=[int(raw[i+j:i+j+8],16) for j in range(6,110,8)]
    name=raw[i+110:i+109+h[11]].decode()
    if name=='TRAILER!!!': break
    path=PurePosixPath(name)
    assert not path.is_absolute() and '..' not in path.parts and path not in seen
    seen.add(path)
    if stat.S_ISLNK(h[1]): links.add(path)
    i=((i+110+h[11]+3)//4*4+h[6]+3)//4*4
assert name=='TRAILER!!!' and not any(anc in links for n in seen for anc in n.parents)
print(len(seen),'entries,',len(links),'symlinks')
PY
sha256sum _work/payload/{Image,dtb,bootloader} _work/Image _work/root.cpio > "$O/extracted.sha256"
cmp "$B/out/extracted.sha256" "$O/extracted.sha256"
cpio -itv --quiet < "$W/root.cpio" > "$O/cpio.txt"
mkdir -p "$W/rootfs"
(cd "$W/rootfs"; cpio --no-absolute-filenames --no-preserve-owner -idm --quiet < "$W/root.cpio") > "$O/extract.log" 2>&1 || echo "cpio exit=$?" >> "$O/extract.log"
tail -2 "$O/image-layout.txt"; head -20 "$O/extract.log"; ls -la "$W/rootfs"
{
  cat "$O/sample.sha256" "$O/archive.txt" "$O/tar.txt"
  file "$W"/payload/* "$W/Image"
  cat "$W/payload/OPTMETA"; echo
  cat "$O/image-layout.txt"
  (cd "$W/rootfs"
   file init sbin/init bin/busybox qtech/* usr/sbin/{rsyslogd,sshd,zebra} sbin/ss
   for f in bin/busybox qtech/{qdman,qdipc,qprobe,qpwe} usr/sbin/{rsyslogd,sshd,zebra} sbin/ss; do
     echo "== $f =="; readelf -h "$f"
   done)
  echo '== Original CPIO (includes dev/console) =='
  cat "$O/cpio.txt"
} > "$O/layout.txt"
(cd "$W/rootfs"; cat init etc/inittab etc/fstab qtech/start.sh) > "$O/startup.txt"
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B14-23/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > "$O/boot.exit"
if [[ ! -s "$O/boot.json" ]]; then
  "$PY" -m json.tool "$O/boot.log" >/dev/null && cp "$O/boot.log" "$O/boot.json"
fi
cat "$O/boot.log"
list_lab_qemu > "$O/pgrep.probe" || true
qemu-system-aarch64 --version > "$O/qemu-version.txt"
rc=0
timeout -k 5s 55s qemu-system-aarch64 -machine virt,gic-version=3 -cpu cortex-a57 -smp 4 -m 2048 -accel tcg -nodefaults -display none -serial stdio -monitor none -nic none -no-reboot -kernel "$W/Image" -append 'earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 keep_bootcon loglevel=8 ignore_loglevel panic=-1' </dev/null > "$O/native.log" 2>&1 || rc=$?
echo "$rc" > "$O/native.exit"
list_lab_qemu > "$O/pgrep.native" || true
tail -30 "$O/native.log"
base=https://mirrors.tuna.tsinghua.edu.cn/debian/dists/bookworm/main/installer-arm64/current/images
mkdir -p "$W/netboot/debian-installer/arm64"
(
cd "$W"
for f in SHA256SUMS netboot/debian-installer/arm64/linux netboot/debian-installer/arm64/initrd.gz; do
    curl -q -fsSL --max-time 140 --retry 2 "$base/$f" -o "$f" || curl -q -fsSL --max-time 140 --retry 2 "https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images/$f" -o "$f"
done
grep -E ' (\./)?netboot/debian-installer/arm64/(linux|initrd.gz)$' SHA256SUMS > "$O/debian.sha256"
[[ $(wc -l < "$O/debian.sha256") = 2 ]]
sha256sum -c "$O/debian.sha256" > "$O/debian-check.txt"
# Check against the exact hashes observed during the recorded experiment.
sha256sum -c "$B/out/debian.sha256" >> "$O/debian-check.txt"
file netboot/debian-installer/arm64/* >> "$O/debian-check.txt"
gzip -dc netboot/debian-installer/arm64/initrd.gz | cpio --quiet -it > "$W/installer-files.txt"
)
cat "$O/debian-check.txt"
grep -E 'virtio|failover|net\.ko|/modules.dep$' "$W/installer-files.txt" | head -70
distro=https://mirrors.tuna.tsinghua.edu.cn/debian
curl -q -fsSL --max-time 100 --retry 2 "$distro/dists/bookworm/main/binary-arm64/Packages.xz" -o "$W/Packages.xz"
xz -dc "$W/Packages.xz" | awk 'BEGIN{RS="";FS="\n"} $1=="Package: linux-image-6.1.0-50-arm64-unsigned" {print $0}' > "$O/debian-package.txt"
pkg=$(awk '/^Filename: / {print $2}' "$O/debian-package.txt")
[[ "$pkg" == pool/main/l/linux/linux-image-6.1.0-50-arm64-unsigned_*_arm64.deb ]]
curl -q -fsSL --max-time 180 --retry 2 "$distro/$pkg" -o "$W/kernel.deb"
(cd "$W"; awk '/^SHA256: / {print $2"  kernel.deb"}' "$O/debian-package.txt" | sha256sum -c - >> "$O/debian-check.txt")
(cd "$W"; awk '/^SHA256: / {print $2"  kernel.deb"}' "$B/out/debian-package.txt" | sha256sum -c - >> "$O/debian-check.txt")
dpkg-deb --fsys-tarfile "$W/kernel.deb" > "$W/linux.tar"
tar -tf "$W/linux.tar" > "$W/linux-files"
head "$W/linux-files"; tail "$W/linux-files"

{
    echo '=== DTB ==='
    strings "$W/payload/dtb" | grep -E 'qtech,qsr|^baikal,bm1000$|^arm,cortex-a57$|uart|serial@|stdout-path'
    echo '=== firmware builtins ==='
    grep -E 'kernel/drivers/tty/serial|virtio|ethernet/|mmc/host|serial/amba' "$W"/rootfs/lib/modules/*/modules.builtin
    echo '=== board-specific modules ==='
    for f in "$W"/rootfs/lib/modules/*/extra/*.ko; do file "$f"; strings "$f" | grep -E '^vermagic='; done
} > "$O/hardware.txt"
# Development attempts are described in README_run.md, with the actual argv in try*/qemu.cmd.
# Replay the final recipe only, following the probe and original kernel test.
"$PY" "$O/prepare.py" > "$O/prepare.log" 2>&1
echo '=== virtual kernel ===' >> "$O/hardware.txt"
grep -E 'CONFIG_(VIRTIO_PCI|VIRTIO_NET|MMC_BLOCK|MMC_SDHCI_PCI|EXT4_FS|VFAT_FS|SERIAL_AMBA_PL011|SERIAL_AMBA_PL011_CONSOLE)=' "$W/kernel.config" >> "$O/hardware.txt"
"$PY" "$O/run_vm.py" > "$O/runner.log" 2>&1
"$PY" "$O/collect.py" "$O"
cat "$O/vm.json"
echo "$O"
test -s "$O/netstat.txt"
test -s "$O/probes.txt"
