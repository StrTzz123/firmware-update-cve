#!/usr/bin/env bash
# On Tsinghua. From a client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-22/out/commands.sh'
# Full replay by default. Pass 'auto' to skip earlier failed and diagnostic attempts.
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
set -euo pipefail
umask 077
LAB="$HOME/lab_runs/B08-22"
cd "$LAB"
W="$LAB/_work"
O="$LAB/out"
P="$HOME/.conda/envs/iotverify/bin/python"
export TMPDIR="$W/tmp" TEMP="$W/tmp" TMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 GOCACHE="$W/gocache" GOTMPDIR="$W/tmp" GOTELEMETRY=off
MODE="${1:-all}"
case "$MODE" in all|auto) ;; *) echo "Usage: bash out/commands.sh [all|auto]" >&2; exit 2;; esac
SRC="$O"
sha256sum -c "$SRC/sample.sha256"
test ! -e "$W" && test ! -L "$W" || { echo "Existing _work, stopping" >&2; exit 1; }
O="$SRC/replay-$(date +%Y%m%d-%H%M%S)-$$"
mkdir "$O"
export B0822_OUTPUT="$O"
echo "Replay results: $O"
only_ours() { pgrep -a qemu-system | grep -F "$W/" || true; }
test -z "$(only_ours)"
mkdir "$W"
finish_lab() {
  local result=$?
  trap - EXIT
  only_ours > "$O/qemu.after"
  if test -s "$O/qemu.after"; then
    echo "VM still present. See $O/qemu.after" >&2
    exit 1
  fi
  cd "$LAB"
  rm -rf -- "$W"
  sha256sum -c "$SRC/sample.sha256" > "$O/integrity.txt" || result=1
  exit "$result"
}
trap finish_lab EXIT
cat "$LAB/emu_boot_probe.py" >/dev/null
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$XDG_DATA_HOME" "$O"
sha256sum sample.fw > "$O/sample.sha256"
unzip -o sample.fw Recovery_Instruction.pdf QGenie_Recovery.bix -d "$W" > "$O/unpack.log"
B="$W/QGenie_Recovery.bix"
{
  date -Is; uname -ms; file sample.fw; cat "$O/sample.sha256"; unzip -l sample.fw
  file "$B"; od -Ax -tx1z -N 160 "$B"
  HOME="$W" binwalk "$B" || true
} > "$O/layout.txt" 2>&1
B="$W/QGenie_Recovery.bix"
R="$W/rootfs"
unsquashfs -s -o 1900544 "$B" >> "$O/layout.txt" 2>&1
unsquashfs -ll -o 1900544 "$B" > "$O/squashfs.list" 2>&1
rc=0
unsquashfs -no-progress -processors 2 -no-xattrs -o 1900544 -d "$R" "$B" >> "$O/unpack.log" 2>&1 || rc=$?
printf 'unsquashfs exit=%s\n' "$rc" >> "$O/unpack.log"
test -d "$R/bin"
R="$W/rootfs"
{
  echo "=== Main ELF files ==="
  (cd "$R"
   ls -l sbin/init bin/sh
   for p in bin/busybox sbin/init usr/sbin/httpd usr/sbin/upgraded usr/sbin/nvram; do
     file -L "$p"
     readelf -h "$p"
     readelf -lW "$p" | grep interpreter || true
     readelf -dW "$p" | grep NEEDED || true
   done
   echo "=== Firmware init ==="
   cat etc/inittab etc/init.d/httpd
   echo "=== Extracted tree (paths relative to rootfs) ==="
   find . -printf '%y %p %l\n' | LC_ALL=C sort
  )
  echo "=== Original SquashFS metadata including device node ==="
  cat "$O/squashfs.list"
} >> "$O/layout.txt" 2>&1
{
  echo "=== Recovery_Instruction.pdf (selected lines, pdftotext) ==="
  pdftotext "$W/Recovery_Instruction.pdf" - | grep -E 'Recovery Mode|QGenie_Recovery.bix|192.168.60.|basic functions'
  echo "=== /etc/preinit (selected lines) ==="
  grep -nE 'nvram (upgrade|boot)|network-lan boot|mount_root|exec /sbin/init|mknod.*(nvram|mtdblock5)' "$R/etc/preinit"
  echo "=== /etc/inittab ==="
  cat "$R/etc/inittab"
  echo "=== /etc/init.d/rcS ==="
  cat "$R/etc/init.d/rcS"
  echo "=== /etc/rc.d/R* ==="
  (cd "$R"; ls -l etc/rc.d/R*)
  echo "=== /etc/init.d/done (selected lines) ==="
  grep -nE 'RECOVERY=|sysstat=|gauge host ready' "$R/etc/init.d/done"
  echo "=== /etc/init.d/boot (selected lines) ==="
  grep -nE 'date 0101|mkdir -p /var/run' "$R/etc/init.d/boot"
} > "$O/boot-path.txt"
export GOMODCACHE="$W/gomod" GOPATH="$W/go" GOENV=off GOFLAGS="-p=4" GOMAXPROCS=4
if [[ "$MODE" == all ]]; then
only_ours > "$O/qemu.before" || test $? = 1
test ! -s "$O/qemu.before"
rc=0
(
  cd ~/IotAgentQemu
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-22/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
) || rc=$?
echo "$rc" > "$O/boot.exit"
only_ours > "$O/qemu.after_probe" || test $? = 1
test ! -s "$O/qemu.after_probe"
fi
K="$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta"
MOD="$HOME/datasets/kernels/malta_419_modules"
{
  qemu-system-mipsel --version
  qemu-system-mipsel -machine help
  file "$K" "$MOD"/{mii,pcnet32}.ko
  sha256sum "$K" "$MOD"/{mii,pcnet32}.ko "$LAB/emu_boot_probe.py"
  "$P" - "$W" <<'PY'
from pathlib import Path
import lzma, sys, zlib, struct, re
base=Path(sys.argv[1])
img=(base/'QGenie_Recovery.bix').read_bytes()
hcrc,_,n,load,entry,dcrc=struct.unpack(">6I",img[4:28])
print("Header CRC32 matches:",zlib.crc32(img[:4]+bytes(4)+img[8:64])==hcrc)
print("Payload CRC32 matches:",zlib.crc32(img[64:64+n])==dcrc)
lz=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
blob=lz.decompress(img[64:1900544])
print("uncompressed kernel:",len(blob), "bytes", "load",hex(load),"entry",hex(entry))
(base/"kernel.raw").write_bytes(blob)
for s in re.findall(rb'[ -~]{8,}', blob):
    if re.search(rb'(^Linux version |console=tty|^Ralink |^MediaTek |^MT7620|^ralink |^RT[0-9]+ SoC|^CONFIG_CMDLINE=)',s,re.I):
        print(s[:320].decode())
PY
} > "$O/kernel-info.txt" 2>&1
if [[ "$MODE" == all ]]; then
test -z "$(only_ours)"
NATIVE=(qemu-system-mipsel -M malta -cpu 24Kf -m 256 -display none -nic none -monitor none -no-reboot)
rc=0
timeout -k 3s 12s "${NATIVE[@]}" -serial stdio -serial "file:$O/uimage.ttyS1.log" -kernel "$B" > "$O/uimage.log" 2>&1 || rc=$?
echo "$rc" > "$O/uimage.exit"
test -z "$(only_ours)"
"$P" - "$W" <<'PY'
from pathlib import Path
import sys,struct
base=Path(sys.argv[1])
blob=(base/'kernel.raw').read_bytes()
load,entry=struct.unpack('>II',(base/'QGenie_Recovery.bix').read_bytes()[16:24])
ident=b'\x7fELF\x01\x01\x01'+bytes(9)
hdr=struct.pack('<16sHHIIIIIHHHHHH',ident,2,8,1,entry,52,0,0x50001001,52,32,1,0,0,0)
seg=struct.pack('<IIIIIIII',1,4096,load,load,len(blob),len(blob),7,4096)
(base/'vendor.elf').write_bytes((hdr+seg).ljust(4096,b'\0')+blob)
PY
readelf -hl "$W/vendor.elf" >> "$O/kernel-info.txt"
rc=0
timeout -k 3s 12s "${NATIVE[@]}" -serial "file:$O/vendor.ttyS0.log" -serial "file:$O/vendor.ttyS1.log" -kernel "$W/vendor.elf" -append "console=ttyS0,115200 init=/etc/preinit" > "$O/vendor.log" 2>&1 || rc=$?
echo "$rc" > "$O/vendor.exit"
test -z "$(only_ours)"
"$P" - "$W" <<'PY'
from pathlib import Path
import sys,struct
base=Path(sys.argv[1])
blob=(base/'kernel.raw').read_bytes()
load,entry=struct.unpack('>II',(base/'QGenie_Recovery.bix').read_bytes()[16:24])
assert not any(blob[0x2000:0x3040])
ident=b'\x7fELF\x01\x01\x01'+bytes(9)
hdr=struct.pack('<16sHHIIIIIHHHHHH',ident,2,8,1,entry,52,0,0x50001001,52,32,2,0,0,0)
def seg(off,n):
    return struct.pack('<IIIIIIII',1,4096+off,load+off,load+off,n,n,7,4096)
(base/'split.elf').write_bytes((hdr+seg(0,0x2000)+seg(0x3040,len(blob)-0x3040)).ljust(4096,b'\0')+blob)
PY
readelf -hl "$W/split.elf" >> "$O/kernel-info.txt"
rc=0
timeout -k 3s 15s "${NATIVE[@]}" -serial "file:$O/split.ttyS0.log" -serial "file:$O/split.ttyS1.log" -kernel "$W/split.elf" -append "console=ttyS0,115200 init=/etc/preinit" > "$O/split.log" 2>&1 || rc=$?
echo "$rc" > "$O/split.exit"
test -z "$(only_ours)"
"$P" "$SRC/build.py" firmware
"$P" "$SRC/run_vm.py" firmware
test -z "$(only_ours)"
fi
D="$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness"
(
  cd "$D/guest_busd"
  GOOS=linux GOARCH=mipsle GOMIPS=softfloat CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOWORK=off \
    go build -trimpath -ldflags '-s -w' -o "$W/busd" .
)
sed 's|"/var/nvram_socket"|"/lab/nvram_socket"|g' "$D/guest_nvram_shim/libnvram_busd.c" > "$W/nvram.c"
cat >> "$W/nvram.c" <<'C'
/* Non-persistent emulation of the EZPacket force-set operation. */
int nvram_fset(const char *name,const char *value){return nvram_set(name,value);}
C
clang --target=mipsel-linux-gnu -mabi=32 -msoft-float -fuse-ld=lld -ffreestanding -shared -fPIC -nostdlib -O2 -Wl,--hash-style=sysv -Wl,-soname,labnv.so -o "$W/labnv.so" "$W/nvram.c"
sha256sum "$W/busd" "$W/labnv.so" "$D/guest_nvram_shim/libnvram_busd.c" > "$O/components.sha256"
if [[ "$MODE" == all ]]; then
  "$P" "$SRC/build.py" volatile
  "$P" "$SRC/run_vm.py" volatile
  test -z "$(only_ours)"
fi
"$P" "$SRC/build.py" auto
"$P" "$SRC/run_vm.py" auto
test -z "$(only_ours)"
# Copy the clean cold boot outputs verbatim. A missing file indicates an incomplete run.
for f in console.log ttyS1.log dmesg.txt state.txt post-state.txt netstat.txt post-netstat.txt host-ss.txt probes.txt curl.stderr run.json qemu.stderr; do
  cp "$O/auto/$f" "$O/$f"
done
"$P" - "$O" <<'PY'
from pathlib import Path
import json,sys,re,hashlib
out=Path(sys.argv[1])
run=json.loads((out/'run.json').read_text())
data=(out/'probes.txt').read_bytes()
head,sep,body=data.partition(b'\r\n\r\n')
log=(out/'console.log').read_bytes()
summary=dict(run)
summary.update(response_sha256=hashlib.sha256(data).hexdigest(),body_bytes=len(body),
    title=[t.decode('utf8','replace') for t in re.findall(br'<title>(.*?)</title>',body,re.I)],
    sysstat_ready=b'[lab] sysstat=ready' in log,post_ready=b'[lab] post-probe sysstat=ready' in log,
    guest_port_80=b'0.0.0.0:80 ' in (out/'netstat.txt').read_bytes(),
    console_complete=b'=== COMPLETE ===' in log)
(out/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
if not all([run["curl_exit"]==0,run.get("status")=="HTTP/1.1 200 OK",summary["title"]==["Recovery Mode"],summary["guest_port_80"],summary['console_complete'],summary['sysstat_ready'],summary['post_ready']]):
    sys.exit('Recovery page check failed')
PY
