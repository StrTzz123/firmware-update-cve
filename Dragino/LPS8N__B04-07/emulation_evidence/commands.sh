#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B04-07/out/commands.sh'
# 默认复现探针和最终方案。--all 还会按顺序复现三次中间实验。
# 初次执行时 LAB=$HOME/lab_runs/B04-07。复跑用新目录，保留原始记录。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B04-07
base=$PWD
mode=${1:---final}
[[ "$mode" == --final || "$mode" == --all ]] || { echo 'usage: commands.sh [--final|--all]' >&2; exit 2; }
umask 022
mkdir "$base/_work" || { echo 'Existing _work directory, stopping without changing it.' >&2; exit 1; }
export LAB="$base/_work" PYTHONDONTWRITEBYTECODE=1
results=$(mktemp -d "$base/out/replay-XXXXXXXX")
echo "Logs: $results"
check_stopped() {
    local listing
    listing=$(pgrep -a qemu-system || :)
    if grep -Fq -- "$base/_work/" <<<"$listing"; then
        echo "QEMU still using this workspace." >&2
        return 1
    fi
}
finish() {
    local code=$?
    cd "$base"
    {
        date -Is
        (pgrep -a qemu-system || :) | awk '{sub(/^.*\//,"",$2); print $1,$2}'
        if check_stopped; then
            echo 'No project QEMU process remains.'
            rm -rf -- "$base/_work"
        else
            code=1
        fi
        sha256sum -c out/sample.sha256 || code=1
        [[ ! -e "$base/_work" ]] && echo '_work removed.'
    } > "$results/cleanup.txt"
    exit "$code"
}
trap finish EXIT
check_stopped
cd "$LAB"
ln -s "$base/sample.fw" sample.fw
ln -s "$base/emu_boot_probe.py" emu_boot_probe.py
ln -s "$results" out
cp "$base"/out/{sample.sha256,probe-qemu.sh,check_layout.py,evidence.sh,malta-modules.sh,choose_modules.py,start,observe,rc-var,rc-end,initramfs.py,run_vm.py,summarize.py} out/
export TMPDIR=$LAB/_work/tmp XDG_CACHE_HOME=$LAB/_work/cache
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" out
if [[ -f out/sample.sha256 ]]; then sha256sum -c out/sample.sha256; else sha256sum sample.fw >out/sample.sha256; fi
offset=$(python -c 'from pathlib import Path; d=Path("sample.fw").read_bytes(); assert d.count(b"hsqs")==1; print(d.index(b"hsqs"))')
unsquashfs -s -o "$offset" sample.fw > out/squashfs.txt 2>out/squashfs.stderr
unsquashfs -no-progress -processors 2 -o "$offset" -d _work/rootfs sample.fw > out/extract.log 2>&1 || { rc=$?; [[ "$rc" == 2 ]] && grep -q "could not create character device .*dev/console" out/extract.log || exit "$rc"; }
unsquashfs -lln -o "$offset" sample.fw >out/squashfs-list.txt
{
  date -Is
  sha256sum sample.fw
  file sample.fw
  printf 'SquashFS at %d (0x%x)\n' "$offset" "$offset"
  cat out/squashfs.txt out/squashfs.stderr out/extract.log
  cat _work/rootfs/etc/openwrt_release
  ( cd _work/rootfs
    for f in bin/busybox sbin/init sbin/procd sbin/ubusd sbin/netifd sbin/rpcd usr/sbin/uhttpd usr/sbin/dropbear usr/sbin/dnsmasq sbin/upgraded sbin/sysupgrade lib/libc.so; do
      file "$f"; if [[ "$f" != sbin/sysupgrade ]]; then readelf -h "$f"; fi
    done )
  echo '=== Original SquashFS file list (including /dev/console) ==='
  cat out/squashfs-list.txt
  echo '=== Extracted files and symbolic links ==='
  ( cd _work/rootfs; find . -printf '%y %p %l\n' | LC_ALL=C sort )
} > out/layout.txt
python out/check_layout.py | tee out/check_layout.txt
bash out/evidence.sh
grep -E '(up_enable|down_enable)' _work/rootfs/etc/config/http_iot >out/iot-switches.txt || :
# 首轮和复跑均先调用原始工具。它可能在创建 JSON 之前报错。
export IOT_QEMU_MIPSEB=$LAB/out/probe-qemu.sh
export GOCACHE=$LAB/_work/cache/go-build GOTMPDIR=$TMPDIR GOTELEMETRY=off
export XDG_CONFIG_HOME=$LAB/_work/config XDG_RUNTIME_DIR=$LAB/_work/run 
mkdir -pm 700 "$XDG_RUNTIME_DIR"
( pgrep -a qemu-system || : ) | awk '{sub(/^.*\//,"",$2); print $1,$2}' >out/qemu-before.txt
rc=0
(
 cd ~/IotAgentQemu || exit 1
 ~/.conda/envs/iotverify/bin/python ~/lab_runs/B04-07/emu_boot_probe.py --rootfs "$LAB/_work/rootfs" --probe "GET /" --json "$LAB/out/boot.json" > "$LAB/out/boot.log" 2>&1
) || rc=$?
echo "$rc" >out/boot.exit
if [[ -f out/boot.json ]]; then mv out/boot.json out/probe-original.json; fi
check_stopped
# 下面的工具将 vmlinux 和 initramfs 引导到 /sbin/init。run_vm.py 保存实际参数和 curl 原文，
# 并在 finally 中停止、回收本轮启动的进程。每次启动前后都检查本项目进程。
run_variant() {
    local name=$1 item
    check_stopped
    mkdir -p "$LAB/out/$name" "$LAB/$name"
    for item in start observe rc-var rc-end choose_modules.py initramfs.py run_vm.py; do
        if [[ -f "$base/out/$name/$item" ]]; then cp "$base/out/$name/$item" "$LAB/out/$name/"; fi
    done
    (
        cd "$LAB/$name"
        ln -s "$LAB/_work" _work
        ln -s "$LAB/out/$name" out
        if [[ -f out/choose_modules.py ]]; then python out/choose_modules.py; fi
        python out/initramfs.py
    )
    python -u "out/$name/run_vm.py" "$name"
    check_stopped
}
if [[ "$mode" == --all ]]; then run_variant 01-original; fi
bash out/malta-modules.sh >out/malta-modules.log 2>&1
grep -E '^CONFIG_(BRIDGE|STP|LLC|VLAN_8021Q|NETFILTER|MIPS_MALTA|PCNET32)=' _work/malta/boot/config-* >out/malta-config.txt
if [[ "$mode" == --all ]]; then
    run_variant 02-bridge
    run_variant 03-full
fi
python out/choose_modules.py
python out/initramfs.py
check_stopped
python -u out/run_vm.py 04-final
check_stopped
python out/summarize.py 04-final
