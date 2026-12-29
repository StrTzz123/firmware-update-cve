#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-13/out/commands.sh'
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B04-13
umask 077
B=$PWD
W=$B/_work
SOURCE=$B/out
case "${RUN_SET:-all}" in
  all|native|factory|seeded|assisted|br0|combined|staged|no-button) ;;
  *) echo "Unknown RUN_SET" >&2; exit 2 ;;
esac
O=$SOURCE/replay-$(date +%Y%m%d-%H%M%S)-$$
mkdir "$O"
echo "Run directory $O"
[ ! -e "$W" ] && [ ! -L "$W" ] || { echo "Existing _work directory, exiting to preserve its contents." >&2; exit 1; }
mkdir "$W"
cleanup() {
  pgrep -a qemu-system > "$O/qemu.after.txt" || :
  if grep -Fq "$W/" "$O/qemu.after.txt"; then
    echo "VM still uses $W, preserving work area" >&2
    return 1
  fi
  rm -rf -- "$W"
  sha256sum -c "$SOURCE/sample.sha256" > "$O/integrity.txt"
}
trap cleanup EXIT
sha256sum -c "$SOURCE/sample.sha256"
export LAB_BASE=$B
cp "$SOURCE"/{record-qemu.py,collect.py} "$O/"
sed -i "s|^b=o.parents.*|b=Path(os.environ['LAB_BASE'])|" "$O/collect.py"
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1
export LC_ALL=C
P=$HOME/.conda/envs/iotverify/bin/python
H=$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness
R=$W/rootfs
K=$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta
export GOCACHE=$W/go-build GOPATH=$W/gopath GOTMPDIR=$W/tmp GOTELEMETRY=off GOFLAGS="-buildvcs=false -p=4" GOMAXPROCS=4
export XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data XDG_STATE_HOME=$W/state
export IOT_QEMU_MIPSEL=$O/record-qemu.py
export LAB_OUT=$O
mkdir -p "$W"/{tmp,cache,unpack}

{
  date -Ins
  uname -srm
  "$P" --version
  qemu-system-mipsel --version
  curl -q --version | head -1
  unsquashfs -version || :
  readelf --version | head -1
  clang --version | head -1
  go version
  sha256sum "$B/emu_boot_probe.py" "$H"/{family_live_backend,vm_substrate,resource_closure,env_paths,run_dcal37_emulation_benchmark}.py "$H"/guest_busd/main.go "$H"/guest_nvram_shim/libnvram_busd.c
} > "$O/environment.txt" 2>&1

pgrep -a qemu-system > "$O/qemu.before.txt" || :
sha256sum sample.fw > "$O/sample.sha256"
unzip -o sample.fw -d "$W/unpack" > "$O/unzip.log"
f=$(echo "$W"/unpack/*.flash)
HOME=$W/cache binwalk "$f" > "$O/binwalk.txt"
rc=0
unsquashfs -processors 2 -no-progress -o 2097152 -d "$R" "$f" > "$O/unsquashfs.log" 2>&1 || rc=$?
[ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]
echo "$rc" > "$O/unsquashfs.exit"
sha256sum _work/rootfs/{sbin/init,sbin/rc,sbin/resetbutton,usr/sbin/httpd,etc/defaults.bin,bin/busybox} > "$O/vendor.sha256"

"$P" - "$f" > "$O/vendor-kernel.txt" <<'PY'
import lzma,re,sys
from pathlib import Path
b=Path(sys.argv[1]).read_bytes()[64:2097152]
k=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(b,max_length=6021248)
print('LZMA bytes decompressed',len(k))
for match in re.finditer(rb'Linux version [ -~]{1,260}',k):
    print(match.group(0).decode())
PY

f=$(echo "$W"/unpack/*.flash)
{
  cat "$O/sample.sha256"; unzip -l sample.fw
  file sample.fw "$f"; sha256sum "$f"; cat "$O/binwalk.txt"
  echo "=== Original SquashFS metadata (incl. devices) ==="
  unsquashfs -s -o 2097152 "$f"
  unsquashfs -lln -o 2097152 "$f"
  echo "=== Extracted files and links ==="
  (cd "$R"; find . -printf '%y %m %s %p %l\n' | sort -k4)
  echo "=== Firmware executables ==="
  (cd "$R"; for e in sbin/init sbin/rc bin/busybox usr/sbin/httpd usr/sbin/nvram lib/libnvram.so; do
    file "$e"; readelf -h "$e"
    readelf -l "$e" | grep 'interpreter' || :
  done)
  echo "=== Emulation kernel and modules ==="
  file "$K" "$HOME"/datasets/kernels/malta_419_modules/*.ko
  sha256sum "$K" "$HOME"/datasets/kernels/malta_419_modules/*.ko
  qemu-system-mipsel --version
} > "$O/layout.txt" 2>&1
(cd "$HOME/IotAgentQemu"; "$P" "$B/emu_boot_probe.py" --help) > "$O/probe-help.txt" 2>&1

if [ "${RUN_SET:-all}" = all ]; then
rc=0
(cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > "$O/boot.exit"
pgrep -a qemu-system > "$O/qemu.after-probe.txt" || :
if grep -Fq "$W/" "$O/qemu.after-probe.txt"; then echo "VM still alive, stop before next run." >&2; exit 1; fi

mkdir -p "$O/recheck"
: > "$O/recheck/guest.commands.txt"
(cd "$HOME/IotAgentQemu" && LAB_OUT="$O/recheck" "$P" "$O/collect.py" --rootfs "$R" --probe "GET /" --json "$O/recheck/boot.json" > "$O/recheck/boot.log" 2>&1)
pgrep -a qemu-system > "$O/qemu.after-recheck.txt" || :
if grep -Fq "$W/" "$O/qemu.after-recheck.txt"; then echo "VM still alive" >&2; exit 1; fi
for pair in boot.console.log:console.log probes.txt:probes.txt netstat.txt:netstat.txt ss.txt:ss.txt interfaces.txt:interfaces.txt; do
  cp "$O/recheck/${pair%:*}" "$O/${pair#*:}"
done

fi
mkdir -p "$W/lab"
(cd "$HOME/IotAgentQemu"; "$P" - "$W/lab" <<'PY'
import sys
from pathlib import Path
from experiments.mvp_guardrailed_harness.vm_substrate import compile_guest_busd, compile_guest_nvram_shim
lab=Path(sys.argv[1])
compile_guest_busd("mipsel",lab).rename(lab/'busd')
compile_guest_nvram_shim("mipsel",lab).rename(lab/'libnvram_busd.so')
PY
)
cp "$HOME"/datasets/kernels/malta_419_modules/{mii,pcnet32}.ko "$W/lab/"

run_system() {
  local variant=$1
  if [ "${RUN_SET:-all}" != all ] && [ "$RUN_SET" != "$variant" ]; then return 0; fi
  cp "$SOURCE/$variant"/{early.sh,observe.sh,pack.py,run-vm.py} "$O/"
  sed -i "s|^work=out.parent/|work=Path(os.environ['LAB_BASE'])/|" "$O/pack.py"
  sed -i "s|^w=o.parent/|w=Path(os.environ['LAB_BASE'])/|" "$O/run-vm.py"
  "$P" "$O/run-vm.py" "$variant" > "$O/$variant.log" 2>&1
}
run_system native
# Preserve the NVRAM socket even if the vendor mounts tmpfs on /tmp (var -> tmp/var).
sed 's|^#define NVRAM_SOCK_PATH "/var/nvram_socket"|#define NVRAM_SOCK_PATH "/lab/nvram_socket"|' "$H/guest_nvram_shim/libnvram_busd.c" > "$W/bus.c"
clang --target=mipsel-linux-gnu -mabi=32 -msoft-float -fuse-ld=lld -ffreestanding -shared -fPIC -nostdlib -O2 -Wl,--hash-style=sysv -Wl,-soname,libnvram_busd.so -Wall -Wextra -o "$W/lab/libnvram_busd.so" "$W/bus.c"

# An earlier failed run used the unfiltered empty terminal entry.
# Set INCLUDE_FAILED_SEED=1 to also reproduce that diagnostic.
if [ "${INCLUDE_FAILED_SEED:-0}" = 1 ] || [ "${RUN_SET:-all}" = factory ]; then run_system factory; fi
run_system seeded

run_system assisted
run_system br0
run_system combined
run_system staged
run_system no-button
"$P" "$SOURCE/summarize.py" "$O"
