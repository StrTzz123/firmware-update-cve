#!/usr/bin/env bash
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B13-19"
umask 022
export PYTHONDONTWRITEBYTECODE=1
export D=$PWD TMPDIR=$PWD/_work/tmp XDG_CACHE_HOME=$PWD/_work/cache XDG_CONFIG_HOME=$PWD/_work/config
export GOCACHE=$XDG_CACHE_HOME/go-build GOTMPDIR=$TMPDIR GOTELEMETRY=off PYTHONPYCACHEPREFIX=$D/_work/pycache
export R=$PWD/_work/rootfs O=$PWD/out H=$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness
export K=$HOME/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta
export MOD=$HOME/datasets/kernels/mipseb/modules

# Only task-owned instances contain this directory in the QEMU argv.
qemu_check() {
    local lines
    lines="$(pgrep -a qemu-system || true)"
    printf "%s\n" "$lines" | awk 'NF {print $1,$2}' > "$O/$1"
    if printf "%s\n" "$lines" | grep -F "$D/_work/"; then
       echo 'Task QEMU still present.' >&2
       return 1
    fi
    return 0
}

cleanup() {
    if qemu_check qemu-final.txt; then
        rm -rf -- "$D/_work"
        test ! -e "$D/_work"
        {
            date -Is
            echo 'pgrep -a qemu-system (only PID and executable for unrelated jobs):'
            cat "$O/qemu-final.txt"
            echo 'No QEMU process referencing this task directory.'
            echo '_work removed'
            sha256sum -c "$O/sample.sha256"
        } > "$O/cleanup.txt"
    else
        echo "Skipped removing a live VM directory" >&2
        return 1
    fi
}

# 在 Tsinghua 运行本脚本。新的记录写入 out/replay-...，保留本次结果。
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B13-19/out/commands.sh'
SRC="$D/out"
if [[ -e "$D/_work" || -L "$D/_work" ]]; then
    echo 'Refusing to overwrite existing _work' >&2
    exit 1
fi
sha256sum -c "$SRC/sample.sha256"
O="$(mktemp -d "$SRC/replay-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
export O
BASE="$O"
echo "Results: $O"
cp "$SRC"/{guest-*.sh,run-vm.py} "$O/"
mkdir "$D/_work"
trap 'O=$BASE; cleanup' EXIT
mkdir -p _work/{tmp,cache,config}

sha256sum sample.fw > "$O"/sample.sha256
binwalk sample.fw > "$O"/binwalk.txt
7z x -o_work sample.fw > "$O"/extract.log 2>&1
binwalk _work/*.ubin > "$O"/binwalk-inner.txt
unsquashfs -processors 2 -no-progress -d "$R" _work/*.ubin >> "$O"/extract.log 2>&1
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python "$D/emu_boot_probe.py" --help > "$O/probe-help.txt" 2>&1)

{
 date -Is
 uname -ms
 sha256sum sample.fw _work/*.ubin emu_boot_probe.py
 file sample.fw _work/*.ubin
 cat "$O"/binwalk.txt "$O"/binwalk-inner.txt
 unsquashfs -s _work/*.ubin
 cat "$O"/extract.log
 echo '=== Guest programs (paths relative to unpacked rootfs) ==='
 (cd "$R"
 for app in sbin/init bin/busybox usr/sbin/{mini_httpd,uhttpd} www/cgi-bin/parentcgi sbin/{ubusd,netifd,uci} usr/sbin/dnsmasq; do
    if [ -f "$app" ]; then
      echo "-- $app --"
      file "$app"; file -L "$app"; readelf -h "$app"
    fi
 done
 echo '=== Inittab and web/network defaults ==='
 cat etc/inittab etc/default/mini_httpd etc/mini_httpd.conf
 grep -E 'listen_http|option home|cgi_prefix' etc/config/uhttpd
 grep -E 'ifname|ipaddr|config interface' etc/config/network
 echo '=== Index ==='; sha256sum www/index.html
 echo '=== Extracted tree (mode, size, path, link target) ==='
 find . -printf '%M\t%s\t%p\t%l\n' | LC_ALL=C sort -k3
 )
} > "$O/layout.txt" 2>&1
{
 date -Is
 qemu-system-mips --version
 file "$K" "$MOD"/{mii,pcnet32}.ko
 sha256sum "$K" "$MOD"/{mii,pcnet32}.ko
 python --version
} > "$O/environment.txt" 2>&1

# 上次尝试附加 --unshare-pid 无法挂载 proc（preflight.log）。成功调用保留 --unshare-net。
# 初次实测参数 --json ~/lab_runs/B13-19/out/boot.json，重放使用 "$O" 避免覆盖。
# The harness and QEMU share a private loopback. Only this lab dir is writable on disk.
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu-before.txt" || :
set +e
(
 cd ~/IotAgentQemu || exit 1
 bwrap --ro-bind / / --bind "$D" "$D" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
   ~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-19/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json"
) > "$O/boot.log" 2>&1
rc=$?
set -e
printf 'exit=%s\n' "$rc" > "$O/boot.status"
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu-after-probe.txt" || :
qemu_check after-first-probe.txt
if grep -qF "UCI package name 'dhcp.script'" "$O/boot.log"; then
# Separate working copy only. Move two shell scripts out of the harness UCI input directory.
cp -a "$R" "$D/_work/retry"
mv "$D"/_work/retry/etc/config/{dhcp.script,dhcpc_quectel.script} "$D/_work/"
# The harness and QEMU share a private loopback. Only this lab dir is writable on disk.
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu-before-retry.txt" || :
set +e
(
 cd ~/IotAgentQemu || exit 1
 bwrap --ro-bind / / --bind "$D" "$D" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
   ~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-19/emu_boot_probe.py --rootfs "$D/_work/retry" --probe "GET /" --json "$O/boot.json"
) > "$O/boot-retry.log" 2>&1
rc=$?
set -e
printf 'exit=%s\n' "$rc" > "$O/boot-retry.status"
pgrep -a qemu-system | awk '{print $1,$2}' > "$O/qemu-after-retry.txt" || :
fi
qemu_check after-tool.txt

# Build a newc archive directly from the unmodified tree, appending extra files only.
mkdir -p "$D/_work/extra/lab" "$D/_work/extra/etc/rc.d"
test ! -e "$R/init" && test ! -e "$R/lab" && test ! -e "$R/etc/rc.d/S99zz-lab" || exit 2
install -m755 "$O/guest-init.sh" "$D/_work/extra/init"
install -m755 "$O/guest-observe.sh" "$D/_work/extra/lab/observe"
install -m755 "$O/guest-last.sh" "$D/_work/extra/etc/rc.d/S99zz-lab"
cp "$MOD"/{mii,pcnet32}.ko "$D/_work/extra/lab/"
(
 cd "$R"
 find . -print0 | LC_ALL=C sort -z | cpio --null --owner=0:0 -o -H newc
 cd "$D/_work/extra"
 printf '%s\0' init lab lab/mii.ko lab/pcnet32.ko lab/observe etc/rc.d/S99zz-lab | cpio --null --owner=0:0 -o -H newc
) 2>"$O/cpio.log" | gzip -1 -n > "$D/_work/initrd.cpio.gz"
sha256sum _work/initrd.cpio.gz >> "$O/cpio.log"

if pgrep -a qemu-system | grep -F "$D/_work/"; then echo 'Existing task VM, abort' >&2; exit 1; fi
bwrap --ro-bind / / --bind "$D" "$D" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
    ~/.conda/envs/iotverify/bin/python -u "$O/run-vm.py" > "$O/run.log" 2>&1

qemu_check after-baseline.txt
export O=$BASE/board
mkdir "$O"
cp "$SRC"/board/{guest-*.sh,run-vm.py} "$O/"
# Build a newc archive directly from the unmodified tree, appending extra files only.
mkdir -p "$D/_work/board-extra/lab" "$D/_work/board-extra/etc/rc.d"
test ! -e "$R/init" && test ! -e "$R/lab" && test ! -e "$R/etc/rc.d/S99zz-lab" || exit 2
install -m755 "$O/guest-init.sh" "$D/_work/board-extra/init"
install -m755 "$O/guest-observe.sh" "$D/_work/board-extra/lab/observe"
install -m755 "$O/guest-last.sh" "$D/_work/board-extra/etc/rc.d/S99zz-lab"
cp "$MOD"/{mii,pcnet32}.ko "$D/_work/board-extra/lab/"
python - <<'PY'
from pathlib import Path
# Populate a throwaway guest file with locally administered MAC addresses.
path = Path("_work/board-extra/lab/board.bin")
data = b"".join(bytes((0x02,0x13,0x19,0x20, (n//254)%256, 1+n%254)) for n in range(10923))
path.write_bytes(data[:65536])
PY
(
 cd "$R"
 find . -print0 | LC_ALL=C sort -z | cpio --null --owner=0:0 -o -H newc
 cd "$D/_work/board-extra"
 printf '%s\0' init lab lab/mii.ko lab/pcnet32.ko lab/observe lab/board.bin etc/rc.d/S99zz-lab | cpio --null --owner=0:0 -o -H newc
) 2>"$O/cpio.log" | gzip -1 -n > "$D/_work/initrd.cpio.gz"
sha256sum _work/initrd.cpio.gz >> "$O/cpio.log"
if pgrep -a qemu-system | grep -F "$D/_work/"; then echo 'Existing task VM, abort' >&2; exit 1; fi
bwrap --ro-bind / / --bind "$D" "$D" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
    ~/.conda/envs/iotverify/bin/python -u "$O/run-vm.py" > "$O/run.log" 2>&1
qemu_check after-board.txt
export O=$BASE

export O=$BASE/full
mkdir "$O"
cp "$SRC"/full/{guest-*.sh,run-vm.py} "$O/"
# Build a newc archive directly from the unmodified tree, appending extra files only.
mkdir -p "$D/_work/full-extra/lab" "$D/_work/full-extra/etc/rc.d"
test ! -e "$R/init" && test ! -e "$R/lab" && test ! -e "$R/etc/rc.d/S99zz-lab" || exit 2
install -m755 "$O/guest-init.sh" "$D/_work/full-extra/init"
install -m755 "$O/guest-observe.sh" "$D/_work/full-extra/lab/observe"
install -m755 "$O/guest-last.sh" "$D/_work/full-extra/etc/rc.d/S99zz-lab"
cp "$MOD"/{mii,pcnet32}.ko "$D/_work/full-extra/lab/"
python - <<'PY'
from pathlib import Path
# Populate a throwaway guest file with locally administered MAC addresses.
path = Path("_work/full-extra/lab/board.bin")
data = bytearray(65536)
# The two MACs returned in board/board.txt were at these offsets in the trial data.
data[:6] = bytes.fromhex("02 13 19 00 00 01")
data[0x5006:0x500c] = bytes.fromhex("02 13 19 00 00 02")
path.write_bytes(data)
PY
(
 cd "$R"
 find . -print0 | LC_ALL=C sort -z | cpio --null --owner=0:0 -o -H newc
 cd "$D/_work/full-extra"
 printf '%s\0' init lab lab/mii.ko lab/pcnet32.ko lab/observe lab/board.bin etc/rc.d/S99zz-lab | cpio --null --owner=0:0 -o -H newc
) 2>"$O/cpio.log" | gzip -1 -n > "$D/_work/initrd.cpio.gz"
sha256sum _work/initrd.cpio.gz >> "$O/cpio.log"
if pgrep -a qemu-system | grep -F "$D/_work/"; then echo 'Existing task VM, abort' >&2; exit 1; fi
bwrap --ro-bind / / --bind "$D" "$D" --dev /dev --proc /proc --unshare-net --die-with-parent -- \
    ~/.conda/envs/iotverify/bin/python -u "$O/run-vm.py" > "$O/run.log" 2>&1
qemu_check after-full.txt
export O=$BASE
python "$SRC/verify.py" > "$O/summary.json"
