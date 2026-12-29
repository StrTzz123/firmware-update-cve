#!/usr/bin/env bash
# 在 Tsinghua 上运行。首次实验 B=$HOME/lab_runs/B08-17，O=$B/out，W=$B/_work。
# 复跑放到新建的 out/r.XXXXXX/ 子目录，防止覆盖原始证据。须与随附脚本一起使用。
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-17/out/commands.sh --replay'
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-17"
ROOT=$PWD
if [[ "${1:-}" != --replay ]]; then
  echo 'Use bash out/commands.sh --replay on Tsinghua to create an independent run.'
  exit 0
fi
exec 9<"$ROOT/out/commands.sh"
flock -n 9 || { echo 'Replay already running' >&2; exit 1; }
sha256sum -c out/sample.sha256
cd "$(mktemp -d "$ROOT/out/r.XXXXXX")"
echo "Replay directory: $PWD"
ln -s "$ROOT/sample.fw" sample.fw
ln -s "$ROOT/emu_boot_probe.py" emu_boot_probe.py
mkdir out
cp "$ROOT"/out/{guest-init.sh,observe.sh,control.sh,watch_probe.py,run_virt.py} out/
cat emu_boot_probe.py >/dev/null
set -euo pipefail
umask 077
B="$PWD"; W="$B/_work"; O="$B/out"
mkdir -p "$W"/{tmp,cache,config} "$O"
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONDONTWRITEBYTECODE=1
export LC_ALL=C
ulimit -c 0
assert_idle() {
  if pgrep -a qemu-system | grep -F "$ROOT/"; then
    echo 'Another B08-17 VM is still running' >&2
    exit 1
  fi
}
assert_idle

# 1. 识别 OPSE，按各段长度切分，解包两个 SquashFS 和一个 JFFS2。
date -u > out/start_utc.txt
sha256sum sample.fw > out/sample.sha256
file sample.fw > out/file.txt
od -Ax -tx1z -N256 sample.fw >> out/file.txt
HOME="$W" binwalk sample.fw > out/binwalk.log 2>&1 || cat out/binwalk.log
python - <<'PY' >out/parts.txt
from pathlib import Path
import struct,lzma
d=Path("sample.fw").read_bytes()
pos=96
while pos<len(d):
    sz=struct.unpack_from('<I',d,pos-44)[0]
    name=d[pos-40:pos-8].split(b'\0')[0].decode('ascii','replace')
    print(pos,hex(pos),sz,name,repr(d[pos:pos+10]),'last+1',pos+sz)
    if name not in ('rootfs','miservice','customer','uImage','u-boot'):raise ValueError(name)
    Path('_work',name+'.img').write_bytes(d[pos:pos+sz])
    if name=='uImage':
        Path('_work/Image').write_bytes(lzma.decompress(d[pos+64:pos+64+int.from_bytes(d[pos+12:pos+16],'big')]))
    pos+=sz+52
PY
for f in rootfs miservice; do
  rc=0
  unsquashfs -p 2 -no-progress -d "$W/$f" "$W/$f.img" >"out/$f.extract.log" 2>&1 || rc=$?
  echo "$f status=$rc" >>out/parts.txt
  test -d "$W/$f"
done
HOME="$W" jefferson "$W/customer.img" -d "$W/customer" >out/customer.extract.log 2>&1 || echo "jefferson status=$?" >>out/parts.txt
{
 cat out/sample.sha256 out/file.txt out/binwalk.log out/parts.txt
 echo '=== Kernel, QEMU machines and modules ==='
 strings _work/Image | grep -E '^Linux version' || :
 strings _work/miservice/modules/4.9.84/mi_sys.ko | grep '^vermagic=' || :
 qemu-system-arm --version
 qemu-system-arm -machine help
 sha256sum _work/*.img _work/Image "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
 echo '=== Extracted tree (rootfs -> /, miservice -> /config, customer -> /customer) ==='
 (cd _work && find rootfs miservice customer -printf '%M %10s %p %l\n' | sort -k3)
 echo '=== file / readelf ==='
 for f in _work/rootfs/bin/{busybox,ipcmonitor} _work/customer/{ipcamera,watchdog,riu_w} _work/miservice/config_tool; do
   file "$f"; readelf -h "$f"; readelf -A "$f"; readelf -d "$f" | grep NEEDED || :
 done
 for s in _work/rootfs/etc/{inittab,init.d/rcS,fstab,profile} _work/customer/{boot.sh,demo.sh,version.txt,update/version.txt}; do
   echo "=== $s ==="; cat "$s"; echo
 done
} > out/layout.txt 2>&1

# 2. 原工具只接收根分区。旁路观察程序只读取本轮临时 PID 文件，向本机转发端口发送 GET /。
export GOCACHE="$W/cache/go-build" GOTMPDIR="$W/tmp" GOTELEMETRY=off
(
 cd "$HOME/IotAgentQemu" || exit 1
 "$HOME/.conda/envs/iotverify/bin/python" "$B/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
) &
hpid=$!
python "$O/watch_probe.py" "$hpid" >out/probe_watch.log 2>&1 || :
status=0; wait "$hpid" || status=$?
echo "$status" >out/boot.exit
if [[ ! -s out/boot.json ]]; then
  python -c 'import json;json.load(open("out/boot.log"))' 2>/dev/null && cp out/boot.log out/boot.json || :
fi

# 3. 先尝试厂商 uImage，再试其解压后的 ARM Image。只检查早期串口输出。
assert_idle
(
  q=(qemu-system-arm -name B08-17-stock -M "virt,highmem=off" -cpu cortex-a15 -accel tcg -smp 1 -m 512M -nodefaults -display none -no-reboot -monitor none -nic none -serial "file:$O/stock_console.log" -kernel "$W/uImage.img" -append "console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 panic=-1")
  printf '%q ' timeout -k 3s 12s "${q[@]}" >out/stock_command.txt
  rc=0
  HOME="$W" timeout -k 3s 12s "${q[@]}" >out/stock_qemu.log 2>&1 || rc=$?
  echo "$rc" >out/stock.exit
)
assert_idle
(
  q=(qemu-system-arm -name B08-17-raw -M "virt,highmem=off" -cpu cortex-a15 -accel tcg -smp 1 -m 512M -nodefaults -display none -no-reboot -monitor none -nic none -serial "file:$O/raw_console.log" -kernel "$W/Image" -append "console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 panic=-1")
  printf '%q ' timeout -k 3s 12s "${q[@]}" >out/raw_command.txt
  rc=0
  HOME="$W" timeout -k 3s 12s "${q[@]}" >out/raw_qemu.log 2>&1 || rc=$?
  echo "$rc" >out/raw.exit
)
assert_idle

# 4. 组装临时 initramfs，真实的 /sbin/init 执行原始的 inittab、rcS 和 demo.sh。
K="$HOME/datasets/kernels/arm_virt"
R="$W/ramfs"
mkdir -p "$R"
cp -a "$W/rootfs/." "$R/"
cp -a "$W/miservice/." "$R/config/"
cp -a "$W/customer/." "$R/customer/"
mkdir -p "$R/lab"
cp "$K"/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng,virtio_console}.ko "$R/lab/"
install -m 0755 "$O/guest-init.sh" "$R/lab/start"
install -m 0755 "$O/observe.sh" "$R/lab/observe"
(cd "$R" && find . -print0 | sort -z | cpio --null -o -H newc -R 0:0 > "$W/virt.cpio") 2> "$O/cpio.log"
assert_idle
python "$O/run_virt.py" "$O"
assert_idle

# 5. 独立延时复测。第 5 个快照专用于人为启动的空目录 BusyBox HTTP 对照。
mkdir -p "$O/extended"
sed '/^snapshot 3$/r out/control.sh' "$O/observe.sh" > "$R/lab/observe"
sed -e 's/start < 88:/start < 180:/' -e 's/in (1,2,3):/in (1,2,3,4,5):/' -e 's/=== firmware init \/ snapshot/=== extended (5 = manual BusyBox control) \/ snapshot/' "$O/run_virt.py" > "$O/extended/run_virt.py"
(cd "$R" && find . -print0 | sort -z | cpio --null -o -H newc -R 0:0 > "$W/virt.cpio") 2> "$O/extended/cpio.log"
assert_idle
python "$O/extended/run_virt.py" "$O/extended"
assert_idle
{
  echo '=== Board strings / target environment ==='
  strings _work/Image | grep -E '^(infinity6e_boot_secondary|sstar,infinity6e|sstar,uart|sstar,gpio)$' || :
  grep -E '^(CONFIG_(ARM_PATCH_PHYS_VIRT|BLK_DEV_INITRD|ARCH_VIRT|MTD_RAM|JFFS2_FS|SQUASHFS|MTD_BLOCK|VIRTIO_NET|VIRTIO_MMIO)=|# CONFIG_ARCH_MSTARV7 )' "$HOME"/datasets/kernels/arm_virt/config-6.1.0-50-armmp
  ls "$HOME/datasets/kernels/arm_virt/modules/"
  echo '=== Extracted file and link counts, without following symlinks ==='
  for d in _work/rootfs _work/miservice _work/customer; do
    echo "$d"
    find "$d" -printf '%y\n' | sort | uniq -c
  done
  echo '=== Firmware files in combined initramfs source vs. original unpacked files ==='
  for s in rootfs/sbin/init rootfs/etc/inittab rootfs/etc/init.d/rcS customer/demo.sh customer/ipcamera; do
    sha256sum "_work/$s" "_work/ramfs/${s#rootfs/}"
    cmp "_work/$s" "_work/ramfs/${s#rootfs/}"
  done
  echo '=== Tools ==='
  for t in python binwalk jefferson unsquashfs file readelf qemu-system-arm cpio curl; do command -v "$t"; done
  sha256sum emu_boot_probe.py
  python --version
  curl -V
} >>out/layout.txt 2>&1

# 6. 核对样本并清理本轮目录。
sha256sum -c "$O/sample.sha256" >"$O/integrity.txt"
sha256sum sample.fw >>"$O/integrity.txt"
{
  date -u
  echo 'pgrep -a qemu-system | grep -F "$ROOT/" (B08-17 only)'
  pgrep -a qemu-system | grep -F "$ROOT/" || echo 'No matching B08-17 VM'
} >"$O/cleanup.txt"
assert_idle
test "$W" = "$PWD/_work" && test -d "$W" && test ! -L "$W"
rm -rf -- "$W"
test ! -e "$W"
echo '_work removed' >>"$O/cleanup.txt"
assert_idle
date -u >>"$O/cleanup.txt"
