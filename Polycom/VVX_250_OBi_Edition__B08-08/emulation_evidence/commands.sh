#!/usr/bin/env bash
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-08/out/commands.sh'
# 本文件与同目录的辅助脚本共同复现。只能用于同一 SHA-256 的样本。
set -euo pipefail
cd "$HOME/lab_runs/B08-08"
source out/prepare.sh
source out/native.sh
source out/virt.sh

no_vm() {
    if pgrep -a qemu-system | grep -E -e ' -name B08-08-(native|virt) ' -e "$BASE/_work/"; then
        echo 'A B08-08 instance is still active.' >&2
        return 1
    fi
}
framebuffer() {
    no_vm
    "${iso[@]}" --bind "$W/tmp" /tmp --setenv HOME "$W" -- python "$BASE/out/addfb.py" "$1" >>"$O/framebuffer.log" 2>&1
}
details() {
    {
        echo '=== 追加信息，应用和升级程序 ==='
        for prog in usr/bin/polyupdater usr/local/root/obi/obid usr/local/bin/os2app; do
            file "$R/$prog"
            readelf -h "$R/$prog"
        done
        echo '=== CPIO 设备节点数 ==='
        wc -l < "$W/device-nodes"
        echo '=== 固件启动入口 ==='
        (cd "$R"
         grep -nHE 'sysinit|S\*|/usr/bin/polylauncher|launchapp|S90spipguicore|^cd /usr/local/root/obi|^\./obi\.sh|^\./obiapp|^\./obid|os2app listen' \
            etc/inittab etc/init.d/rcS etc/rcS.d/S45polyLauncher etc/rcS.d/launchapp \
            usr/local/etc/init.d/rcS usr/local/etc/rcS.d/S90spipguicore usr/local/root/obi/obi.sh)
        echo '=== QEMU 内核和模块 ==='
        sha256sum "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp" "$HOME"/datasets/kernels/arm_virt/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko
        echo '=== 仿真输入文件 ==='
        sha256sum emu_boot_probe.py "$W"/{initramfs.bin,app.ubifs,merged.cpio} "$R/usr/local/root/obi/obiapp"
    } >>"$O/layout.txt"
}
finish() {
    local rc=$?
    cd "$BASE"
    pgrep -a qemu-system >"$O/pgrep.after" || :
    if ! no_vm; then
        echo 'Check the B08-08 process before cleaning up.' >&2
        return 1
    fi
    sha256sum sample.fw >"$O/sample.after"
    cmp "$O/sample.before" "$O/sample.after" || rc=1
    rm -rf -- "$BASE/_work"
    {
        printf 'end=%s\n' "$(date -Is)"
        printf 'own_qemu_remaining=0\n'
        if [[ ! -e "$BASE/_work" ]]; then echo 'work_removed=yes'; else rc=1; fi
        sha256sum -c "$O/sample.before"
    } >>"$O/run.status"
    return "$rc"
}

replay() {
    no_vm
    mkdir "$W"     # 不接管已有工作目录
    O=$(mktemp -d "$BASE/out/replay.XXXXXXXX")
    export O
    echo "Results in $O"
    trap finish EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM HUP
    prepare >"$O/extract.log" 2>&1
    no_vm
    native
    virt baseline "$O/baseline"
    virt application "$O/application"
    framebuffer extended
    virt extended "$O/extended"
    framebuffer display
    virt display "$O/display"
    virt full "$O/full"
    details
    python "$BASE/out/summarize.py" "$O"
}
if [[ "$0" == "$BASH_SOURCE" ]]; then
    replay
fi
