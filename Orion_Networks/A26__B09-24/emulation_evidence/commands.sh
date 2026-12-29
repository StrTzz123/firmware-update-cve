#!/usr/bin/env bash
# Run remotely: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-24/out/commands.sh'
# Initial run used RUN=$BASE, ROOT=$BASE/_work/rootfs and wrote to $BASE/out.
# Replays use an independent directory to preserve the measurements and README.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-24"
BASE=$PWD
export PYTHONDONTWRITEBYTECODE=1
umask 077
sha256sum -c out/sample.sha256
exec 9<"$BASE/out/commands.sh"
flock -n 9
RUN=$(mktemp -d "$BASE/out/replay-XXXXXX")
export RUN
printf 'Results in %s/out\n' "$RUN"
cd "$RUN"
ln -s "$BASE/sample.fw" sample.fw
mkdir -p out _work/{tmp,cache,config}
cp "$BASE"/out/{run_vm.py,wrap_kernel.py,guest.sh,guest_ss.py} out/
export TMPDIR="$RUN/_work/tmp" XDG_CACHE_HOME="$RUN/_work/cache" XDG_CONFIG_HOME="$RUN/_work/config" PYTHONPYCACHEPREFIX="$RUN/_work/pycache"
export PY="$HOME/.conda/envs/iotverify/bin/python"

cleanup() {
  [[ "$RUN" == "$BASE"/out/replay-* && "$PWD" == "$RUN" ]] || return 1
  if pgrep -a qemu-system | grep -F "$RUN/" >/dev/null; then
    echo "VM active under $RUN, leaving work files in place" >&2
    return 1
  fi
  rm -rf -- "$RUN/_work"
}
trap cleanup EXIT
sha256sum sample.fw > out/sample.sha256
(cd "$HOME/IotAgentQemu" && "$PY" "$BASE/emu_boot_probe.py" --help) >out/tool-help.txt
mkdir -p _work/home
unzip -o sample.fw -d _work > out/unpack.log 2>&1
nos=( _work/Orion*/*_nos.img )
rom=( _work/Orion*/*_boot.rom )
{
  unzip -Z -l sample.fw
  file _work/Orion*/*
  for f in "${nos[@]}" "${rom[@]}"; do
    printf '\n=== %s ===\n' "$f"
    od -Ax -tx1z -N256 "$f"
    HOME="$RUN/_work/home" binwalk "$f"
  done
} > out/layout.txt 2>&1
"$PY" - <<'PY' >>out/layout.txt
from pathlib import Path
import lzma,struct,zlib
img=next(Path('_work').glob('Orion*/*_nos.img')).read_bytes()
hdr=img[256:320]
magic,hcrc,t,n,load,ep,crc = struct.unpack('>7I',hdr[:28])
assert magic == 0x27051956 and zlib.crc32(hdr[:4]+bytes(4)+hdr[8:])==hcrc
payload=img[320:320+n]
assert len(payload)==n and zlib.crc32(payload)==crc
raw=lzma.decompress(payload,format=lzma.FORMAT_ALONE)
Path('_work/nos.raw').write_bytes(raw)
print(f'\nuImage header & data CRC32 OK, load={load:#x}, entry={ep:#x}, LZMA unpacked={len(raw)} bytes')
for m in [b'070701',b'hsqs',b'sqsh',b'\x7fELF',b'\x1f\x8b\x08',b'\x45\x3d\xcd\x28',b'-rom1fs-']:
 print(m,raw.count(m),hex(raw.find(m)))
PY
HOME="$RUN/_work/home" binwalk _work/nos.raw >out/kernel-binwalk.txt 2>&1
"$PY" - <<'PY' >> out/layout.txt
from pathlib import Path
import zlib
raw=Path('_work/nos.raw').read_bytes()
d=zlib.decompressobj(31)
b=d.decompress(raw[0x22b000:])+d.flush()
assert d.eof
print(f'0x22b000: gzip, unpacked {len(b)} bytes, magic={b[:8]!r}')
Path('_work/ramdisk').write_bytes(b)
PY
file _work/ramdisk >>out/layout.txt
cpio -itv < _work/ramdisk >out/cpio.txt 2>>out/unpack.log
ROOT="$RUN/_work/rootfs"
mkdir -p "$ROOT"
cpio -itv < _work/ramdisk >>out/layout.txt 2>>out/unpack.log
( cd "$ROOT" && cpio --no-absolute-filenames --no-preserve-owner -idm --nonmatching 'dev/*' < ../ramdisk ) >>out/unpack.log 2>&1
{
  printf '\n=== Startup files ===\n'
  for f in _work/rootfs/etc/*; do echo "=== $f"; cat "$f"; echo; done
  file _work/rootfs/bin/busybox _work/rootfs/nos.lzma _work/rootfs/lib/*
  readelf -h _work/rootfs/bin/busybox
} >>out/layout.txt 2>&1
xz --format=lzma -dc _work/rootfs/nos.lzma > _work/nos
for f in _work/rootfs/lib/modules/*.lzma; do name="${f##*/}"; xz --format=lzma -dc "$f" > "_work/${name%.lzma}"; done
{
  for f in _work/nos _work/rootfs/nos_console; do
    echo "=== $f ==="
    file "$f"
    readelf -h "$f"
    readelf -d "$f" | grep NEEDED
  done
  for f in _work/*.ko _work/rootfs/lib/modules/*.ko; do
    file "$f"; readelf -p .modinfo "$f" | grep -E 'vermagic=|description=' || :
  done
  printf '\n=== Available QEMU + kernel ===\n'
  qemu-system-mips -version
  qemu-system-mips -machine help
  file "$HOME/datasets/kernels/mipseb/"vmlinux*
  strings -a _work/nos.raw | grep -E '^Linux version |^root=/dev/ram' || :
} >>out/layout.txt 2>&1
# The probe returns 1 on NoWebDaemon, before its --json writer.
(
  cd "$HOME/IotAgentQemu" || exit 2
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B09-24/emu_boot_probe.py --rootfs "$ROOT" --probe "GET /" --json "$RUN/out/boot.json" > "$RUN/out/boot.log" 2>&1
) && harness_rc=0 || harness_rc=$?
echo "$harness_rc" >out/boot.exit
if [[ ! -e out/boot.json ]]; then
  "$PY" -m json.tool out/boot.log >/dev/null && cp out/boot.log out/boot.json || :
fi
if [[ "$harness_rc" == 0 ]] && grep -Eq '"ok":[[:space:]]*true' out/boot.log; then
  echo 'The harness reported success on this replay. See boot.log.'
else
  "$PY" out/wrap_kernel.py
{
  echo '=== Additional evidence from the decompressed kernel ==='
  strings -a _work/nos.raw | grep -E '^(BCM95836|Broadcom BCM|bcm947xx )' || :
  echo '=== Wrapped kernel segment (ELF for QEMU only) ==='
  readelf -l _work/orion.elf
  echo '=== File identity for reproducibility ==='
  sha256sum _work/nos.raw _work/ramdisk _work/nos _work/rootfs/nos_console _work/rootfs/bin/busybox "$HOME"/datasets/kernels/mipseb/{vmlinux-4.19.0-21-4kc-malta,modules/{mii,pcnet32}.ko}
  wc -c _work/nos.raw _work/ramdisk _work/nos
} >>out/layout.txt 2>&1
  # Each runner waits for its child, including after an error or timeout.
  "$PY" out/run_vm.py native
  "$PY" out/run_vm.py stock
  "$PY" out/run_vm.py raw
  "$PY" out/run_vm.py rawlong
prepare_observer() {
  local mode="$1"
  local base="$RUN/_work/add-$mode"
  mkdir -p "$base"/{lab,etc}
  cp "$HOME"/datasets/kernels/mipseb/modules/{mii,pcnet32}.ko "$base/lab/"
  install -m 755 out/guest.sh "$base/lab/setup"
  if [[ $mode == observe ]]; then
    sed '/^::sysinit:/a ::sysinit:/lab/setup' "$ROOT/etc/inittab" > "$base/etc/inittab"
  else
    touch "$base/lab/check"
    printf '%s\n' '::sysinit:/etc/init.sh' '::sysinit:/lab/setup' > "$base/etc/inittab"
  fi
  cat "$base/etc/inittab" >"out/$mode-inittab.txt"
  cp _work/ramdisk "_work/$mode.cpio"
  ( cd "$base" && find lab etc/inittab -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 ) >> "_work/$mode.cpio" 2>>out/unpack.log
}
  prepare_observer observe
  "$PY" out/run_vm.py observe
  prepare_observer check
  "$PY" out/run_vm.py check
  "$PY" out/guest_ss.py
fi
cleanup
trap - EXIT
{
  date -Is
  echo 'pgrep -a qemu-system (only task matches shown, other jobs counted)'
  pgrep -a qemu-system | awk -v d="$RUN/" '/B09-24-(native|raw|rawlong|stock|observe|check)( |$)/ || index($0,d) {print; owned++; next} {other++} END{printf "B09-24 QEMU=%d; unrelated QEMU=%d\n",owned,other; if(owned>0) exit 3}' || { rc=$?; [[ $rc == 1 ]] || exit "$rc"; }
  sha256sum -c out/sample.sha256
  test ! -e _work
  echo '_work: removed'
} >out/cleanup.log
cat out/cleanup.log
