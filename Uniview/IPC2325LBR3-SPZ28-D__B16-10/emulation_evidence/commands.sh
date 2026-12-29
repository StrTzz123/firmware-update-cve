#!/usr/bin/env bash
# Run on Tsinghua, from the supplied lab. Replaces the run logs in out/.
set -eu
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-10" || exit 1
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/_work/tmp" XDG_CACHE_HOME="$PWD/_work/cache" XDG_CONFIG_HOME="$PWD/_work/config" PYTHONNOUSERSITE=1 LC_ALL=C
umask 077
lab=$PWD
py=$HOME/.conda/envs/iotverify/bin/python
h=$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness
test -f sample.fw && test -f emu_boot_probe.py || exit 1
mkdir -p out
mkdir _work || { echo 'Existing _work, stopping.' >&2; exit 1; }
# Run after all foreground QEMU children have returned. Do not touch unrelated VMs.
finish_lab_run() {
  cd "$lab" || return 1
  [ "$lab" = "$HOME/lab_runs/B16-10" ] || return 1
  local listing
  listing=$(pgrep -a qemu-system || [ "$?" -eq 1 ]) || return 1
  printf '%s\n' "$listing" | awk 'NF>=2 {print $1,$2}' >out/qemu.after
  if printf '%s\n' "$listing" | grep -Fq "$lab/"; then
    echo "A B16-10 process remains. Keeping its work directory." >&2
    return 1
  fi
  {
    date -u
    echo "pgrep -a qemu-system | grep -F '$lab/' returned no matches"
    if [ -d _work ] && [ ! -L _work ]; then rm -rf -- "$lab/_work" || return 1; fi
    test ! -e "$lab/_work" || return 1
    echo '_work absent'
    sha256sum sample.fw
    sed -n '2p' out/outer.txt | sha256sum -c -
  } >out/cleanup.txt
}
trap finish_lab_run EXIT
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
pgrep -a qemu-system | awk '{print $1,$2}' >out/qemu.before
(date -u; sha256sum sample.fw; file sample.fw; 7z l sample.fw) >out/outer.txt
7z x -o_work/outer sample.fw >out/unpack.log
7z x -o_work/extra _work/outer/customize.zip >>out/unpack.log
unsquashfs -s _work/outer/program.bin >>out/unpack.log
unsquashfs -no-progress -p 4 -d _work/rootfs _work/outer/program.bin >>out/unpack.log 2>&1
{
  cat out/outer.txt
  file _work/outer/*
  cat _work/outer/VERSION _work/outer/verinfo.ver; echo
  7z l _work/outer/customize.zip
  unsquashfs -s _work/outer/program.bin
  ( cd _work/rootfs
    printf '\n=== init and major binaries ===\n'
    ls -ld init sbin/init bin/sh www
    for f in bin/busybox program/bin/{mwareserver,daemon,property_service,comm_init,manuinfotool,update_http,update_move,sdk_update,maintain} program/lib/{libsdkserver,libdriver}.so; do
      file "$f"; readelf -h "$f"; readelf -A "$f"; readelf -d "$f" | grep NEEDED || :
    done
    printf '\n=== Regular ELF files ===\n'
    find . -type f -exec file {} + | grep ' ELF ' | sort
  )
  printf '\n=== original SquashFS entries (including symlink targets) ===\n'
  unsquashfs -lln _work/outer/program.bin
} >out/layout.txt 2>&1
export GOCACHE="$lab/_work/go-cache" GOPATH="$lab/_work/go" GOTELEMETRY=off
# On NoWebDaemon the helper returns before opening --json, so preserve the printed JSON.
: >out/boot.json
code=0
(cd "$HOME/IotAgentQemu" && "$py" "$lab/emu_boot_probe.py" --rootfs "$lab/_work/rootfs" --probe "GET /" --json "$lab/out/boot.json") >out/boot.log 2>&1 || code=$?
printf '%s\n' "$code" >out/boot.exit
if [ ! -s out/boot.json ]; then
  "$py" -m json.tool out/boot.log >/dev/null 2>&1 && cp out/boot.log out/boot.json
fi
# Re-extract for initramfs with the original mode bits inside the private parent.
(umask 000; unsquashfs -no-progress -p 4 -d _work/image _work/outer/program.bin) >>out/unpack.log 2>&1
dd if=_work/outer/uimage.bin of=_work/zImage bs=64 skip=1 status=none
(
 date -u
 qemu-system-arm --version
 file _work/zImage
 sha256sum _work/zImage "$HOME"/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
 cd _work/image
 ls -ld bin/busybox sbin/init etc/inittab program/bin/mwareserver program/www/index.htm
 for s in etc/inittab etc/init.d/rcS etc/init.d/S30ambrwfs etc/init.d/S80network program/bin/init.sh program/bin/mware_init.sh; do
   echo "--- $s"
   grep -anE '^[^#].*(sysinit|once:|respawn|mtd |/config$|/program$|init|telnetd|DEVICENAME|manuinfotool|udhcpc|exit 1|cfgtool|mwareserver|daemon |maintain|property_service|/proc/driver/)|^(ipaddr=|netdev=|telnetd|DEVICENAME=|/program/bin/mware_init|/program/bin/property_service|/bin/mount)' "$s" | iconv -f gb18030 -t UTF-8 -c || :
 done
 for s in program/www/{mongoose_http.conf,mongoose_https.conf,index.htm}; do echo "--- $s"; cat "$s"; echo; done
) >out/startup.txt 2>&1
(
  set -o pipefail
  cd _work/image
  find . -print0 | cpio --null --quiet -o -H newc --owner=0:0 | gzip -1n >../stock.cpio.gz
)
(
 cd _work
 date -u
 rc=0
 timeout -k 3s 18s qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512 -accel tcg -nodefaults -display none -monitor none -no-reboot -nic none -serial file:../out/vendor-console.log -pidfile "$lab/_work/stock.pid" -kernel zImage -initrd stock.cpio.gz -append "console=ttyAMA0,115200 earlycon=pl011,0x09000000 rdinit=/init loglevel=8 panic=0" || rc=$?
 echo "exit=$rc"
 wc -c ../out/vendor-console.log
 date -u
) >out/vendor-qemu.log 2>&1
"$py" out/build-initrd.py
gzip -t _work/virt.cpio.gz
"$py" out/run-vm.py
"$py" out/build-initrd.py out/diagnostic.sh
"$py" out/run-vm.py diagnostic
"$py" out/build-initrd.py out/factory.sh
"$py" out/run-vm.py factory
(
  echo '=== Vendor modules and corresponding guest version ==='
  for f in _work/image/lib/modules/3.18.30/extra/{kmanuparse,kgpio,kruntime}.ko "$HOME/datasets/kernels/arm_virt/modules/virtio_net.ko"; do
    file "$f"
    readelf -p .modinfo "$f" | grep -E 'vermagic=|description=|parmtype='
  done
  sed -n '95,114p' _work/image/program/bin/init.sh | iconv -c -f gb18030 -t UTF-8
  echo '=== Kernel identity and machine hints from uncompressed vendor kernel ==='
  "$py" - <<'PY'
import re, lzma, struct, gzip
from pathlib import Path
z=Path('_work/zImage').read_bytes()
print('zImage length, start/end:',len(z),struct.unpack_from('<II',z,40))
pos=z.index(b'\xfd7zXZ\x00\x00\x01')
v=lzma.LZMADecompressor().decompress(z[pos:],max_length=48*1024*1024)
print('XZ offset / uncompressed bytes:',pos,len(v))
for s in re.findall(rb'[ -~]{6,}',v):
    if re.match(rb'^(Linux version |MStar |MSTAR |mstar,|sstar,|SigmaStar |.*[Ii]nfinity[0-9]|.*[Mm][Ss]tar [Ii]nfinity|MS_[IM]|SStar )',s) and len(s)<300:
        print(s.decode())
a=v.find(b'IKCFG_ST')
if a>=0:
    cfg=gzip.decompress(v[a+8:v.index(b'IKCFG_ED',a+8)])
    for s in cfg.splitlines():
        if re.search(rb'CONFIG_(ARCH_(MSTAR|SSTAR|VIRT|MULTI_V7)|MACH_(MSTAR|SSTAR|INFINITY)|BLK_DEV_INITRD|RD_GZIP|SERIAL_AMBA_PL011|VIRTIO|ARM_APPENDED_DTB|PHYS_OFFSET|ARM_PATCH_PHYS_VIRT)',s):
            print(s.decode())
PY
  echo '=== qemu-system-arm machine types ==='
  qemu-system-arm -machine help
) >out/platform.txt 2>&1
"$py" out/verify.py >out/verification.txt
