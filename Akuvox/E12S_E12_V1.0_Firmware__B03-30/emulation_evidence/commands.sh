#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-30/out/commands.sh'
# Default replay saves separately. The original session executed stages sequentially.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B03-30
export BASE=$PWD W=$PWD/_work S=$PWD/out
umask 077
export LC_ALL=C.UTF-8 TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 GOCACHE=$W/cache/go-build GOPATH=$W/gopath
export GOMAXPROCS=4 GOTOOLCHAIN=local GOENV=off GOTELEMETRY=off
export KERNEL=$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta
export MODULES=$HOME/datasets/kernels/malta_419_modules
export PY=$HOME/.conda/envs/iotverify/bin/python
export O=$S
isolate() {
    bwrap --die-with-parent --ro-bind / / --bind "$BASE" "$BASE" --dev /dev --proc /proc --unshare-net -- "$@"
}
prepare() {
    mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
    sha256sum -c "$S/original.sha256"
    7z x -o_work/pkg sample.fw >"$O/unpack.log" 2>&1
    binwalk _work/pkg/*/*.rom >"$O/binwalk.txt" 2>&1
    for spec in rootfs:2506868 part5:4444276; do
        n=${spec%:*}
        unsquashfs -no-progress -processors 4 -d _work/"$n" -offset "${spec#*:}" _work/pkg/*/*.rom >"$O/$n.unpack.log" 2>&1
    done
}
layout() {
    {
        date -u
        sha256sum sample.fw emu_boot_probe.py _work/pkg/*/*.rom
        file sample.fw _work/pkg/*/*.rom
        7z l sample.fw
        cat "$O/binwalk.txt"
        for spec in rootfs:2506868 part5:4444276; do
            n=${spec%:*}
            echo "=== $n ==="
            unsquashfs -s -offset "${spec#*:}" _work/pkg/*/*.rom
            (cd _work/"$n"; find . -printf '%M %10s %p %l\n' | LC_ALL=C sort -k3)
        done
        echo '=== rootfs/ is / and part5/ is /app (see /etc/init.d/rcS) ==='
        (cd _work; for f in rootfs/bin/busybox part5/bin/{lighttpd,fcgiserver.fcgi,api.fcgi,onvif.fcgi,cfgd_server,pmonitor,phone,vaMain,upgrader,upgradetool}; do
            file "$f"
            readelf -h "$f"
            readelf -A "$f" | head -n 12 || true
        done)
        (cd _work; find rootfs part5 -type f -exec file {} + | grep ': .*ELF' | LC_ALL=C sort)
        sha256sum _work/part5/resources/www/htdocs/index.html
        qemu-system-mipsel --version
        file "$KERNEL" "$MODULES"/{mii,pcnet32}.ko
        sha256sum "$KERNEL" "$MODULES"/{mii,pcnet32}.ko
    } >"$O/layout.txt" 2>&1
    test -d _work/rootfs/app && test ! -L _work/rootfs/app
    cp -a _work/part5/. _work/rootfs/app/
}
probe() {
    export IOT_QEMU_MIPSEL="$S/qemu-system-mipsel"
    local rc=0
    (cd ~/IotAgentQemu
     isolate "$PY" "$BASE/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json"
    ) >"$O/boot.log" 2>&1 || rc=$?
    echo "$rc" >"$O/boot.exit"
    unset IOT_QEMU_MIPSEL
}
build() {
    "$PY" "$S/build.py" >"$O/build.txt"
    readelf -h -l "$W/vendor.elf" >>"$O/build.txt"
    qemu-system-mipsel -machine help >>"$O/build.txt"
}
vendor() {
    local rc=0
    isolate timeout -k 3 15 /usr/bin/qemu-system-mipsel -name B03-30-original -M malta -cpu 24Kf -m 256 -nodefaults -no-reboot -display none -monitor none \
       -serial "file:$O/vendor-console.log" -serial "file:$O/vendor-diag.log" \
       -kernel "$W/vendor.elf" -initrd "$W/guest.cpio" -append 'console=ttyS0,115200 rdinit=/lab/start panic=-1' \
       -nic none -pidfile "$W/vendor.pid" >"$O/vendor-qemu.log" 2>&1 || rc=$?
    echo "$rc" >"$O/vendor.exit"
}
malta() {
    isolate "$PY" "$S/run.py" "$1"
}
evidence() {
    (
        cd "$W/rootfs"
        grep -nE '^([:]|console)' etc/inittab
        grep -nE 'mtdblock|/app/scripts/init|mount --bind' etc/init.d/rcS
        grep -nE '^/app/scripts/app' app/scripts/init.sh
        grep -nE 'tools[.]sh|pmonitor[.]sh|drivers[.]sh' app/scripts/app.sh
        grep -n 'cp -f /app/config/web/group' app/scripts/tools.sh
        for g in etc/group app/config/web/group; do
            echo "$g"
            awk -F: '{print "group=" $1,"gid=" $3}' "$g"
        done
        grep -nE '^(server[.](groupname|port|document-root)|var[.]server_root)|^[[:space:]]*[$]SERVER.*443' app/config/web/lighttpd.conf
        grep -nE '(fastcgi.server = |^  "/|"bin-path"|"port"|"host")' app/config/web/conf.d/fastcgi.conf |grep -v ':#'
        grep -nF 'fcgi/do?id=1' app/resources/www/htdocs/index.html
        ls -l usr/sbin/httpd sbin/init
    ) >"$O/startup-evidence.txt"
}
promote() {
    cp -a "$O/ro/." "$O/"
    "$PY" "$S/check.py" | tee "$O/verification.txt"
}
assert_stopped() {
    local lines rc=0
    lines=$(pgrep -a qemu-system) || rc=$?
    if ((rc>1)); then return "$rc"; fi
    awk -v s="$BASE/" '
      index($0,s){ print $1,$2,"uses this run directory"; n++ }
      END { print "matching QEMU processes:",n+0; exit(n>0) }' <<<"$lines"
}
cleanup_run() {
    local status=$?
    trap - EXIT
    if ! assert_stopped >>"$O/cleanup.txt"; then
        echo 'A QEMU still references this workspace. Keeping _work for inspection.' >&2
        exit 1
    fi
    if [[ "$W" == "$BASE/_work" && -d "$W" && ! -L "$W" ]]; then
        rm -rf -- "$W"
    fi
    test ! -e "$W" && echo '_work absent' >>"$O/cleanup.txt"
    (cd "$BASE"; sha256sum -c "$S/original.sha256") >>"$O/cleanup.txt"
    date -u >>"$O/cleanup.txt"
    exit "$status"
}
main() {
    case "${1:---all}" in --all|--web) ;; *) echo 'Usage: commands.sh [--all|--web]' >&2; exit 2;; esac
    assert_stopped
    O=$(mktemp -d "$S/replay-XXXXXXXX")
    export O
    echo "Log directory $O"
    mkdir "$W"
    trap cleanup_run EXIT
    trap 'exit 130' INT TERM HUP
    prepare
    layout
    evidence
    if [[ ${1:---all} == --all ]]; then
        probe
        assert_stopped
        mkdir -p "$O/stock"
        "$PY" "$S/build-stock.py" >"$O/stock/build.txt"
        readelf -h -l "$W/vendor.elf" >>"$O/stock/build.txt"
        qemu-system-mipsel -machine help >>"$O/stock/build.txt"
        vendor
        assert_stopped
        malta stock
        assert_stopped
    fi
    build
    malta ro
    assert_stopped
    promote
}
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then main "$@"; fi
