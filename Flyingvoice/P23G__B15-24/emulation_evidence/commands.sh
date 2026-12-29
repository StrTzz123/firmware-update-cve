#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B15-24/out/commands.sh
# Replays this sample only. Recreates the run logs in out/.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B15-24"
B=$PWD
W=$B/_work
O=$B/out
F=$W/FVUIADV_7628_V0.13.9.2_202604281549_RC.bin
R=$W/rootfs
K=$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta
PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR=$W PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$W/.cache XDG_CONFIG_HOME=$W/.config
export GOCACHE=$W/go-cache GOTMPDIR=$W GOTELEMETRY=off
test "$(sha256sum sample.fw | cut -d' ' -f1)" = af63a8763885ac29b56ff78cbb04071e857541a203b14e0906162a2fa7e0d50d
mkdir -p "$O"
mkdir "$W"
cleanup() {
    cd "$B"
    pgrep -a qemu-system > "$O/qemu.after.txt" || :
    sha256sum -c "$O/sample.sha256" > "$O/integrity.txt"
    if grep -Fq "$W/" "$O/qemu.after.txt"; then echo "Check VM still running under $W" >&2; return 1; fi
    rm -rf -- "$W"
    test ! -e "$W" && echo '_work removed' >> "$O/integrity.txt"
}
sha256sum sample.fw > out/sample.sha256
trap cleanup EXIT
pgrep -a qemu-system > out/qemu.before.txt || :
cat emu_boot_probe.py >/dev/null
7z x -y -o_work sample.fw > out/extract.log
binwalk "$F" > out/binwalk.txt 2>&1
rc=0
unsquashfs -no-progress -processors 2 -d "$R" -o 2043057 "$F" >>out/extract.log 2>&1 || rc=$?
if [[ $rc -ne 0 && $rc -ne 2 ]]; then exit "$rc"; fi
echo "$rc" > out/unsquashfs.exit
test -x "$R/usr/sbin/goahead"
{
  file sample.fw "$F"; sha256sum "$F"; 7z l sample.fw; cat out/binwalk.txt
  unsquashfs -s -o 2043057 "$F"
  echo '=== original SquashFS directory listing (incl. device nodes) ==='
  unsquashfs -lln -o 2043057 "$F"
  echo '=== extracted filesystem ==='
  (cd "$R"; LC_ALL=C find . -printf '%y %m %s %p %l\n' | LC_ALL=C sort)
  echo '=== program headers and dependencies ==='
  (cd "$R"; for p in init sbin/init bin/busybox bin/ralink_init usr/sbin/goahead usr/sbin/ipphone usr/sbin/dev_manage usr/sbin/lcdgui usr/sbin/provision lib/modules/nvram_fv.ko lib/modules/devmanage_test.ko; do
      echo "=== $p ==="; file "$p"
      if [[ $p != init && -f "$p" ]]; then readelf -h "$p"; readelf -d "$p" | grep NEEDED || :; fi
  done)
  echo '=== boot chain ==='
  cat "$R/etc/inittab"; ls -l "$R/etc_ro/rc.d"; cat "$R/etc_ro/rc.d/S35fv_goahead"
  echo '=== substitute kernel ==='; file "$K"; sha256sum "$K"; qemu-system-mipsel --version
} > out/layout.txt 2>&1
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B15-24/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json ~/lab_runs/B15-24/out/boot.json > ~/lab_runs/B15-24/out/boot.log 2>&1 || rc=$?
cd "$B"
echo "$rc" > out/boot.exit
# Early returns in the harness only print JSON. Preserve stdout byte-for-byte.
if [[ $rc -eq 1 ]] && grep -q '"outcome": "NoWebDaemon"' out/boot.log; then
  cp out/boot.log out/boot.json
fi
{
  echo '=== firmware/web detection candidates ==='
  grep -n -F 'goahead' "$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness/resource_closure.py"
  echo '=== kernel/module versions ==='
  for f in "$R/lib/modules/"{nvram_fv,devmanage_test}.ko "$HOME"/datasets/kernels/malta_419_modules/*.ko; do
    sha256sum "$f"
    strings "$f" | grep '^vermagic='
  done
  echo '=== actual startup scripts ==='
  for p in init etc/inittab etc_ro/rcS etc_ro/rc.d/S35fv_goahead; do
    echo "---- /$p"; cat "$R/$p"
  done
  echo '=== factory LAN defaults ==='
  grep -aE '^(WebInit|lan_ipaddr|lan_netmask|lan_webport)=' "$R/etc_ro/system_default"
  echo '=== launch order and guest network wait ==='
  grep -nE '^ubusd |^.*max_wait_count=|^wait_net_link|^goahead &' "$R"/etc_ro/rc.d/{S05fv_init,S15fv_net} "$R"/usr/sbin/goahead.sh
  echo '=== ubus socket ==='
  strings "$R"/sbin/ubusd | grep -F 'ubus.sock'
} > out/context.txt
run_mode() {
    local mode="$1"
    "$PY" out/mkinitrd.py "$mode"
    "$PY" out/run_vm.py "$mode"
}
run_mode native
run_mode net
run_mode compat
{
  clang --version
  clang --target=mipsel-linux-musl -march=mips32r2 -mabi=32 -msoft-float -fPIC -shared -nostdlib -fuse-ld=lld -O2 -Wall -Wextra -Wl,--hash-style=sysv -o "$W/board.so" out/board.c
  file "$W/board.so"; readelf -h "$W/board.so"; sha256sum "$W/board.so"
  grep -nE 'stat_set (now_max_callnumber|limit_max_callnumber|phonebook_num_size) ' "$R"/etc_ro/p2x_flyingvoice_device_init.sh
} > out/build-board.txt 2>&1
run_mode board
{
  clang --version
  clang --target=mipsel-linux-musl -march=mips32r2 -mabi=32 -msoft-float -fPIC -shared -nostdlib -fuse-ld=lld -O2 -Wall -Wextra -Wl,--hash-style=sysv -o "$W/web.so" out/web.c
  file "$W/web.so"; readelf -h "$W/web.so"; sha256sum "$W/web.so"
  grep -aEn '^(DBID_WEB_(HTTP_DISABLE|SSL_DISABLE|SSL_PORT|PORT)|lan_webport|lan_ipaddr|lan_netmask|OperationMode|lan_with_ip_in_bridge|has_ipv6)=' "$R"/etc_ro/{system_default,default_init_conf,p2x_flyingvoice_default,FLYINGVOICE_default,ipphone/ipphone_default}
  grep -nE 'stat_set (now_max_callnumber|limit_max_callnumber|phonebook_num_size) ' "$R"/etc_ro/p2x_flyingvoice_device_init.sh
} > out/build-web.txt 2>&1
run_mode web
{
  clang --version
  clang --target=mipsel-linux-musl -march=mips32r2 -mabi=32 -msoft-float -ffreestanding -fPIC -shared -nostdlib -fuse-ld=lld -O2 -Wall -Wextra -Wl,--hash-style=sysv -o "$W/diag.so" out/diag.c
  file "$W/diag.so"; readelf -h "$W/diag.so"; sha256sum "$W/diag.so"
  grep -aEn '^(DBID_WEB_(HTTP_DISABLE|SSL_DISABLE|SSL_PORT|PORT)|lan_webport|lan_ipaddr|lan_netmask|OperationMode|lan_with_ip_in_bridge|has_ipv6)=' "$R"/etc_ro/{system_default,default_init_conf,p2x_flyingvoice_default,FLYINGVOICE_default,ipphone/ipphone_default}
  grep -nE 'stat_set (now_max_callnumber|limit_max_callnumber|phonebook_num_size) ' "$R"/etc_ro/p2x_flyingvoice_device_init.sh
} > out/build-diag.txt 2>&1
run_mode diag
"$PY" - <<'PY'
from pathlib import Path
d=Path("out/diag")
body=(d/"guest.log").read_bytes().split(b"[LAB] startup begin\r\n",1)
if len(body)==2:
    (d/"goahead.log").write_bytes(body[1].split(b"[LAB] startup end",1)[0])
PY
{
  clang --version
  clang --target=mipsel-linux-musl -march=mips32r2 -mabi=32 -msoft-float -ffreestanding -fPIC -shared -nostdlib -fuse-ld=lld -O2 -Wall -Wextra -Wl,--hash-style=sysv -o "$W/ram.so" out/ram.c
  file "$W/ram.so"; readelf -h "$W/ram.so"; sha256sum "$W/ram.so"
  grep -aEn '^(DBID_WEB_(HTTP_DISABLE|SSL_DISABLE|SSL_PORT|PORT)|lan_webport|lan_ipaddr|lan_netmask|OperationMode|lan_with_ip_in_bridge|has_ipv6)=' "$R"/etc_ro/{system_default,default_init_conf,p2x_flyingvoice_default,FLYINGVOICE_default,ipphone/ipphone_default}
  grep -nE 'stat_set (now_max_callnumber|limit_max_callnumber|phonebook_num_size) ' "$R"/etc_ro/p2x_flyingvoice_device_init.sh
} > out/build-ram.txt 2>&1
run_mode ram
"$PY" - <<'PY'
from pathlib import Path
d=Path("out/ram")
body=(d/"guest.log").read_bytes().split(b"[LAB] startup begin\r\n",1)
if len(body)==2:
    (d/"goahead.log").write_bytes(body[1].split(b"[LAB] startup end",1)[0])
PY

"$PY" out/summary.py native net compat board web diag ram
for item in console.log guest.log netstat.txt probes.txt host-ss.txt qemu.stderr.log; do
    cp "$O/ram/$item" "$O/$item"
done
pgrep -a qemu-system > "$O/qemu.after.txt" || :
"$PY" out/verify.py > "$O/verification.txt"
