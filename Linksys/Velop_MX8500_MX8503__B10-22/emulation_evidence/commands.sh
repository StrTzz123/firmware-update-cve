#!/usr/bin/env bash
# Run via ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B10-22/out/commands.sh'
set -eu
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B10-22" || exit 1
export PYTHONDONTWRITEBYTECODE=1
export LAB="$PWD" OUT="$PWD/out" WORK="$PWD/_work" PY="$HOME/.conda/envs/iotverify/bin/python"
export TMPDIR="$WORK/tmp" TMP="$WORK/tmp" TEMP="$WORK/tmp" XDG_CACHE_HOME="$WORK/cache" XDG_CONFIG_HOME="$WORK/config" XDG_RUNTIME_DIR="$WORK/run" PYTHONDONTWRITEBYTECODE=1
umask 077
export RF="$WORK/ubi/1404302797/ubifs" KDIR="$HOME/datasets/kernels/arm_virt" H="$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness"
export GOCACHE="$WORK/gocache" GOTMPDIR="$TMPDIR" GOTELEMETRY=off GOTOOLCHAIN=local GOENV=off GOMODCACHE="$WORK/gomodcache" GOPROXY=off
check_one_vm() {
    if pgrep -a qemu-system | grep -F -e 'B10-22-' -e "$WORK/"; then echo 'B10-22 VM still running' >&2; return 1; fi
}
record_procs() {
    # Keep other projects' command lines private.
    pgrep -a qemu-system | awk '/B10-22/{print;next} {print $1,$2,"(unrelated)"}' || :
}
finish() {
    record_procs >"$OUT/pgrep-final.txt"
    check_one_vm || return 1
    sha256sum sample.fw >"$OUT/sha256.after"
    sha256sum -c "$OUT/sha256.before" >"$OUT/hash-check.txt" || cat "$OUT/hash-check.txt" >&2
    if [ "$WORK" = "$LAB/_work" ] && [ -d "$WORK" ] && [ ! -L "$WORK" ]; then
        find "$WORK" -type d ! -perm -u=w -exec chmod u+w {} +
        rm -rf -- "$WORK"
    fi
    test ! -e "$WORK"
    {
        date -Is
        printf 'B10-22 QEMU count: '
        pgrep -a qemu-system | awk '/B10-22/{n++} END{print n+0}'
        test ! -e "$WORK" && echo '_work absent'
        cat "$OUT/hash-check.txt"
    } >"$OUT/cleanup.txt"
    check_one_vm
    cmp "$OUT/sha256.before" "$OUT/sha256.after"
}

# Replay in a new subdirectory to preserve the original evidence.
mode=${1:-full}
case "$mode" in full|--auto-only) ;; *) echo "Use full or --auto-only" >&2; exit 2;; esac
check_one_vm
BASE="$OUT"
OUT="$BASE/replay-$(date +%Y%m%d_%H%M%S)-$$"
export OUT
mkdir "$OUT"
echo "Evidence: $OUT"
cp "$BASE"/{modes.py,arm-harness.py,pack.py,vm.py,check_http.py,init.sh,observer.sh,observer2.sh,observer3.sh} "$OUT/"
mkdir "$WORK" || { echo "Existing _work left intact" >&2; exit 1; }
trap finish EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR" "$OUT"
date -Is >"$OUT"/start.txt
sha256sum sample.fw >"$OUT"/sha256.before
HOME="$WORK" binwalk sample.fw >"$OUT"/binwalk.txt 2>&1
ubireader_display_info -s 6291456 sample.fw >"$OUT"/ubi-info.txt 2>&1
ubireader_extract_files -s 6291456 -o "$WORK/ubi" sample.fw >"$OUT"/unpack.log 2>&1
"$PY" - <<'PYFIT' >"$OUT"/fit.txt
from pathlib import Path
import os, gzip, struct, re
work=Path(os.environ['WORK'])
with open('sample.fw','rb') as f:
    fit=f.read(4028080)
def prop(buf,pos):
    tag,size=struct.unpack_from('>II',buf,pos-12)
    assert tag==3
    return buf[pos:pos+size]
image=gzip.decompress(prop(fit,228))
dt=prop(fit,3940436)
assert struct.unpack_from('>II',dt)==(0xd00dfeed,len(dt))
(work/'Image').write_bytes(image)
(work/'board.dtb').write_bytes(dt)
print("FIT:",fit[92:].split(b'\0')[0].decode())
print("Kernel:",re.search(b'Linux version [^\\0]+',image)[0].decode(errors='replace')[:260])
print("DTB:",*[s.decode() for s in re.findall(rb'[A-Za-z0-9,./ -]{7,}',dt[:250]) if b'ipq' in s.lower()])
PYFIT
{
  file _work/Image _work/board.dtb
  printf 'product='; cat "$RF/etc/product"; printf '\nversion='; cat "$RF/etc/version"; printf '\n'
  printf 'Firmware module directories: '; ls -1 "$RF/lib/modules"
} >>"$OUT"/fit.txt
qemu-system-arm -machine help >"$OUT"/machines.txt
{
  date -Is
  uname -sm
  qemu-system-arm --version
  "$PY" -V
  "$PY" -c "from importlib.metadata import version; print('ubi-reader',version('ubi-reader'))"
  curl --version | head -1
  sha256sum emu_boot_probe.py "$KDIR"/vmlinuz-6.1.0-50-armmp "$KDIR"/modules/{virtio_mmio,failover,net_failover,virtio_net}.ko
  grep -E '^CONFIG_(VIRTIO_MMIO|VIRTIO_NET|VIRTIO|BRIDGE|AEABI|DEVTMPFS|IPV6|SYSVIPC|BLK_DEV_INITRD)=' "$KDIR"/config-6.1.0-50-armmp
} >"$OUT"/environment.txt
"$PY" "$OUT"/modes.py -s 6291456 -o "$WORK/meta" sample.fw >"$OUT"/modes.log 2>&1
(
  stat -c '%n %s bytes' sample.fw
  cat "$OUT"/sha256.before
  file sample.fw
  cat "$OUT"/binwalk.txt "$OUT"/ubi-info.txt "$OUT"/unpack.log "$OUT"/modes.log
  echo "Root = $RF"
  cd "$RF"
  cat "$OUT/fit.txt"
  ls -ld sbin/init bin/sh lib/ld-uClibc.so.0
  for f in bin/busybox usr/sbin/lighttpd usr/sbin/jnap sbin/syseventd sbin/syscfg; do
    file "$f"; readelf -h "$f"; readelf -A "$f"
  done
  echo '### Full listing (mode, size, path -> symlink)'
  find . \( -type l -printf '%M %s %p -> %l\n' -o -printf '%M %s %p\n' \) | LC_ALL=C sort -k3
) >"$OUT"/layout.txt 2>&1
{
  echo '### init chain (as shipped)'
  cat "$RF/etc/inittab"
  grep -nE 'SYSCFG_FILE=|Starting syscfg with default|qrtr-|apply_system_defaults|execute_dir |Initializing BTLE' "$RF/etc/system/wait"
  grep -n 'system-start' "$RF/etc/system/once"
  grep -nE 'system-status|SERVICE_NAME.*status started|phylink-start' "$RF/etc/init.d/service_system.sh"
  echo '### Web configuration flow'
  ls -l "$RF/etc/lighttpd.conf" "$RF/www/JNAP/index.cgi"
  grep -nE '^\$(lan_ifname|lan_ipaddr|ui::remote_disabled|mgmt_http_enable|mgmt_https_enable|http_admin_port)=' "$RF/etc/system_defaults"
  grep -nE 'lua |CONF_FILE=/etc/lighttpd|\$BIN -f |jnap-status ' "$RF/etc/init.d/service_httpd.sh"
  grep -nE 'remoteDisabled|httpsEnabled|server.document-root  |\^/\$|WriteProxyRules|\$SERVER\["socket"\]' "$RF/etc/init.d/service_httpd/lighttpd-rainier-conf.lua"
  sha256sum "$RF/www/fwupdate.html" "$RF/www/ui/local/dynamic/index.html"
} >"$OUT"/boot-chain.txt

# Actual first run used $OUT=$HOME/lab_runs/B10-22/out. Original --json and stdout:
# --json ~/lab_runs/B10-22/out/boot.json > ~/lab_runs/B10-22/out/boot.log 2>&1
if [ "$mode" = full ]; then
    check_one_vm
chmod 700 "$OUT/arm-harness.py"
export IOT_QEMU_ARM="$OUT/arm-harness.py"
set +e
(
  cd "$HOME/IotAgentQemu" || exit 1
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B10-22/emu_boot_probe.py --rootfs "$RF" --probe "GET /" --json "$OUT"/boot.json > "$OUT"/boot.log 2>&1
)
echo "$?" >"$OUT/boot.exit"
set -e
unset IOT_QEMU_ARM
pgrep -a qemu-system | awk '/B10-22/{print;next} {print $1,$2,"(unrelated)"}' >"$OUT"/pgrep-harness.txt || :

    check_one_vm
    runs="1 2 3"
else
    runs=3
fi
for i in $runs; do
    check_one_vm
    "$PY" "$OUT/pack.py" "run$i" >"$OUT/pack$i.log"
    "$PY" "$OUT/vm.py" "run$i" >"$OUT/run$i.log" 2>&1
    check_one_vm
    "$PY" "$OUT/check_http.py" "$OUT/run$i" >"$OUT/run$i/http.tsv"
done
for d in "$OUT"/run[123]; do
    [ -f "$d/console.log" ] || continue
    grep -anE 'Linux version |Run /lab/init|\[LAB\]|\+\+\+BEGIN |Booting diablo|Cannot find syscfg partition|/tmp/syscfg.db|qrtr-cfg:|Late loading usb|Setting any unset|add bridge failed|^Generating Rainier|bad argument #2|parser failed somehow| \S*lighttpd -f|^url.rewrite .*\^/\$|^\+\+\+COMPLETE' "$d/console.log" >"$d/milestones.txt" || true
done
for f in console.log netstat.txt probes.txt host-ss.txt qemu-command.txt run.json; do
    cp "$OUT/run3/$f" "$OUT/$f"
done
for f in console.log netstat.txt probes.txt; do
    cmp "$OUT/run3/$f" "$OUT/$f"
done
# Optionally re-pack the three initramfs files and check them against the original run.
if [ "$mode" = full ] && [ "${VERIFY_PACK:-0}" = 1 ]; then
(
    export OUT="$WORK/verify" WORK="$WORK/verify"
    mkdir "$WORK"
    cp "$BASE"/{init,observer,observer2,observer3}.sh "$OUT/"
    for i in 1 2 3; do
        img="run$i.cpio"
        if [ "$i" = 1 ]; then img="boot.cpio"; fi
        "$PY" "$LAB/out/pack.py" "run$i"
        cmp "$WORK/$img" "$LAB/_work/$img"
        printf 'run%s: byte-identical newc image\n' "$i"
        sha256sum "$LAB/_work/$img"
    done
) >"$OUT/pack-verify.txt"
fi
cat "$OUT/run3/http.tsv"
