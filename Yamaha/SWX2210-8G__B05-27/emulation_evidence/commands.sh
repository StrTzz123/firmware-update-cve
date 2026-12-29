#!/usr/bin/env bash
# On the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B05-27/out/commands.sh'
# Replay B05-27 on the same input. Replaces the run logs in out/.
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
set -eu
umask 077
D="$HOME/lab_runs/B05-27"
cd "$D"
W="$D/_work"; O="$D/out"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export LC_ALL=C
test -d "$O" && test ! -L "$O" || exit 1
test ! -L sample.fw && test -f sample.fw || exit 1
sha256sum -c out/sample.sha256
mkdir "$W"   # refuses to reuse a pre-existing workspace
finish_run() {
  local oldrc=$? bad=0
  trap - EXIT HUP INT TERM
  cd "$D" || exit 1
  # timeout runs in the foreground. Never stop another lab's VM.
  if pgrep -a qemu-system | grep -F -- '-name B05-27-' | grep -F -- "$W/guest.pid" > "$O/qemu.own.after.txt"; then
    echo 'A matching process remains. Check qemu.own.after.txt before cleanup.' >&2
    exit 1
  fi
  pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu.after.txt" || true
  sha256sum -c out/sample.sha256 > out/integrity.txt || bad=1
  if [ "$W" = "$HOME/lab_runs/B05-27/_work" ] && [ -d "$W" ] && [ ! -L "$W" ]; then
    rm -rf -- "$W"
  fi
  test ! -e "$W" || bad=1
  if [ "$bad" -eq 0 ]; then
    echo '_work removed; matching QEMU processes: 0' >>out/integrity.txt
  else
    exit 1
  fi
  cat out/integrity.txt
  return "$oldrc"
}
trap finish_run EXIT
trap 'exit 130' HUP INT TERM
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
pgrep -a qemu-system | cut -d ' ' -f1,2 > out/qemu.before.txt || true
(cd "$HOME/IotAgentQemu" && ~/.conda/envs/iotverify/bin/python "$D/emu_boot_probe.py" --help >"$O/probe-help.txt" 2>&1)
binwalk sample.fw >out/binwalk.txt 2>&1

# Standard decoders and extraction.
{
stat -c '%n %s bytes' sample.fw
file -k sample.fw
tail -c 192 sample.fw | od -Ax -tx1z
strings -a -n 11 sample.fw | head -45
python - <<'PY'
from collections import Counter
from math import log2
from pathlib import Path
d=Path("sample.fw").read_bytes()
print("Size",len(d),hex(len(d)))
def ent(b):return -sum(n/len(b)*log2(n/len(b)) for n in Counter(b).values())
print('Entropy (bits/byte)',ent(d))
for i in range(0,len(d),262144):
 b=d[i:i+262144]
 print(hex(i),len(b),f'{ent(b):.6f}')
for s in [b'hsqs',b'sqsh',b'shsq',b'qshs',b'UBI#',b'UBI!',b'\x27\x05\x19\x56',b'\xd0\x0d\xfe\xed',b'\x7fELF',b'\x1f\x8b\x08',b'\xfd7zXZ\x00',b'\x5d\0\0\x80\0',b'\x5d\0\0\0\x01',b'\x28\xb5\x2f\xfd',b'PK\x03\x04',b'\x31\x18\x10\x06',b'070701',b'ustar',b'HDR0']:
 print(repr(s),d.count(s),d.find(s))
PY
} > out/format.txt 2>&1
cat out/format.txt
for x in '7z l' 'unsquashfs -s' 'readelf -h' 'tar tf'; do
  echo "$x sample.fw"
  $x sample.fw </dev/null || echo "rc=$?"
done 2>&1 | tee out/decoders.txt 
mkdir -p "$W/extract" "$W/7z" 
for tool in 'binwalk -e -C _work/extract' '7z x -o_work/7z -y' 'unsquashfs -d _work/squashfs' 'binwalk -E -N' 'binwalk -B -g 2' 'binwalk -B -g 4'; do
 echo "+ $tool sample.fw"; rc=0
 $tool sample.fw </dev/null || rc=$?
 echo "rc=$rc"
done > out/extract.log 2>&1
cat out/extract.log
find _work/extract _work/7z -printf '%y %p\n' | head
od -j2150014 -N32 -t x1z -Ax sample.fw

# The submitted file did not extract. Confirm the original tool's early return.
if [ -n "$(find "$W/extract" -mindepth 1 -print -quit)" ]; then
  echo 'Extraction changed. Select the real rootfs before invoking the harness.' >&2
  exit 1
fi
rm -f -- "$O/boot.json"
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B05-27/emu_boot_probe.py --rootfs "$W/extract" --probe "GET /" --json ~/lab_runs/B05-27/out/boot.json > ~/lab_runs/B05-27/out/boot.log 2>&1 || rc=$?
cd "$D"
echo "$rc" >out/boot.exit
cat out/boot.log
if [ ! -e out/boot.json ]; then
    # Early returns only print JSON to stdout.
    if python -m json.tool out/boot.log >/dev/null; then cp out/boot.log out/boot.json; fi
fi

# Standard compression and block formats, including the offsets seen in this sample.
python -u out/check_compression.py >out/compression.log 2>&1
{
python - <<'PY'
import zlib
from pathlib import Path
b=Path('sample.fw').read_bytes()
for i in [0x703a0,0x8d8b4,0xc7412,0x1bea25,0x1ed220,0x30d489,0x310c67]:
    obj=zlib.decompressobj(-15)
    out=obj.decompress(b[i:i+65536],131072)
    size=min(len(b)-i,65536)-len(obj.unused_data)
    print(hex(i),"BTYPE",(b[i]>>1)&3,"input",size,"output",len(out),"output_equals_input_after_5byte_header",out==b[i+5:i+size])
print("Number of distinct 1KiB chunks within first 8KiB:",len({b[i:i+1024] for i in range(0,8192,1024)}))
PY
od -Ax -j8192 -N64 -t x1z sample.fw
dd if=sample.fw of="$W/payload.bin" bs=8192 skip=1 status=none
file -k _work/payload.bin
for tool in '7z t' 'unsquashfs -s' 'binwalk -B'; do
  echo "+ $tool _work/payload.bin"; rc=0
  $tool _work/payload.bin </dev/null || rc=$?
  echo "rc=$rc"
done
} >out/offsets.log 2>&1
cat out/offsets.log
mkdir -p _work/candidates
{
python - <<'PY'
from pathlib import Path
import zlib
b=Path("sample.fw").read_bytes()
for i in [0x703a0,0x8d8b4,0xc7412,0x1bea25,0x1ed220,0x30d489,0x310c67]:
    dec=zlib.decompressobj(-15)
    data=dec.decompress(b[i:i+65536],131072)
    assert dec.eof
    n=int.from_bytes(b[i+1:i+3],'little')
    print(hex(i),'first_stored=',n,'remaining_output=',len(data)-n,
          'ELF=',data.count(b'\x7fELF'),'hsqs=',data.count(b'hsqs'),'sqsh=',data.count(b'sqsh'))
    Path(f'_work/candidates/{i:x}.bin').write_bytes(data)
PY
file _work/candidates/*.bin
binwalk -B _work/candidates/*.bin
} >out/candidates.log 2>&1
cat out/candidates.log
{
for cmd in 'blkid -p -c /dev/null' 'wipefs --no-act' 'partx --show' 'ubireader_display_info' ; do
  echo "+ $cmd sample.fw"; rc=0
  $cmd sample.fw </dev/null || rc=$?
  echo "rc=$rc"
done
echo '+ cpio -it <sample.fw'
rc=0
cpio -it <sample.fw >out/cpio.raw 2>&1 || rc=$?; echo "rc=$rc"
} >out/block.log 2>&1
cat out/block.log
{
  printf '%s\n' '=== Input on Tsinghua ==='
  stat -c '%n %s bytes' sample.fw
  sha256sum sample.fw
  file -k sample.fw
  od -Ax -N64 -t x1z sample.fw
  readelf -h sample.fw || echo "readelf exit=$?"
  printf '\n=== Extracted tree (type, bytes, path -> link) ===\n'
  for tree in _work/extract _work/7z _work/squashfs; do
    if [ -d "$tree" ]; then
      find "$tree" -printf '%y %s %p %l\n' | sort
      printf 'regular files: '
      find "$tree" -type f -printf 'x' | wc -c
      find "$tree" -type f -exec file {} + 
      find "$tree" -type f -exec sh -c 'for f do if file -b "$f" | grep -q "^ELF "; then echo "$f"; readelf -h "$f"; fi; done' sh {} +
    else echo "$tree does not exist"; fi
  done
  echo 'Firmware rootfs: not found. No firmware ELF, init or main executable available for file/readelf -h.'
  echo 'Firmware CPU, ABI, endianness, kernel, libc and web server: undetermined.'
  echo 'The ARM kernel and control init are lab components only. See kernel.txt and control-build.log.'
  printf '\n=== binwalk ===\n'
  cat out/binwalk.txt
  printf '\n=== Extraction results ===\n'
  cat out/extract.log
  printf '\n=== Read-only block probes ===\n'
  cat out/block.log
  printf '\n=== Additional slices produced for format checks only ===\n'
  stat -c '%s %n' _work/payload.bin _work/candidates/*.bin
  cat out/offsets.log out/candidates.log
} >out/layout.txt 2>&1

# First test: hand the unmodified image directly to an external Linux kernel as initramfs.
K="$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
{
  date -u
  qemu-system-arm --version
  file "$K"
  sha256sum "$K"
  grep -E '^CONFIG_(BLK_DEV_INITRD|BLK_DEV_RAM|RD_|ARCH_VIRT|SERIAL_AMBA_PL011|INITRAMFS_)' "$HOME/datasets/kernels/arm_virt/config-6.1.0-50-armmp"
} > "$O/kernel.txt" 2>&1
rc=0
timeout --kill-after=5s 60s qemu-system-arm \
  -name B05-27-initrd-test -no-user-config -nodefaults \
  -machine virt,highmem=off -cpu cortex-a15 -accel tcg -m 256M -smp 1 \
  -display none -monitor none -serial stdio -no-reboot -nic none \
  -pidfile "$W/guest.pid" -kernel "$K" -initrd "$D/sample.fw" \
  -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 rdinit=/init loglevel=7 panic=-1' \
  </dev/null >"$O/console.log" 2>"$O/qemu.stderr" || rc=$?
printf '%s\n' "$rc" > "$O/qemu.exit"
printf 'QEMU exit %s\n' "$rc"
cat "$O/qemu.stderr"; head -6 "$O/console.log"
grep -iE 'initrd|initramfs|panic|VFS:|RAMDISK|/init|root fs|root device' "$O/console.log" || true

# Second test: minimal control initramfs and a read-only virtio disk. No firmware code runs.
K="$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
M="$HOME/datasets/kernels/arm_virt/modules"
C="$W/control"
mkdir -p "$C"/{proc,sys,dev}
{
  clang --version
  clang --target=armv7a-linux-gnueabi -marm -fomit-frame-pointer -nostdlib -static -ffreestanding -O2 -fno-stack-protector -fuse-ld=lld -Wl,-e,_start -o "$C/init" "$O/control_init.c"
  cp "$M"/virtio_{mmio,blk}.ko "$C/"
  file "$C/init"
  readelf -h "$C/init"
  (cd "$C" && printf '%s\n' proc sys dev init virtio_mmio.ko virtio_blk.ko | cpio --quiet -o -H newc >"$W/control.cpio")
} > "$O/control-build.log" 2>&1
rc=0
timeout --kill-after=5s 60s qemu-system-arm \
  -name B05-27-disk-test -no-user-config -nodefaults \
  -machine virt,highmem=off -cpu cortex-a15 -accel tcg -m 256M -smp 1 \
  -display none -monitor none -serial stdio -no-reboot -nic none \
  -pidfile "$W/guest.pid" -kernel "$K" -initrd "$W/control.cpio" \
  -drive "if=none,id=fw,file=$D/sample.fw,format=raw,readonly=on" -device virtio-blk-device,drive=fw \
  -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 rdinit=/init loglevel=7 panic=-1' \
  </dev/null >"$O/control-console.log" 2>"$O/control-qemu.stderr" || rc=$?
printf '%s\n' "$rc" > "$O/control-qemu.exit"
cat "$O/control-qemu.stderr"; tail -34 "$O/control-console.log"

# A successful replay verifies the observed failure and the independent control boot.
python - <<'PY' >out/verification.txt
from pathlib import Path
import json
o=Path("out")
p=json.loads((o/"boot.json").read_text())
assert p["arch"]=="unknown" and p["outcome"]=="UnsupportedArch"
assert "host_port" not in p and not p.get("probes")
assert (o/"boot.exit").read_text().strip()=="1"
assert (o/"boot.log").read_bytes()==(o/"boot.json").read_bytes()
print("Harness: UnsupportedArch before port setup. boot.json matches stdout.")
s=(o/"console.log").read_text()
assert "no cpio magic" in s and "Unable to mount root fs" in s
print("Raw sample as initramfs: unpack failed and kernel panic recorded.")
s=(o/"control-console.log").read_text()
assert "CONTROL ONLY" in s and "Power down" in s
assert "/sys/block/vda/ro\n1\n" in s
with open("sample.fw","rb") as fd:
    assert "vda first bytes: "+fd.read(16).hex(' ') in s
v=s.split("/proc/partitions\n",1)[1].split("/sys/block/vda/ro")[0]
assert [line.split()[-1] for line in v.splitlines() if line.strip() and line.split()[0].isdigit()]==["vda"]
print("Control: PID 1, vda only, read-only, first 16 bytes match sample, poweroff complete.")
PY
cat out/verification.txt
