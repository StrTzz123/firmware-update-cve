#!/usr/bin/env bash
# Run on Tsinghua: bash ~/lab_runs/B10-20/out/commands.sh
# A new run goes to out/replay-... and never overwrites the original logs.
# Default: repeat the usable boot. WITH_BASELINES=1 also repeats the earlier attempts.
set -eu
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-20"
export B=$PWD O=$PWD/out W=$PWD/_work
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data
export PYTHONNOUSERSITE=1
export LC_ALL=C
umask 077
src=$O
O=$src/replay-$(date -u +%Y%m%dT%H%M%SZ)-$$
test -f "$B/sample.fw" && test -d "$HOME/IotAgentQemu" || exit 1
sha256sum -c "$src/sample.sha256"
mkdir "$O"
mkdir "$W" || { echo "Existing work directory, leave it intact" >&2; exit 1; }
finish_run() {
  cd "$B"
  if pgrep -a qemu-system | grep -F -- '-name B10-20-' > "$O/owned.after"; then
    echo "B10-20 VM still present. See $O/owned.after" >&2
    return 1
  fi
  [ "$W" = "$B/_work" ] && rm -rf -- "$W"
  pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu.after" || :
  sha256sum -c "$src/sample.sha256" > "$O/integrity.txt"
  date -u > "$O/end.utc"
  echo "$O"
}
trap finish_run EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
cp "$src"/{mkinitrd.py,runvm.py,native.sh,virt.sh,defaults.sh,ramcfg.sh,lan.sh,browser.sh,diagnostics.sh,index.sh,summarize.py,lab_config.c,build.sha256,kernel-package.txt} "$O/"
(cd "$HOME/IotAgentQemu" && ~/.conda/envs/iotverify/bin/python "$B/emu_boot_probe.py" --help > "$O/usage.txt")
date -u > "$O/start.utc"
sha256sum sample.fw > "$O/sample.sha256"
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu.before" || :
python -m zipfile -l sample.fw > "$O/archive.txt"
python -m zipfile -e sample.fw "$W"
export IMG=$W/RAX120-V1.0.0.84.img
file "$IMG" > "$O/image.txt"
od -Ax -t x1z -N 256 "$IMG" >> "$O/image.txt"
HOME="$W" binwalk "$IMG" > "$O/scan.txt" 2>&1 || :
export IMG=$W/RAX120-V1.0.0.84.img R=$W/rootfs
unsquashfs -ll -o 5767296 "$IMG" > "$O/squashfs.lst" 2>&1
unsquashfs -no-progress -processors 4 -d "$R" -o 5767296 "$IMG" > "$O/unsquashfs.log" 2>&1 || echo "unsquashfs status $?" >> "$O/unsquashfs.log"
{
  cat "$O/sample.sha256" "$O/archive.txt" "$O/image.txt" "$O/scan.txt" "$O/unsquashfs.log"
  (cd "$R"
   for exe in init sbin/init sbin/procd bin/busybox usr/sbin/lighttpd usr/sbin/net-cgi; do
     echo "=== /$exe ==="; file "$exe"; if [ "$exe" != init ]; then readelf -h "$exe"; fi
   done)
  echo '=== SquashFS original listing (including device nodes) ==='
  cat "$O/squashfs.lst"
} > "$O/layout.txt"
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-20/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -s "$O/boot.json" ] && python -m json.tool "$O/boot.log" >/dev/null 2>&1; then cp "$O/boot.log" "$O/boot.json"; fi
python - <<'PY'
import os, pathlib, zlib
w=pathlib.Path(os.environ['W'])
z=zlib.decompressobj(31)
data=z.decompress(pathlib.Path(os.environ['IMG']).read_bytes()[360:4719160])
assert z.eof and data[56:60]==b'ARMd'
(w/'Image.fw').write_bytes(data)
p=data.index(b'IKCFG_ST')
pathlib.Path(os.environ['O']+'/config.fw').write_bytes(zlib.decompress(data[p+8:],31))
PY
{ file "$W/Image.fw"; strings "$W/Image.fw" | grep '^Linux version ' || :; } > "$O/kernel.fw.txt"
python "$O/mkinitrd.py" > "$O/packing.log"
qemu-system-aarch64 --version > "$O/qemu.version"
if [ "${WITH_BASELINES:-0}" = 1 ]; then
rc=0
timeout --signal=TERM --kill-after=4s 16s qemu-system-aarch64 -name B10-20-fw -machine virt,gic-version=2 -cpu cortex-a57 -m 768 -smp 1 -accel tcg -display none -no-user-config -nodefaults -monitor none -no-reboot -nic none -serial "file:$O/console.fw.log" -kernel "$W/Image.fw" -initrd "$W/firmware.cpio" -append "console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 rdinit=/init loglevel=8 panic=-1" > "$O/qemu.fw.log" 2>&1 || rc=$?
echo "$rc" > "$O/qemu.fw.exit"
wc -c "$O/console.fw.log" > "$O/console.fw.size"
fi
DIST=debian/dists/bookworm/main/installer-arm64/current/images
NETBOOT=netboot/debian-installer/arm64
mkdir -p "$W/$NETBOOT"
(
 cd "$W"
 curl -q -fsSL --retry 2 --max-time 90 "https://deb.debian.org/$DIST/SHA256SUMS" -o SHA256SUMS
 grep -E " (\\./)?$NETBOOT/(linux|initrd.gz)$" SHA256SUMS > "$O/debian.sha256"
 for f in linux initrd.gz; do
   curl -q -fsSL --retry 2 --max-time 180 "https://mirrors.tuna.tsinghua.edu.cn/$DIST/$NETBOOT/$f" -o "$NETBOOT/$f" || curl -q -fsSL --retry 2 --max-time 180 "https://deb.debian.org/$DIST/$NETBOOT/$f" -o "$NETBOOT/$f"
 done
 sha256sum -c "$O/debian.sha256"
 sha256sum -c "$src/debian.sha256" # check against the original run as well
 file "$NETBOOT"/{linux,initrd.gz}
 gzip -dc "$NETBOOT/initrd.gz" | cpio -it > debian.lst 2> cpio-list.err
) > "$O/download.log" 2>&1
NETBOOT=netboot/debian-installer/arm64
mkdir -p "$W/modules" "$W/extra/lab"
(
 cd "$W/modules"
 gzip -dc "$W/$NETBOOT/initrd.gz" | cpio -id --no-absolute-filenames --no-preserve-owner 'lib/modules/*/kernel/*/virtio_console.ko' 'lib/modules/*/kernel/*/virtio_mmio.ko' 'lib/modules/*/kernel/*/virtio_net.ko' 'lib/modules/*/kernel/*/failover.ko' 'lib/modules/*/kernel/*/net_failover.ko' 'lib/modules/*/kernel/*/bridge.ko' 'lib/modules/*/kernel/*/stp.ko' 'lib/modules/*/kernel/*/llc.ko' 'lib/modules/*/kernel/*/virtio-rng.ko'
 find lib/modules -type f -name '*.ko' -exec cp {} "$W/extra/lab/" \;
 cd "$W/extra/lab"
 for f in *.ko; do echo "$f"; strings "$f" | grep -E '^(vermagic|depends)='; done
) > "$O/modules.log" 2>&1
runvm() {
  tag=$1
  mkdir -p "$O/$tag"
  cp "$O/$tag.sh" "$W/extra/lab/start"
  chmod 755 "$W/extra/lab/start"
  (cd "$W/extra"; find lab -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 > "$W/extra.cpio") 2> "$O/$tag/pack.log"
  cat "$W/firmware.cpio" "$W/extra.cpio" > "$W/run.cpio"
  python "$O/runvm.py" "$tag" "$2" > "$O/$tag/run.log" 2>&1
}
if [ "${WITH_BASELINES:-0}" = 1 ]; then
  runvm native 105
  runvm virt 130
  runvm defaults 153
fi
# On the initial run package names and digests were taken from
# https://deb.debian.org/debian/dists/bookworm/main/binary-{arm64,amd64}/Packages.xz.
# Use those saved values instead of selecting packages from a newer index.
# Unpack them privately. No installation on the server and no host insmod.
(
 cd "$W"
 deb=$(awk '/^Filename: /{print $2}' "$O/kernel-package.txt")
 curl -q -fsSL --retry 2 --max-time 150 "https://mirrors.tuna.tsinghua.edu.cn/debian/$deb" -o linux.deb || curl -q -fsSL --retry 2 --max-time 150 "https://deb.debian.org/debian/$deb" -o linux.deb
 awk '/^SHA256: /{print $2"  linux.deb"}' "$O/kernel-package.txt" | sha256sum -c -
 mkdir -p deb
 dpkg-deb --fsys-tarfile linux.deb | tar -x -C deb --wildcards './boot/config-*' './lib/modules/*/kernel/drivers/mtd/*' './lib/modules/*/kernel/drivers/block/*' './lib/modules/*/kernel/drivers/net/dummy.ko' 
 grep -E 'CONFIG_(MTD(_(CMDLINE_PARTS|BLOCK2MTD|MTDRAM|RAM|NAND_NANDSIM|CHAR))?|BLK_DEV_RAM|DUMMY|VIRTIO_BLK|MTD_CFI|MTD_PHYSMAP)=' deb/boot/config-*
 find deb -name '*mtd*.ko'
) > "$O/extra-modules.log" 2>&1
(
 cd "$W"
 mkdir -p toolchain
 while read -r sum f; do
   echo "$f"
   curl -q -fsSL --retry 2 --max-time 100 "https://mirrors.tuna.tsinghua.edu.cn/debian/$f" -o "${f##*/}" || curl -q -fsSL --retry 2 --max-time 100 "https://deb.debian.org/debian/$f" -o "${f##*/}"
   echo "$sum  ${f##*/}" | sha256sum -c -
   dpkg-deb -x "${f##*/}" toolchain
 done < "$O/build.sha256"
) > "$O/build-packages.log" 2>&1
(
 tc=$W/toolchain/usr
 export PATH=$tc/bin:$PATH LD_LIBRARY_PATH=$tc/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}
 headers=$tc/src/linux-headers-6.1.0-50-arm64
 sed -i "s|^include /usr/src/|include $tc/src/|" "$headers/Makefile"
 mkdir -p "$W/ram"
 cp "$O/lab_config.c" "$W/ram/"
 echo 'obj-m := lab_config.o' > "$W/ram/Makefile"
 make -C "$headers" M="$W/ram" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CC=aarch64-linux-gnu-gcc-12 modules
 file "$W/ram/lab_config.ko"
 strings "$W/ram/lab_config.ko" | grep -E '^(depends|vermagic)='
 cp "$W/ram/lab_config.ko" "$W/extra/lab/"
 cp "$W"/deb/lib/modules/*/kernel/drivers/mtd/mtd.ko "$W/extra/lab/"
) > "$O/build.log" 2>&1
if [ "${WITH_BASELINES:-0}" = 1 ]; then
  # Session used end-current after first timeouts at about 90 s.
  runvm ramcfg 90
fi
cp "$W"/deb/lib/modules/*/kernel/drivers/net/dummy.ko "$W/extra/lab/"
# Optional third GET was issued manually with browser.sh after S95done.
# For an equivalent request, watch the new console while this single VM runs.
(
  for i in $(seq 1 165); do
    if grep -q 'DUT_boot_up_done' "$O/lan/console.log" 2>/dev/null; then
      sleep 5
      bash "$O/browser.sh"
      break
    fi
    [ ! -s "$O/lan/qemu.log" ] || break
    sleep 1
  done
) &
watcher=$!
runvm lan 185
wait "$watcher" || echo 'No browser GET. Check lan/run.log.'
if [ "${WITH_DIAGNOSTICS:-0}" = 1 ]; then
  (
    for i in $(seq 1 110); do
      if [ -s "$O/diagnostics/https-1.raw" ]; then
        sleep 8
        bash "$O/index.sh"
        break
      fi
      sleep 1
    done
  ) &
  watcher=$!
  runvm diagnostics 130
  wait "$watcher" || echo 'No index GET. Check diagnostics/run.log.'
fi
for f in console.log observer.log netstat.txt ss.txt probes.txt ports.json run.log; do
  cp "$O/lan/$f" "$O/$f"
done
python "$O/summarize.py"
grep -E 'status|QEMU exit' "$O/run.log" || :
