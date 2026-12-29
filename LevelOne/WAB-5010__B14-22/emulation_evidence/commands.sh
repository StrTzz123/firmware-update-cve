#!/usr/bin/env bash
# 在本机调用 ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B14-22/out/commands.sh'
# 初次执行的日志保存在 out/，复现时写入 out/replay-*，每轮仅启动一个本任务 VM。
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B14-22"
base=$PWD
src=$base/out
dest=$(mktemp -d "$base/out/replay-XXXXXXXX")
echo "Output $dest"
check_vms() {
    (pgrep -a qemu-system || :) | awk -v d="$base/" 'index($0,d){ print; ++n; next } { print $1, $2, "[unrelated arguments omitted]" } END{ print "B14-22 matches:", n+0; exit(n>0) }'
}
check_vms >"$dest/qemu-before.txt"
mkdir -m 700 "$base/_work" || { echo 'Existing _work preserved; another run may be active.' >&2; exit 1; }
finish_run() {
    cd "$base"
    if check_vms >"$dest/qemu-after.txt"; then
        rm -rf -- "$base/_work"
    else
        echo 'VM still present, preserved its files.' >&2
        exit 1
    fi
    sha256sum sample.fw >"$dest/sha256-after.txt"
    cmp "$dest/sha256-before.txt" "$dest/sha256-after.txt"
    test ! -e "$base/_work"
}
trap finish_run EXIT
sha256sum sample.fw >"$dest/sha256-before.txt"
sha256sum -c "$src/sha256-before.txt"
mkdir -p _work/tmp _work/cache
export TMPDIR="$base/_work/tmp" XDG_CACHE_HOME="$base/_work/cache" PYTHONDONTWRITEBYTECODE=1
export PYTHONNOUSERSITE=1
export XDG_CONFIG_HOME="$base/_work/config" GOCACHE="$base/_work/cache/go-build" GOPATH="$base/_work/go" GOMAXPROCS=3
export GOTELEMETRY=off GOTOOLCHAIN=local
export IOT_QEMU_MIPSEB="$src/qemu-logged.sh" B14_OUT="$dest"
root=$base/_work/rootfs
fw=_work/WAB-5010_MEYS/WAB-5010-V2-Build20200108101353-EN.ubin

unset B14_EXTENDED
sed -n '1,15p' emu_boot_probe.py
unzip -oq sample.fw -d _work
{
  unzip -l sample.fw
  for f in _work/*/*.ubin; do sha256sum "$f"; file "$f"; head -c 144 "$f" | od -tx1z; done
} >"$dest"/archive.txt
# 首次解包沿用 077，单独为客体还原镜像原权限。
unsquashfs -processors 2 -no-progress -d "$root" "$fw" >"$dest/unpack.log" 2>&1
echo "unsquashfs exit=0" >>"$dest/unpack.log"
{
  file sample.fw
  unzip -l sample.fw
  file _work/WAB-5010_MEYS/*.ubin
  echo "Selected: $fw"
  unsquashfs -s "$fw"
  (cd "$root" || exit 1
   ls -l sbin/init bin/sh lib/ld-uClibc.so.0
   for f in bin/busybox bin/systemconf sbin/init sbin/ubusd sbin/netifd usr/sbin/uhttpd usr/sbin/mini_httpd www/cgi-bin/parentcgi; do
     file -L "$f"; readelf -h "$f"
   done
   sha256sum www/index.html
   echo '=== extracted V2 rootfs ==='
   LC_ALL=C find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  )
} >"$dest"/layout.txt 2>&1
{
  echo '=== Additional V2 programs ==='
  for exe in bin/sysevent usr/sbin/macmanage usr/sbin/checkdev_agent; do
    file "$root/$exe"
    readelf -h "$root/$exe"
  done
  echo '=== SquashFS listings with original modes and owners (all images) ==='
  for f in _work/WAB-5010_MEYS/*.ubin; do
    echo "--- $f ---"
    unsquashfs -ll "$f"
  done
} >>"$dest"/layout.txt 2>&1

# 工具在此样本上解析 dhcp.script 时报错。单独保留原始退出码、stdout 和 stderr。
set +e
(
  cd "$HOME/IotAgentQemu" || exit 1
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B14-22/emu_boot_probe.py --rootfs "$root" --probe "GET /" --json "$B14_OUT/boot.json" > "$B14_OUT/boot.log" 2>&1
)
echo "$?" >"$dest"/boot.exit
set -e
check_vms >"$dest/qemu-after-harness.txt"

# 启动标准固件用户空间。--owner=0:0 仅设置归档内的 uid/gid。
(umask 000; unsquashfs -processors 2 -no-progress -d "$base/_work/guest" "$fw") >"$dest"/unpack-guest.log 2>&1
stage="$base/_work/guest"
kernel_dir="$HOME/datasets/kernels/mipseb"
mkdir -p "$stage/b14"
cp "$kernel_dir"/modules/{mii,pcnet32}.ko "$stage/b14/"
install -m 755 "$src"/guest-init.sh "$stage/init"
install -m 755 "$src"/guest-observe.sh "$stage/b14/observe"
install -m 755 "$src"/guest-marker.sh "$stage/etc/rc.d/S99zzz-b14"
(
  cd "$stage" || exit 1
  find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o -H newc --owner=0:0 | gzip -1 >"$base/_work/boot.cpio.gz"
) 2>"$dest"/pack.log
(
    date -Is
    hostname
    qemu-system-mips --version
    curl -V | sed -n '1p'
    python -V
    sha256sum emu_boot_probe.py "$kernel_dir"/vmlinux-4.19.0-21-4kc-malta "$kernel_dir"/modules/{mii,pcnet32}.ko
    file "$kernel_dir"/vmlinux-4.19.0-21-4kc-malta
    cd "$stage" || exit 1
    for f in etc/openwrt_release etc/inittab etc/init.d/rcS etc/config/network etc/mini_httpd.conf; do
        echo "=== $f ==="
        cat "$f"
    done
    echo '=== etc/config/uhttpd (selected) ==='
    grep -E '^[[:space:]]*(list listen_|option home)' etc/config/uhttpd
    echo '=== etc/config/dhcp.script (first two lines) ==='
    head -2 etc/config/dhcp.script
    echo '=== kernel modules ==='
    ls -d lib/modules/*
    echo '=== original startup order ==='
    ls -l etc/rc.d/S* | grep -v 'S99zzz-b14'
) >"$dest"/environment.txt 2>&1

python "$src/malta.py"
check_vms >"$dest/qemu-after-first.txt"
# 第二轮额外提供 /rom/etc，另起观测脚本按次序运行受阻的后续服务。
mkdir -p "$dest"/extended
cp -a "$stage/etc" "$stage/rom/"
install -m 755 "$src"/extended-observe.sh "$stage/b14/observe"
(
  cd "$stage" || exit 1
  find . -print0 | LC_ALL=C sort -z | cpio --null --quiet -o -H newc --owner=0:0 | gzip -1 >"$base/_work/boot.cpio.gz"
) 2>"$dest"/extended/pack.log
check_vms >"$dest/qemu-before-extended.txt"
B14_OUT="$dest/extended" B14_EXTENDED=1 python "$src/malta.py"
check_vms >"$dest/qemu-after-extended.txt"
python "$src/summarize.py"
