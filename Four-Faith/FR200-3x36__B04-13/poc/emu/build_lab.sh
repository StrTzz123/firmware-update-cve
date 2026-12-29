#!/usr/bin/env bash
# Build the emulation lab for B04-13 (Four-Faith FR200-3x36, MIPS32 LE, MT7620).
#  1) unzip the vendor package, extract the SquashFS rootfs (read-only use of the firmware)
#  2) compile the harness NVRAM stand-in (busd + LD_PRELOAD shim) for mipsel
#  3) pack the guest initramfs with the unmodified vendor rootfs + /lab helpers
# Everything is written under <report_dir>/_work (deleted again after the run).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
R=$(cd "$HERE/../.." && pwd)
FW=${FW:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_04/fourfaith/FR200-3x36-STD-VPN-20201225.zip}
W=$R/_work
ROOTFS=$W/rootfs
LAB=$W/lab
H=$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness
P=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$W"/{tmp,cache,config,data,state,unpack}
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data XDG_STATE_HOME=$W/state
export GOCACHE=$W/go-build GOPATH=$W/gopath GOTMPDIR=$W/tmp GOTELEMETRY=off GOFLAGS="-buildvcs=false -p=4" GOMAXPROCS=4
export PYTHONDONTWRITEBYTECODE=1
if [ ! -e "$ROOTFS/usr/sbin/httpd" ]; then
  sha256sum "$FW"
  "$P" -I - "$FW" "$W/unpack" <<'PY'
import sys, zipfile, os
src, dst = sys.argv[1], sys.argv[2]
for i in zipfile.ZipFile(src).infolist():
    data = zipfile.ZipFile(src).read(i)
    open(os.path.join(dst, os.path.basename(i.filename)), 'wb').write(data)
    print('extracted', i.filename, len(data))
PY
  FLASH=$(echo "$W"/unpack/*.flash)
  file "$FLASH"
  unsquashfs -processors 2 -no-progress -o 2097152 -d "$ROOTFS" "$FLASH" > "$W/unsquashfs.log" 2>&1 || [ $? -eq 2 ]   # 2 = device nodes skipped (non-root)
  unsquashfs -lln -o 2097152 "$FLASH" > "$W/sqfs-list.txt" 2>&1
  (cd "$ROOTFS" && sha256sum sbin/init sbin/rc usr/sbin/httpd etc/defaults.bin bin/busybox > "$W/vendor.sha256")
fi
mkdir -p "$LAB"
(cd "$HOME/IotAgentQemu" && "$P" - "$LAB" <<'PY'
import sys
from pathlib import Path
from experiments.mvp_guardrailed_harness.vm_substrate import compile_guest_busd, compile_guest_nvram_shim
lab = Path(sys.argv[1])
compile_guest_busd("mipsel", lab).rename(lab / 'busd')
compile_guest_nvram_shim("mipsel", lab).rename(lab / 'libnvram_busd.so')
PY
)
cp "$HOME"/datasets/kernels/malta_419_modules/{mii,pcnet32}.ko "$LAB/"
# the vendor init mounts tmpfs over /tmp (var -> tmp/var): keep the NVRAM socket outside /var
sed 's|^#define NVRAM_SOCK_PATH "/var/nvram_socket"|#define NVRAM_SOCK_PATH "/lab/nvram_socket"|' "$H/guest_nvram_shim/libnvram_busd.c" > "$W/bus.c"
clang --target=mipsel-linux-gnu -mabi=32 -msoft-float -fuse-ld=lld -ffreestanding -shared -fPIC -nostdlib -O2 -Wl,--hash-style=sysv -Wl,-soname,libnvram_busd.so -o "$LAB/libnvram_busd.so" "$W/bus.c"
"$P" -I "$HERE/pack.py" "$ROOTFS" "$LAB" "$W/sqfs-list.txt" "$HERE/lab_early.sh" "$HERE/lab_observe.sh" "$W/guest.cpio"
echo "lab ready: $W/guest.cpio"
