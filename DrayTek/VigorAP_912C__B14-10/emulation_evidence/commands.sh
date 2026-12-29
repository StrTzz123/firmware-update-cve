#!/usr/bin/env bash
# 在 Tsinghua 上运行 bash ~/lab_runs/B14-10/out/commands.sh
set -eu -o pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B14-10
test ! -e _work && test ! -L _work || { echo "Existing _work, stopping" >&2; exit 1; }
mkdir -m 700 _work
umask 077
export BASE="$PWD" W="$PWD/_work" OUT="$PWD/out" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" GOCACHE="$W/cache/go" GOTELEMETRY=off GOTMPDIR="$W/tmp" GOMODCACHE="$W/cache/mod" 
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$OUT"
export LANG=C LC_ALL=C GOMAXPROCS=4 GOFLAGS=-mod=readonly
export SRC="$BASE/out"
# 保留本次记录。复跑过程中的记录输出到新的子目录。
OUT=$(mktemp -d "$SRC/replay-XXXXXXXX")
export OUT
echo "Replay log directory $OUT"
cleanup() {
    cd "$BASE"
    if pgrep -a qemu-system | grep -F -- "$W/" > "$OUT/qemu-after.txt"; then
        cat "$OUT/qemu-after.txt" >&2
        echo "Guest still present, keeping its working files" >&2
        exit 1
    fi
    echo "pgrep -a qemu-system | grep -F '$W/' returned no matches" > "$OUT/qemu-after.txt"
    rm -rf -- "$BASE/_work"
}
trap cleanup EXIT
sha256sum -c "$SRC/sample.sha256"
if pgrep -a qemu-system | grep -F -- "$W/"; then exit 1; fi
sha256sum sample.fw > "$OUT/sample.sha256"
unzip -p sample.fw ap912c_g1765_1415.all > _work/image.all
unsquashfs -processors 3 -no-progress -offset 1507328 -d _work/rootfs _work/image.all >"$OUT/unpack.log" 2>&1
(
    sha256sum sample.fw emu_boot_probe.py _work/image.all
    file sample.fw _work/image.all
    unzip -l sample.fw
    binwalk _work/image.all
    unsquashfs -s -offset 1507328 _work/image.all
    cd _work/rootfs
    ls -l sbin/init
    for elf in bin/busybox bin/goahead bin/nvram_daemon bin/ralink_init bin/dray_fwup; do
        file "$elf"
        readelf -h "$elf"
        readelf -d "$elf" | grep NEEDED || true
    done
    printf '\n# rootfs (modes, byte counts, paths, link targets)\n'
    find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
) > "$OUT/layout.txt" 2>&1
(
    set -o pipefail
    for f in _work/rootfs/bin/{busybox,goahead,nvram_daemon,ralink_init,dray_fwup}; do
        unsquashfs -processors 2 -cat -offset 1507328 _work/image.all "${f#_work/rootfs/}" | cmp - "$f"
        echo "$f verified with unsquashfs -cat / cmp"
        sha256sum "$f"
    done
) > "$OUT/verify.txt" 2>&1
(
    date -u
    qemu-system-mips --version
    clang --version
    ~/.conda/envs/iotverify/bin/python --version
    curl --version
    K="$HOME/datasets/kernels/mipseb"
    sha256sum "$K"/vmlinux-4.19.0-21-4kc-malta "$K"/modules/{mii,pcnet32}.ko
    cd "$W/rootfs"
    grep -nE '^(WebInit|HostName|lan_ipaddr|lan_netmask|HTTP_ServerPort|HTTPS_ServerPort)=' etc_ro/Wireless/RT2860AP/RT2860_default_vlan
    cat etc/inittab
    ls -l etc/rc.d/S99drayRC
    grep -nE 'ralink_init show|Could not open mtd|nvram_daemon&|goahead&|^\s*telnetd$' etc/init.d/drayRC
) > "$OUT/environment.txt" 2>&1

# Original invocation wrote directly to $BASE/out. On replay $OUT is a fresh subdirectory.
(
    cd ~/IotAgentQemu
    ~/.conda/envs/iotverify/bin/python ~/lab_runs/B14-10/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1
) && status=0 || status=$?
echo "$status" > "$OUT/boot.exit"
if pgrep -a qemu-system | grep -F -- "$W/"; then echo 'QEMU still running' >&2; exit 1; fi

python "$SRC/run_vm.py" plain
clang --target=mips-linux-gnu -mabi=32 -march=mips32r2 -msoft-float -fuse-ld=lld -ffreestanding -shared -fPIC -nostdlib -O2 -Wl,--hash-style=sysv -Wl,-soname,b14-mtd.so -Wall -Wextra -o "$W/b14-mtd.so" "$SRC/mtd.c"
python "$SRC/run_vm.py" config
python "$SRC/run_vm.py" lan
python "$SRC/run_vm.py" ui
python "$SRC/collect.py" lan || echo "No complete lan netstat table" >&2
python "$SRC/collect.py" ui
sha256sum -c "$SRC/sample.sha256" > "$OUT/sample-check.txt"
