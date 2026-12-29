#!/usr/bin/env bash
# 从本机调用  ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-09/out/commands.sh'
# --prepare-only 只校验、解包、重建 initramfs，不启动 VM。
# 第一次采集目录是 out/。复跑在 out/replay.* 下单独记录，保留本次结果。
set -euo pipefail
umask 077
ulimit -c 0
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B10-09
mode=${1:-full}
case "$mode" in full|--prepare-only) ;; *) echo 'usage: commands.sh [--prepare-only]' >&2; exit 2;; esac
B=$PWD
W=$B/_work
src=$B/out
sha256sum -c "$src/sample.sha256"
mkdir "$W" || { echo "Existing _work, refusing to merge or remove it" >&2; exit 1; }
export TMPDIR=$W PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$W/.cache
O=$(mktemp -d "$src/replay.XXXXXXXX")
echo "Replay output $O"
cleanup() {
  local code=$?
  trap - EXIT
  cd "$B"
  pgrep -a qemu-system >"$O/pgrep.after.txt" || :
  if grep -F 'B10-09-' "$O/pgrep.after.txt"; then
    echo 'B10-09 VM still active, retaining its workspace' >&2
    exit 1
  fi
  rm -rf -- "$W"
  sha256sum -c "$src/sample.sha256" >"$O/sample.check" || code=1
  exit "$code"
}
trap cleanup EXIT
cp "$src"/{unpack.py,initrd.py,early.sh,observe.sh,native.py,virt.py,zimage.py,sample.sha256} "$O/"
pgrep -a qemu-system >"$O/pgrep.before.txt" || :
qemu-system-arm -machine help >"$O/arm-machines.txt"
# 阅读本次探测工具的入口、提前返回条件和关闭逻辑。
cat emu_boot_probe.py
{ file sample.fw; cat "$O/sample.sha256"; 7z l sample.fw; } >"$O/layout.txt"
7z x -o_work sample.fw >"$O/extract.log" 2>&1
{ file _work/digicap.dav; sha256sum _work/digicap.dav; od -Ax -tx1z -N 512 _work/digicap.dav; binwalk _work/digicap.dav; } >>"$O/layout.txt" 2>&1
# binwalk 找到两个小端 CramFS，偏移和长度仅用于以上 SHA-256 匹配的样本。
for pair in 'part1 108 14995456' 'part2 14996076 14573568'; do
  set -- $pair
  dd if=_work/digicap.dav of=_work/$1.cramfs iflag=skip_bytes,count_bytes skip=$2 count=$3 bs=1M status=none
  7z l "_work/$1.cramfs" >>"$O"/layout.txt
  7z x -o_work/$1 "_work/$1.cramfs" >>"$O"/extract.log 2>&1
  file _work/$1/* | tee -a "$O"/layout.txt
done
for i in 1 2; do
  f=_work/part$i/uImage
  { od -Ax -tx1z -N176 "$f"; binwalk "$f"; } | tee -a "$O"/layout.txt
  for a in _work/part$i/*.tar.lzma; do echo "xz --format=lzma -t $a"; xz --format=lzma -t "$a" || echo "rc=$?"; done >>"$O"/archive-tests.log 2>&1
done
python - <<'PY' | tee -a "$O"/layout.txt
from pathlib import Path
import lzma
for i,offset in [(1,8088),(2,10716)]:
    p=Path('_work/part%d'%i)
    data=(p/'uImage').read_bytes()
    dec=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
    raw=dec.decompress(data[offset:])
    print(p,'kernel len',len(raw),'eof',dec.eof,'first newc',raw.find(b'070701'),'last trailer',raw.rfind(b'TRAILER!!!'))
    (p/'Image').write_bytes(raw)
PY
for i in 1 2; do binwalk _work/part$i/Image >"$O"/Image$i.scan; done
python "$O"/unpack.py >>"$O"/layout.txt
for r in _work/rootfs?; do
  {
  ls -l "$r/init" "$r/sbin/init" "$r/bin/sh"
  for f in "$r"/{bin,sbin,usr/bin,usr/sbin}/*; do
    [ -f "$f" ] && [ ! -L "$f" ] || continue
    file "$f"; readelf -h "$f"; readelf -l "$f" | grep 'interpreter' || :
  done
  } >>"$O"/layout.txt 2>&1
  for f in "$r"/etc/{fstab,inittab,init.d/rcS,rcS.d/S*,profile}; do echo "===== $f"; cat "$f"; done >"$O/${r##*/}-startup.txt"
done
{
  printf '\n## Firmware inputs, actual cpio bounds and member checks\n'
  for n in 1 2; do
    echo "part$n" 
    strings -a _work/part$n/Image | grep -E '^(HI35|hi35|Linux version |console=tty)' || :
    sha256sum _work/part$n.cramfs _work/base$n.cpio _work/part$n/{uImage,sys_app.tar.lzma,webs.tar.lzma,gui_res.tar.lzma,start.sh} 
    file _work/base$n.cpio _work/rootfs$n/lib/ld-uClibc-*.so
    7z l _work/part$n/player.zip || echo "7z rc=$?"
    readelf -A _work/rootfs$n/bin/busybox
    strings -a _work/rootfs$n/bin/busybox | grep -F 'BusyBox v' | head -3 || :
  done
} >>"$O"/layout.txt
{
  date -u
  qemu-system-arm --version
  python --version
  command -v python qemu-system-arm binwalk cpio file readelf 7z curl ss
  file ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp
  sha256sum emu_boot_probe.py ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp ~/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng}.ko
  grep -E '^(CONFIG_(MTD_BLOCK|MTD_RAM|VIRTIO_NET|VIRTIO_MMIO|AEABI|PROC_FS|INITRAMFS_SOURCE)|# CONFIG_CRAMFS)' ~/datasets/kernels/arm_virt/config-6.1.0-50-armmp
} >"$O"/environment.txt

if [ "$mode" = full ]; then
  export GOCACHE=$W/gocache GOTMPDIR=$W GOTOOLCHAIN=local GOTELEMETRY=off
  for n in 1 2; do
    name=boot; if [ "$n" = 2 ]; then name=boot2; fi
    rc=0
    (cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-09/emu_boot_probe.py --rootfs "$W/rootfs$n" --probe "GET /" --json "$O/$name.json" >"$O/$name.log" 2>&1) || rc=$?
    echo "exit=$rc" >"$O/$name.status"
    if [ ! -f "$O/$name.json" ] && python -m json.tool "$O/$name.log" >/dev/null 2>&1; then
      cp "$O/$name.log" "$O/$name.json"
      echo 'JSON copied byte-for-byte from stdout (early return in emu_boot_probe.py)' >>"$O/$name.status"
    fi
    cat "$O/$name.status" "$O/$name.log"
  done
  # 首次试用 -audiodev none,id=noaudio 的配置错误保留在 initial-audio/，此处使用修正后的 -audio none。
  python "$O/native.py"
fi
python "$O/initrd.py"
sha256sum _work/base?.cpio _work/guest?.cpio >"$O/initramfs.sha256"
if [ "$mode" = full ]; then
  # 脚本顺序调用 Popen，每次等待该 PID 退出后再启动下一台。
  python "$O/virt.py" 1
  python "$O/virt.py" 2
  python "$O/zimage.py"
  for f in console.log netstat.txt probes.txt ss-host.txt; do
    if [ -f "$O/virt1/$f" ]; then cp "$O/virt1/$f" "$O/$f"; fi
  done
fi

