#!/usr/bin/env bash
# 远程执行。ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B12-20/out/commands.sh --quick'
# 默认 --full 重现顺序对照，--quick 跳过三个定时停止的对照。保留本次原始日志。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B12-20
mode=${1:---full}
case "$mode" in --full|--quick) ;; *) echo 'Usage: commands.sh [--quick|--full]' >&2; exit 2 ;; esac
export B="$PWD" W="$PWD/_work" PY="$HOME/.conda/envs/iotverify/bin/python"
export TMPDIR="$W" XDG_CACHE_HOME="$W/cache" PYTHONDONTWRITEBYTECODE=1
# mkdir 同时防止重入和覆盖已有目录。只清理由此脚本新建的 _work。
O="$B/out/replay-$(date +%Y%m%d-%H%M%S)-$$"
export O
mkdir "$O"
echo "$O"
echo '52eb040103bf6a7eeb87d0c8cbfb005892ea4aa4587e7c1792ef03df7e0047fa  sample.fw' | sha256sum -c -
mkdir "$W"
cleanup() {
  local status=$?
  trap - EXIT
  set +e
  cd "$B" || exit 1
  if pgrep -a qemu-system | grep -F -- "$W/" > "$O/remaining-qemu.txt"; then
    echo "VM still active, preserving $W" >&2
    exit 1
  fi
  rm -rf -- "$W"
  { date -Is; sha256sum sample.fw; pgrep -a qemu-system | cut -d' ' -f1-2 || :
    test ! -e "$W" && echo '_work removed'
  } > "$O/after.txt"
  exit "$status"
}
trap cleanup EXIT
{ date -Is; hostname; sha256sum sample.fw; file sample.fw; pgrep -a qemu-system | cut -d' ' -f1-2 || :; } > "$O/before.txt"
# 只读取当前样本。原始盘有 2 个分区，起始扇区为 16384 和 147456。
cat emu_boot_probe.py >/dev/null
gzip -dc sample.fw > "$W/sdcard.img"
dd if=_work/sdcard.img of=_work/boot.fat bs=1M skip=8 count=64 status=none
dd if=_work/sdcard.img of=_work/root.img bs=1M skip=72 count=120 status=none
mkdir _work/rootfs
7z x -o_work/boot _work/boot.fat > "$O/extract.log"
debugfs -R "rdump / _work/rootfs" _work/root.img >>"$O/extract.log" 2>&1

(
  date -Is
  sha256sum sample.fw _work/{sdcard.img,boot.fat,root.img,boot/*}
  file sample.fw _work/{sdcard.img,boot.fat,root.img,boot/*}
  7z l _work/sdcard.img
  7z l _work/boot.fat
  dumpe2fs -h _work/root.img
  debugfs -R 'ls -l /dev' _work/root.img
  strings _work/boot/Image | grep -m1 'Linux version ' || :
  cd _work/rootfs
  cat usr/lib/os-release etc/inittab etc/network/interfaces
  ls -la etc/init.d/ var/www/
  file sbin/init
  for f in bin/busybox usr/sbin/dropbear sbin/ip usr/bin/dfu-util; do
    file -L "$f"
    readelf -h "$f"
    readelf -l "$f" | grep 'interpreter' || :
  done
  echo '--- Extracted tree: mode, bytes, path, symlink target ---'
  find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
) > "$O/layout.txt" 2>&1

# 工具在 UnsupportedArch 分支只打印 JSON。因此核对语法后逐字节复制。
# 首次执行时 O=$B/out。重放时 O 指向独立目录。
rc=0
( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B12-20/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 ) || rc=$?
echo "$rc" >"$O/boot.exit"
if [[ ! -s "$O/boot.json" ]]; then
  "$PY" -m json.tool "$O/boot.log" >/dev/null && cp "$O/boot.log" "$O/boot.json"
fi
cat "$O/boot.log"
# 检查本机板型与 FEC PHY 地址，QEMU 此处暂停，收到 quit 后退出。
printf 'info qtree\nquit\n' | timeout 4s qemu-system-aarch64 -M imx8mp-evk -nic user,model=imx.enet,restrict=on -nodefaults -display none -serial null -serial null -monitor stdio -S 2>&1 | grep -iE 'phy|imx.enet|mac =|usdhc|sdhci' > "$O/machine.txt"
# 原盘 192 MiB，QEMU SD 卡副本末尾补零。启动时启用一次性快照。
cp --sparse=always "$W/sdcard.img" "$W/evk.img"
truncate -s 256M "$W/evk.img"

if [[ "$mode" == --full ]]; then
# 对照 1，原始 DTB。对照进程由 timeout 回收，退出码 124 表示达到采集时限。
rc=0
timeout -k 4s 32s qemu-system-aarch64 -M imx8mp-evk -accel tcg -smp 4 -m 1G \
  -nodefaults -display none -monitor none -serial null -serial "file:$O/evk-original.log" -no-reboot \
  -kernel "$W/boot/Image" -dtb "$W/boot/imx8mp-olimex.dtb" \
  -append 'console=ttymxc1,115200 earlycon root=/dev/mmcblk2p2 rootwait rw rootfstype=ext4 loglevel=7 panic=0' \
  -drive "file=$W/evk.img,if=sd,bus=2,format=raw,id=mmcblk2,snapshot=on" \
  -nic user,model=imx.enet,restrict=on -pidfile "$W/evk-original.pid" \
  >"$O/evk-original.stderr" 2>&1 || rc=$?
echo "$rc" > "$O/evk-original.exit"
cat "$O/evk-original.stderr"
tail -35 "$O/evk-original.log" || :
# 对照 2，virt 的 DTB 由 QEMU 生成，磁盘为未补齐的原始解压盘。
rc=0
timeout -k 4s 20s qemu-system-aarch64 -M virt -cpu cortex-a53 -accel tcg -smp 2 -m 1G \
  -nodefaults -display none -monitor none -serial "file:$O/virt-original.log" -no-reboot \
  -kernel "$W/boot/Image" \
  -append 'console=ttyAMA0,115200 earlycon root=/dev/vda2 rootwait rw rootfstype=ext4 loglevel=7 panic=0' \
  -drive "file=$W/sdcard.img,if=none,format=raw,id=card,snapshot=on" -device virtio-blk-device,drive=card \
  -netdev user,id=n0,restrict=on -device virtio-net-device,netdev=n0 -pidfile "$W/virt-original.pid" \
  >"$O/virt-original.stderr" 2>&1 || rc=$?
echo "$rc" > "$O/virt-original.exit"
cat "$O/virt-original.stderr"
tail -35 "$O/virt-original.log" || :
fi

# 只修改内存中的设备树并生成 _work/evk.dtb 供 QEMU 直接加载。
"$PY" out/adapt_dtb.py list > "$W/dt.list"
"$PY" out/adapt_dtb.py apply > "$O/dtb-changes.txt"
if [[ "$mode" == --full ]]; then
# 对照 3，保留未注入任何脚本的原始根分区和 getty。
rc=0
timeout -k 4s 30s qemu-system-aarch64 -M imx8mp-evk -accel tcg -smp 4 -m 3G \
  -nodefaults -display none -monitor none -serial null -serial "file:$O/evk-adapted.log" -no-reboot \
  -kernel "$W/boot/Image" -dtb "$W/evk.dtb" \
  -append 'console=ttymxc1,115200 earlycon root=/dev/mmcblk2p2 rootwait rw rootfstype=ext4 loglevel=7 panic=0' \
  -drive "file=$W/evk.img,if=sd,bus=2,format=raw,id=mmcblk2,snapshot=on" \
  -nic user,model=imx.enet,restrict=on -pidfile "$W/evk-adapted.pid" \
  >"$O/evk-adapted.stderr" 2>&1 || rc=$?
echo "$rc" > "$O/evk-adapted.exit"
cat "$O/evk-adapted.stderr"
tail -35 "$O/evk-adapted.log" || :
fi

# 诊断轮只给分区副本添加一个自退出的观测脚本，原来的 init 和 rcS 保持原样。
cp out/S99observe "$O/S99observe"
cp --sparse=always "$W/root.img" "$W/diag-root.img"
cp --sparse=always "$W/evk.img" "$W/diag.img"
chmod 755 "$O/S99observe"
{
  debugfs -w -R "write $O/S99observe /etc/init.d/S99observe" "$W/diag-root.img"
  debugfs -w -R "set_inode_field /etc/init.d/S99observe mode 0100755" "$W/diag-root.img"
  debugfs -w -R "set_inode_field /etc/init.d/S99observe uid 0" "$W/diag-root.img"
  debugfs -w -R "set_inode_field /etc/init.d/S99observe gid 0" "$W/diag-root.img"
  debugfs -R "stat /etc/init.d/S99observe" "$W/diag-root.img"
  debugfs -R "dump /etc/init.d/S99observe $W/observer.check" "$W/diag-root.img"
  cmp "$W/observer.check" "$O/S99observe"
  dd if="$W/diag-root.img" of="$W/diag.img" bs=1M seek=72 count=120 conv=notrunc status=none
  sha256sum "$W/boot/Image" "$W/boot/imx8mp-olimex.dtb" "$W/evk.dtb" "$W/evk.img" "$W/diag.img" "$O/S99observe"
} > "$O/diag-prep.log" 2>&1
{
  date -Is
  qemu-system-aarch64 --version
  qemu-system-aarch64 -machine help | grep -E '^imx8mp-evk |^virt '
  "$PY" --version
  curl --version
  file --version
  readelf --version
  sha256sum sample.fw emu_boot_probe.py
  echo "Read-only filesystem checks (ext4 sources)"
  e2fsck -fn "$W/root.img"
  e2fsck -fn "$W/diag-root.img"
  echo "Compare padded SD card and original decompressed bytes"
  cmp -n 201326592 "$W/sdcard.img" "$W/evk.img"
  echo "All 201326592 source bytes match."
  echo "Compare critical ELF files with direct dumps from the ext4 source"
  for elf in bin/busybox usr/sbin/dropbear sbin/ip usr/bin/dfu-util; do
    debugfs -R "dump /$elf $W/elf.check" "$W/root.img"
    cmp "$W/elf.check" "$W/rootfs/$elf"
    sha256sum "$W/rootfs/$elf"
  done
  echo "rdump ownership warnings"
  grep -c 'changing ownership' "$O/extract.log" || :
  echo "Selected original kernel options, extracted from embedded IKCONFIG"
  "$PY" - <<'PYCONFIG'
import gzip, re
from pathlib import Path
s=Path('_work/boot/Image').read_bytes()
a=s.index(b'IKCFG_ST')+8
c=gzip.decompress(s[a:s.index(b'IKCFG_ED',a)]).decode()
for line in c.splitlines():
    if re.match('CONFIG_(ARCH_MXC|ARM64|SMP|MMC_SDHCI_ESDHC_IMX|FEC|SERIAL_IMX|SERIAL_IMX_CONSOLE|SERIAL_AMBA_PL011_CONSOLE|VIRTIO_MMIO|VIRTIO_BLK|VIRTIO_NET|DEVTMPFS|DEVTMPFS_MOUNT|EXT4_FS|IKCONFIG)=',line):
        print(line)
PYCONFIG
} > "$O/verification.txt" 2>&1

# 等待来宾输出就绪标记，保存 ss 和 curl。来宾 poweroff，异常时只回收自己的子进程。
"$PY" out/diagnose.py
grep -q 'buildroot login:' "$O/console.log"
grep -q 'reboot: Power down' "$O/console.log"
test -s "$O/ss.txt" && test -s "$O/probes.txt"
sha256sum sample.fw

