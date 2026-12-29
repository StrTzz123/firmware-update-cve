#!/usr/bin/env bash
# On Tsinghua: cd ~/lab_runs/B13-20 && bash out/commands.sh
# Preserve all of the original logs. Each replay uses a fresh directory.
# Original run used R=out. Helpers use the same default when B13_RESULTS is unset.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B13-20
umask 077
test -d out && test ! -L out
test -f sample.fw && test ! -L sample.fw
test -f emu_boot_probe.py
if [[ -e _work || -L _work ]]; then echo "Refusing to overwrite _work" >&2; exit 1; fi
R="out/replay-$(date +%Y%m%dT%H%M%S)-$$"
mkdir "$R"
export B13_RESULTS="$PWD/$R"
echo "Replay logs: $B13_RESULTS"
sha256sum -c out/sample.sha256
cp out/sample.sha256 "$R/"
mkdir _work
export BASE=$PWD TMPDIR=$PWD/_work/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$PWD/_work/cache XDG_CONFIG_HOME=$PWD/_work/config
export PY=$HOME/.conda/envs/iotverify/bin/python
mkdir "$TMPDIR"
cleanup() {
  cd "$BASE"
  if [[ -d _work && ! -L _work ]]; then rm -rf -- "$BASE/_work"; fi
  {
    date -Iseconds
    sha256sum -c out/sample.sha256
    test ! -e _work && echo "_work removed"
    echo '$ pgrep -a qemu-system'
    rc=0
    pgrep -a qemu-system | awk '{print $1,$2}' || rc=$?
    echo "exit=$rc"
  } >"$R"/cleanup.txt
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
# For the original run: sha256sum sample.fw >out/sample.sha256
7z l sample.fw >$R/archive.txt
7z x -o_work/archive sample.fw >$R/unpack.log
binwalk _work/archive/*/*.upg >$R/binwalk.txt 2>&1
(cd ~/IotAgentQemu; "$PY" "$BASE"/emu_boot_probe.py --help > "$BASE/$R"/help.txt)
for v in 6.16.05 6.17.02; do
  d=_work/$v
  mkdir "$d"
  tar xzf _work/archive/*/*"$v"*.upg -C "$d"
done
binwalk _work/*/bootpImage.ub >$R/images.txt
"$PY" - <<'PY'
import zlib,pathlib
for d in pathlib.Path('_work').glob('6.*'):
    data=(d/'bootpImage.ub').read_bytes()
    for name,off in [('kernel',13073),('ramdisk',data.index(b'\x1f\x8b\x08\x08',1600000))]:
        obj=zlib.decompressobj(31)
        raw=obj.decompress(data[off:],128*1024**2)
        assert obj.eof
        print(d,name,off,len(raw),len(obj.unused_data))
        (d/name).write_bytes(raw)
PY
for d in _work/6.*; do
  mkdir "$d/rootfs"
  debugfs -R "rdump / $d/rootfs" "$d/ramdisk" > "$d/debugfs.log" 2>&1
done
for v in 6.16.05 6.17.02; do
  cp "_work/$v/debugfs.log" "$R/$v-debugfs.log"
  tar tzvf _work/archive/*/*"$v"*.upg >"$R/$v-tar.txt"
  7z l "_work/$v/ramdisk" >"$R/$v-ext2.txt"
  (cd "_work/$v/rootfs"
   printf '\n%s\n' "$v"
   for t in d f l; do printf 'type %s: ' "$t"; find . -type "$t" | wc -l; done
   for f in bin/busybox etc/SysMnd usr/sbin/{aistreamer,SysMnd,dropbear,wan_daemon} WebUI/{index,login,login_err_mode}.html; do
     if [ -f "$f" ]; then sha256sum "$f"; fi
   done
   grep -E '^((PORT_(HTTP|HTTPS|RTSP)|HTTP_STATE)=)' etc/default/default.conf
   grep -nE '^(::once:|ttyAM0|::sysinit:)' etc/inittab
   grep -nE 'etc/init.d/(streaming|network|oem)|/usr/sbin/SysMnd' etc/init.d/service
   grep -nE 'aistreamer &|aistreamer_monitor|^\s*dropbear$' etc/init.d/streaming
   grep -nE 'cnt -gt 6|No http response|start_safemode|alive_check \$PORT_HTTP|ERROR_LOOP|login_err_mode.html' etc/aistreamer_monitor.sh
  )
done >$R/startup.txt
{
  cat $R/archive.txt $R/6.16.05-tar.txt $R/6.17.02-tar.txt $R/images.txt
  for v in 6.16.05 6.17.02; do
    (
      cd "_work/$v"
      printf '\n===== A1D-500 %s =====\n' "$v"
      cat version.conf uboot_version.conf
      file bootpImage.ub kernel ramdisk
      strings kernel | grep '^Linux version ' || :
      sha256sum bootpImage.ub ramdisk rootfs/WebUI/{index,login}.html
      printf '\n----- archive files -----\n'
      find . -maxdepth 2 -type f ! -name debugfs.log ! -name zImage ! -name rd.gz -print | LC_ALL=C sort
      cd rootfs
      for bin in bin/busybox usr/sbin/aistreamer usr/sbin/SysMnd etc/SysMnd usr/sbin/dropbear usr/sbin/wan_daemon usr/sbin/vsftpd; do
        [ -f "$bin" ] || continue
        printf '\n----- /%s -----\n' "$bin"
        file "$bin"; readelf -h "$bin"; readelf -A "$bin"
        readelf -d "$bin" | grep NEEDED || :
      done
      printf '\n----- ext2 rdump rootfs (type/permissions bytes path link) -----\n'
      find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
    )
  done
} > $R/layout.txt
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-20/emu_boot_probe.py --rootfs "$BASE/_work/6.17.02/rootfs" --probe "GET /" --json "$BASE/$R"/boot.json > "$BASE/$R"/boot.log 2>&1) || rc=$?
echo "$rc" >$R/boot.exit
# The helper prints JSON to stdout before returning early for NoWebDaemon.
if [ ! -s $R/boot.json ] && "$PY" -m json.tool $R/boot.log >/dev/null; then
  cp $R/boot.log $R/boot.json
fi
qemu-system-arm --version >$R/qemu-version.txt
qemu-system-arm -machine help >$R/machines.txt
K=$HOME/datasets/kernels/arm_virt
sha256sum "$K"/vmlinuz-6.1.0-50-armmp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko >$R/kernel.sha256
strings _work/6.17.02/kernel | grep -E '^Linux version |^ACTi A1$|^ttyAM$' >$R/native-info.txt
"$PY" - <<'PY'
from pathlib import Path
import struct,zlib
p=Path('_work/6.17.02')
b=(p/'bootpImage.ub').read_bytes()
assert b[196+36:196+40]==bytes.fromhex("18286f01")
end=196+struct.unpack_from('<I',b,196+44)[0]
assert end==1626232
(p/'zImage').write_bytes(b[196:end])
o=zlib.decompressobj(31)
assert o.decompress(b[end:]) == (p/'ramdisk').read_bytes()
(p/'rd.gz').write_bytes(b[end:len(b)-len(o.unused_data)])
PY
rc=0
timeout -k 3s 12s qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512M -smp 1 \
  -display none -monitor none -serial stdio -no-reboot -nic none -accel tcg \
  -kernel _work/6.17.02/zImage -initrd _work/6.17.02/rd.gz \
  -append 'console=ttyAM0,115200 console=ttyAMA0,115200 earlycon root=/dev/ram0 rw ramdisk_size=65536' \
  </dev/null >$R/native-console.log 2>&1 || rc=$?
echo "$rc" >$R/native.exit
pgrep -a qemu-system | awk '{print $1,$2}' >$R/after-native.txt || :
bash out/pack-baseline.sh 6.17.02 baseline
"$PY" out/run_baseline.py baseline | tee $R/baseline-run.log
bash out/pack.sh 6.17.02 main
"$PY" out/run_vm.py main | tee $R/main-run.log
bash out/pack-diag.sh 6.17.02 diagnostic
"$PY" out/run_baseline.py diagnostic | tee $R/diagnostic-run.log
mkdir -p $R/older
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-20/emu_boot_probe.py --rootfs "$BASE/_work/6.16.05/rootfs" --probe "GET /" --json "$BASE/$R"/older/boot.json > "$BASE/$R"/older/boot.log 2>&1) || rc=$?
echo "$rc" >$R/older/boot.exit
# The helper prints JSON to stdout before returning early for NoWebDaemon.
if [ ! -s $R/older/boot.json ] && "$PY" -m json.tool $R/older/boot.log >/dev/null; then
  cp $R/older/boot.log $R/older/boot.json
fi
bash out/pack-diag.sh 6.16.05 older
"$PY" out/run_vm.py older | tee $R/older-run.log
"$PY" out/index_run.py "$R" 6.17.02
"$PY" out/index_run.py "$R/older" 6.16.05
"$PY" out/index_run.py "$R/diagnostic" 6.17.02
"$PY" out/index_run.py "$R/baseline" 6.17.02

