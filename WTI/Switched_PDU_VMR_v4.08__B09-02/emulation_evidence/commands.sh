#!/usr/bin/env bash
# On Tsinghua: cd ~/lab_runs/B09-02 && bash out/commands.sh
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B09-02
export LAB="$PWD" W="$PWD/_work"
umask 077
mkdir -p out
# Refuse to reuse an existing work tree. Save replays separately from the original evidence.
mkdir "$W"
cleanup_lab_work() {
    if [ -d "$LAB/_work" ]; then
        find "$LAB/_work" -type d -exec chmod u+rwx '{}' \;
        rm -rf -- "$LAB/_work"
    fi
}
trap cleanup_lab_work EXIT
export OUT="$LAB/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$OUT"
echo "Recording replay in $OUT"
cp out/{guest-init.sh,observe.sh,server-check.sh,build.sh,build-server.sh,build-ram.sh,run_vm.py,verify.py,collect-layout.sh} "$OUT/"
export TMPDIR="$W" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$W/.cache" XDG_CONFIG_HOME="$W/.config"
pgrep -a qemu-system | awk '{print $1,$2}' >"$OUT"/qemu.before || :
{ date -Is; sha256sum sample.fw; file sample.fw; od -Ax -tx1z -N 256 sample.fw; } >"$OUT"/sample.txt
binwalk sample.fw >"$OUT"/binwalk.txt 2>&1
# U-Boot legacy multi-file, big endian length table, 4-byte alignment
python - <<'PY' >"$OUT"/parts.txt
import struct, gzip, pathlib
data=pathlib.Path('sample.fw').read_bytes()
assert data[:4]==bytes.fromhex("27051956")
lengths=struct.unpack_from('>4I',data,64)
assert lengths[3]==0
offset=80
for name,n in zip(('zImage','ramdisk','board.dtb'),lengths):
    b=data[offset:offset+n]
    assert len(b)==n
    if b.startswith(b'\x1f\x8b'): b=gzip.decompress(b)
    pathlib.Path('_work',name).write_bytes(b)
    print(name,'offset',offset,'stored',n,'unpacked',len(b))
    offset+=(n+3)&~3
PY
file _work/{zImage,ramdisk,board.dtb} >>"$OUT"/parts.txt
mkdir -p _work/rootfs
debugfs -R 'ls -l /' _work/ramdisk >"$OUT"/ext2-root.txt 2>&1
debugfs -R 'rdump / _work/rootfs' _work/ramdisk >"$OUT"/extract.log 2>&1
# Only allow traversal on the extracted copy where rdump restored restrictive modes.
find _work/rootfs -type d ! -perm -u=rx -print -exec chmod u+rx '{}' \; >"$OUT"/traversal-fixes.txt
( cat "$OUT"/sample.txt "$OUT"/binwalk.txt "$OUT"/parts.txt
  strings _work/board.dtb | head -3 || :
  cd _work/rootfs
  for f in bin/init-arm bin/busybox bin/server bin/lt-httpd; do
    file "$f"; readelf -h "$f"; readelf -A "$f" || :
  done
  echo '--- Extracted tree. All paths relative to rootfs ---'
  find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3
) >"$OUT"/layout.txt 2>&1
export GOCACHE="$W/go-build" GOTMPDIR="$W" GOTELEMETRY=off
(
  cd ~/IotAgentQemu
  ~/.conda/envs/iotverify/bin/python "$LAB/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$OUT/boot.json"
) >"$OUT"/boot.log 2>&1 && rc=0 || rc=$?
echo "$rc" >"$OUT"/boot.exit
# On early return the utility only prints JSON. Preserve stdout verbatim in boot.log.
if [ ! -e "$OUT"/boot.json ] && python -m json.tool "$OUT"/boot.log >/dev/null 2>&1; then
  cp "$OUT"/boot.log "$OUT"/boot.json
fi
export KDIR="$HOME/datasets/kernels/arm_virt"
{
  qemu-system-arm --version
  qemu-system-arm -machine help
  sha256sum "$KDIR"/vmlinuz-6.1.0-50-armmp
  grep -E '^CONFIG_(VIRTIO(|_MMIO|_NET)|DEVTMPFS|ARCH_VIRT|EXT[24]_FS|KUSER_HELPERS|BLK_DEV_INITRD|SERIAL_AMBA_PL011_CONSOLE)=' "$KDIR"/config-6.1.0-50-armmp
} >"$OUT"/platform.txt
python - <<'PY' >"$OUT"/vendor-kernel.txt
import pathlib,zlib,re
b=pathlib.Path('_work/zImage').read_bytes()
for hit in re.finditer(b'\x1f\x8b\x08',b):
    try: blob=zlib.decompress(b[hit.start():],31)
    except zlib.error: continue
    if len(blob)<1000000: continue
    print('Payload',hit.start(),len(blob))
    for s in (b'Linux version ',b'IKCFG_ST',b'linux,dummy-virt',b'arm,pl011',b'virtio,mmio',b'ti,am33xx'):
        i=blob.find(s)
        print(s, i)
        if i>=0 and s==b'Linux version ': print(blob[i:i+220].split(b'\0')[0])
        if i>=0 and s==b'IKCFG_ST':
            try: config=zlib.decompress(blob[i+8:],31).decode()
            except zlib.error: continue
            for line in config.splitlines():
                if re.search('CONFIG_(ARCH_VIRT|ARCH_OMAP|SERIAL_AMBA_PL011|VIRTIO|BLK_DEV_INITRD|DEVTMPFS|AEABI|CPU_V7|BINFMT_ELF|ARM_ARCH_TIMER|ARM_GIC|CMDLINE)',line): print(line)
PY
bash "$OUT/collect-layout.sh"
# Repack the extracted firmware as initramfs. All VMs are foreground, sequential and bounded.
bash "$OUT/build.sh" >"$OUT/build.log" 2>&1
python "$OUT/run_vm.py" attempt1 >"$OUT/attempt1.log" 2>&1
bash "$OUT/build-server.sh" >"$OUT/build-server.log" 2>&1
python "$OUT/run_vm.py" attempt2 >"$OUT/attempt2.log" 2>&1
bash "$OUT/build-ram.sh" >"$OUT/build-ram.log" 2>&1
python "$OUT/run_vm.py" attempt3 >"$OUT/attempt3.log" 2>&1
python "$OUT/verify.py" >"$OUT/verification.txt"
awk '/  sample.fw$/ {print}' "$OUT/sample.txt" | sha256sum -c - >>"$OUT/verification.txt"
cleanup_lab_work
trap - EXIT
test ! -e "$W" && echo '_work removed' >>"$OUT/verification.txt"
cat "$OUT/verification.txt"
