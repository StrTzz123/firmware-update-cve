#!/usr/bin/env bash
# 在 Tsinghua 上通过 bash ~/lab_runs/B15-07/out/commands.sh 复现。
# 默认只复现实用的 FAT32 方案。增加 --all 可按原顺序重放含早期失败在内的四轮。
case "${1:-}" in ''|--all) ;; *) echo 'Usage: bash commands.sh [--all]' >&2; exit 2;; esac
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-07"
RUN=$PWD
SRC=$RUN/out
W=$RUN/_work
umask 077
test ! -e "$W" && test ! -L "$W" || { echo "_work exists, stop" >&2; exit 1; }
sha256sum -c "$SRC/sample.sha256"
O=$(mktemp -d "$SRC/replay.XXXXXX")
TOP=$O
echo "Output directory $O"
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1 PYTHONPYCACHEPREFIX=$W/pycache
cp "$SRC"/{b1507-observe.sh,b1507-observe.service,insert-init.txt} "$O/"
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/before.txt" || :
# 检查 --help 对应的参数和提前返回逻辑。
cat emu_boot_probe.py
mkdir _work
cleanup() {
  O=$TOP
  cd "$RUN"
  if pgrep -a qemu-system | grep -F "$W/" > "$O/remaining.txt"; then
    echo "VM still holds work files. Preserving _work." >&2
    return 1
  fi
  rm -rf -- "$W"
  sha256sum -c "$O/sample.sha256" | tee "$O/sample-check.txt"
  pgrep -a qemu-system | awk '{print $1,$2}' > "$O/after.txt" || :
}
trap cleanup EXIT

# 1. 解包并记录原厂引导配置。
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$W/pkg" "$W/rootfs"
sha256sum sample.fw > "$O/sample.sha256"
unzip -o sample.fw -d "$W/pkg" > "$O/extract.log"
cd "$W/pkg"
{
file -- * boot/grub/grub.conf
cat boot/grub/grub.conf
debugfs -R stats image-lspeed-quark.ext3
debugfs -R 'ls -l /' image-lspeed-quark.ext3
gzip -dc core-image-minimal-initramfs-quark.cpio.gz | cpio -it
tar -tzf modules-quark.tgz
} > "$O/package.txt" 2>&1
debugfs -R "rdump / $W/rootfs" image-lspeed-quark.ext3 >> "$O/extract.log" 2>&1
# 2. 在解包目录收集架构和文件清单，先执行指定探测器。
# UnsupportedArch 分支未落盘，将有效的 stdout 原样复制到 boot.json。
cd "$W/rootfs"
{
unzip -l "$RUN/sample.fw"
file "$W/pkg/"{bzImage,*.ext3,*.tgz,*.gz}
ls -l sbin/init bin/busybox
for bin in lib/systemd/systemd bin/busybox.nosuid usr/sbin/lighttpd usr/bin/ipstack usr/bin/gpioman; do
  file "$bin"
  readelf -h "$bin"
done
file etc/custscripts/firmup_mon.sh usr/sbin/mobile.sh
printf '\n# debugfs rdump exported tree, path / link target, mode and size in bytes\n'
LC_ALL=C find . -xdev -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
} > "$O/layout.txt" 2>&1
cd "$HOME/IotAgentQemu"
rc=0
"$HOME/.conda/envs/iotverify/bin/python" "$RUN/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
if [ ! -s "$O/boot.json" ] && python -m json.tool "$O/boot.log" >/dev/null 2>&1; then
  cp "$O/boot.log" "$O/boot.json"
fi
cd "$RUN"
# 将与引导、网卡、容量判断相关的脚本位置单独列出。
cd "$W/rootfs"
{
for f in lib/systemd/system/{lighttpd,upgradefw,ipstack,gpiomanager,prepdevice,galileo-sketch-reset}.service; do
 printf '\n--- /%s ---\n' "$f"; cat "$f"
done
printf '\n--- /etc/custscripts/firmup_mon.sh, 13-17 ---\n'
nl -ba etc/custscripts/firmup_mon.sh | sed -n '13,17p'
printf '\n--- /etc/custscripts/ethernet_config.sh, interface selection ---\n'
grep -nE '^(BRIDGE_INTFACE|ETHER_WAN_INTERFACE|ETHER_LAN_INTERFACE)|echo "Name=eth|echo "Name=\$\{ETHER_LAN_INTERFACE\}|echo "Bridge=' etc/custscripts/ethernet_config.sh
printf '\n--- /usr/sbin/mobile.sh, last two lines ---\n'
tail -2 usr/sbin/mobile.sh
printf '\n--- /etc/init.d/xl2tpd, start ---\n'
grep -n 'start-stop-daemon --start' etc/init.d/xl2tpd
} > "$O/boot-context.txt"
cd "$RUN"

# 3. 取出原内核的 IKCONFIG。
cd "$W/pkg"
python - <<'PY' > "$O/kernel.config"
from pathlib import Path
import lzma,struct,zlib
b=Path('bzImage').read_bytes()
offset,size=struct.unpack_from('<II',b,0x248)
off=512*(b[0x1f1]+1)+offset
kern=lzma.LZMADecompressor().decompress(b[off:off+size])
print(zlib.decompress(kern.split(b'IKCFG_ST')[1],31).decode(),end='')
PY
cd "$RUN"
qemu-system-i386 --version > "$O/qemu.version"

# 辅助函数。临时采集单元在来宾 /run 中运行，宿主机只访问本次 QEMU 的回环转发端口。
make_observed_ramdisk() {
cd "$W"
mkdir -p overlay
cd overlay
gzip -dc "$W/pkg/core-image-minimal-initramfs-quark.cpio.gz" | cpio -i --to-stdout init > "$W/init.original" 2> "$O/cpio.log"
cp "$O"/b1507-observe.{sh,service} .
python - "$O/insert-init.txt" <<'PY'
from pathlib import Path
import sys
src=Path('../init.original').read_text()
anchor='    mount -n --move /proc '
assert src.count(anchor)==1
Path('init-lab').write_text(src.replace(anchor,Path(sys.argv[1]).read_text()+anchor))
PY
chmod 755 init-lab
chmod 644 b1507-observe.sh b1507-observe.service
diff -u --label init --label init-lab "$W/init.original" init-lab > "$O/init.diff" || test $? = 1
{ gzip -dc "$W/pkg/core-image-minimal-initramfs-quark.cpio.gz"
  printf '%s\n' init-lab b1507-observe.sh b1507-observe.service | cpio -o -H newc --owner=0:0 2>> "$O/cpio.log"
} | gzip -1n > "$W/observed.cpio.gz"
cd "$RUN"

}
observe_guest() {
cd "$RUN"
# Only this child runs the VM. Bound its lifetime even if the SSH link closes.
disk=$1
: > "$O/console.log"
date -u +%FT%TZ > "$O/start.utc"
timeout --kill-after=8 190 qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 512 -smp 1 -no-reboot -display none -monitor none \
 -pidfile "$W/vm.pid" -serial "file:$O/ttyS0.log" -serial "file:$O/console.log" \
 -kernel "$W/pkg/bzImage" -initrd "$W/observed.cpio.gz" \
 -append "root=/dev/ram0 rdinit=/init-lab console=tty0 systemd.log_target=kmsg systemd.log_level=info earlyprintk=serial,ttyS1,115200,keep loglevel=8 panic=5 rw LABEL=boot rootimage=image-lspeed-quark.ext3 net.ifnames=0 biosdevname=0" \
 -drive if=none,id=card,file="$disk",format=raw -device sdhci-pci -device sd-card,drive=card \
 -usb -netdev user,id=lab,restrict=on,net=192.168.10.0/24,hostfwd=tcp:127.0.0.1:18057-192.168.10.250:80 -device usb-net,netdev=lab \
 > "$O/qemu.log" 2>&1 &
runner=$!
stop_one_vm() {
  if kill -0 "$runner" 2>/dev/null; then kill -TERM "$runner" 2>/dev/null || true; fi
  wait "$runner" 2>/dev/null || true
}
trap 'stop_one_vm; cleanup' EXIT
trap 'exit 130' INT TERM HUP
while kill -0 "$runner" 2>/dev/null; do
  if grep -aq 'B1507: probe window open' "$O/console.log"; then
    ss -ltnp 'sport = :18057' > "$O/host-ss.txt"
    if grep -q "pid=$(cat "$W/vm.pid")," "$O/host-ss.txt"; then
      date -u +%FT%TZ > "$O/probe.utc"
      curl_rc=0
      curl -q --noproxy '*' -sS -v --http1.1 --raw --connect-timeout 3 --max-time 10 \
        -H 'Host: 192.168.10.250' -H 'Connection: close' -i 'http://127.0.0.1:18057/' > "$O/probes.txt" 2> "$O/curl.log" || curl_rc=$?
      echo "$curl_rc" > "$O/curl.exit"
    fi
    break
  fi
  sleep 1
done
qrc=0
wait "$runner" || qrc=$?
trap - INT TERM HUP
trap cleanup EXIT
echo "$qrc" > "$O/qemu.exit"
date -u +%FT%TZ > "$O/end.utc"
ss -ltnp 'sport = :18057' > "$O/host-ss-after.txt"

}
if [[ ${1:-} == --all ]]; then
mkdir "$W/card"
cp "$W/pkg/image-lspeed-quark.ext3" "$W/card/"
truncate -s 512M "$W/sd.img"
mkfs.ext3 -q -F -b 4096 -I 128 -L boot -d "$W/card" "$W/sd.img" > "$O/mkfs.log" 2>&1

# 4a. ttyS1 初试。
cd "$RUN"
timeout -k 5 45 qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 512 -smp 1 -no-reboot -display none -monitor none -serial "file:$O/stock.ttyS0.log" -serial "file:$O/stock.console.log" \
 -kernel "$W/pkg/bzImage" -initrd "$W/pkg/core-image-minimal-initramfs-quark.cpio.gz" \
 -append "root=/dev/ram0 console=ttyS1,115200n8 earlyprintk=serial,ttyS1,115200,keep loglevel=8 panic=5 rw LABEL=boot rootimage=image-lspeed-quark.ext3 net.ifnames=0 biosdevname=0" \
 -drive if=none,id=card,file="$W/sd.img",format=raw -device sdhci-pci -device sd-card,drive=card \
 -usb -netdev user,id=lab,restrict=on,net=192.168.10.0/24,hostfwd=tcp:127.0.0.1:18057-192.168.10.250:80 -device usb-net,netdev=lab \
 > "$O/stock.qemu.log" 2>&1 || echo "$?" > "$O/stock.exit"

# 4b. tty0，固件自带 initramfs，40 秒观察上限。
rm -f "$W/sd.img"
truncate -s 512M "$W/sd.img"
mkfs.ext3 -q -F -b 4096 -I 128 -L boot -d "$W/card" "$W/sd.img" >> "$O/mkfs.log" 2>&1

cd "$RUN"
timeout -k 5 40 qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 512 -smp 1 -no-reboot -display none -monitor none -serial "file:$O/tty0.ttyS0.log" -serial "file:$O/tty0.console.log" \
 -kernel "$W/pkg/bzImage" -initrd "$W/pkg/core-image-minimal-initramfs-quark.cpio.gz" \
 -append "root=/dev/ram0 console=tty0 systemd.log_target=kmsg systemd.log_level=info earlyprintk=serial,ttyS1,115200,keep loglevel=8 panic=5 rw LABEL=boot rootimage=image-lspeed-quark.ext3 net.ifnames=0 biosdevname=0" \
 -drive if=none,id=card,file="$W/sd.img",format=raw -device sdhci-pci -device sd-card,drive=card \
 -usb -netdev user,id=lab,restrict=on,net=192.168.10.0/24,hostfwd=tcp:127.0.0.1:18057-192.168.10.250:80 -device usb-net,netdev=lab \
 > "$O/tty0.qemu.log" 2>&1 || echo "$?" > "$O/tty0.exit"

# 4c. 512 MiB 整盘 ext3，带临时采集服务。
make_observed_ramdisk
rm -f "$W/sd.img"
truncate -s 512M "$W/sd.img"
mkfs.ext3 -q -F -b 4096 -I 128 -L boot -d "$W/card" "$W/sd.img" >> "$O/mkfs.log" 2>&1

sha256sum "$W"/{pkg,card}/image-lspeed-quark.ext3 > "$O/root-image.sha256"
observe_guest "$W/sd.img"
mkdir -p "$W/report"
debugfs -R "rdump /observed $W/report" "$W/sd.img" > "$O/collect.log" 2>&1
if [ -d "$W/report/observed" ]; then
  cp "$W/report/observed/"* "$O/"
fi

fi
# 4d. 2 GiB 分区卡。脚本保留完整原始 ZIP 目录布局，由 QEMU 直接加载内核。
mkdir -p "$O/fat32"
cp "$O"/{b1507-observe.service,insert-init.txt} "$O/fat32/"
O=$O/fat32

cp "$SRC"/fat32/{b1507-observe.sh,make_sd.py} "$O/"
python "$O/make_sd.py" "$W/pkg" "$W/sd-fat.img" > "$O/media.log"
partx -s "$W/sd-fat.img" >> "$O/media.log"
7z l "$W/sd-fat.img" >> "$O/media.log"

sha256sum "$W/pkg/image-lspeed-quark.ext3" > "$O/root-image.sha256"
7z x -so "$W/sd-fat.img" image-lspeed-quark.ext3 | sha256sum >> "$O/root-image.sha256"
test "$(cut -d' ' -f1 "$O/root-image.sha256" | sort -u | wc -l)" -eq 1

make_observed_ramdisk
observe_guest "$W/sd-fat.img"
mkdir -p "$W/report-fat"
7z x -y "-o$W/report-fat" "$W/sd-fat.img" 'observed/*' > "$O/collect.log" 2>&1
cp "$W/report-fat/observed/"* "$O/"

cat "$TOP/boot.log" "$O/qemu.exit"
if [ -s "$O/probes.txt" ]; then head -n 1 "$O/probes.txt"; else echo "No HTTP response" >&2; exit 1; fi
cat "$O/netstat-p.txt"
python "$SRC/verify_run.py" "$TOP" > "$TOP/result.json"
# EXIT trap 核对本次进程、清理 _work、验算样本。
