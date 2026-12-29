#!/usr/bin/env bash
# On Tsinghua. Re-run in the original sample directory with no _work/ present.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-23"
D=$PWD
O=$D/out
W=$D/_work
P=$HOME/.conda/envs/iotverify/bin/python
umask 077
ulimit -c 0
export TMPDIR=$W/tmp TEMP=$W/tmp TMP=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1
export GOCACHE=$W/go-cache GOTMPDIR=$TMPDIR GOTELEMETRY=off XDG_CONFIG_HOME=$W/config
# Do not reuse or remove a pre-existing work tree.
mkdir "$W"
trap 'rm -rf -- "$W"' EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$O"
{ date -Ins; hostname; uname -srmo; pgrep -a qemu-system | awk '{print $1,$2}' || true; } > "$O/before.txt"
sha256sum sample.fw > "$O/sample.sha256"
{ cat "$O/sample.sha256"; file sample.fw; unzip -l sample.fw; } > "$O/layout.txt"
unzip -o sample.fw -d "$W" > "$O/unpack.log" 2>&1
FW=$W/1.00.21.mfi
{ cat "$W/TRENDnet Firmware Release History.txt"; echo; file "$FW"; sha256sum "$FW"; od -Ax -tx1z -N256 "$FW"; } >> "$O/layout.txt"
binwalk "$FW" >"$O/binwalk.txt" 2>&1 || echo "binwalk exit=$?" >>"$O/unpack.log"
cat "$O/binwalk.txt" >> "$O/layout.txt"
for off in 1703228 2037325 6989535 11384652 11921348; do
  dest=$W/fs-$off
  unsquashfs -s -o "$off" "$FW" >>"$O/layout.txt" 2>&1
  unsquashfs -processors 2 -no-progress -d "$dest" -o "$off" "$FW" >>"$O/unpack.log" 2>&1 || echo "offset $off exit=$?" >> "$O/unpack.log"
  (cd "$W"; find "fs-$off" -printf '%M %9s %p %l\n' | LC_ALL=C sort -k3) >> "$O/layout.txt"
done
R=$W/rootfs
K=$HOME/datasets/kernels
mkdir "$R"
for off in 2037325 6989535 11384652 11921348; do cp -a "$W/fs-$off/." "$R/"; done
chmod 755 "$R"
{
  for obj in "$W/fs-1703228/usr/bin/stage2-loader" "$R"/{bin/busybox,usr/bin/switch_app,usr/sbin/hiawatha,usr/sbin/dropbear,usr/sbin/snmpd,usr/sbin/ntpd,lib/modules/board/mscc_bsp.ko}; do
    file "$obj"; readelf -h "$obj"; readelf -d "$obj" | grep NEEDED || true
  done
  echo 'Merged rootfs (runtime + switch + webstax + custom)'
  (cd "$R"; find . -printf '%M %9s %p %l\n' | LC_ALL=C sort -k3)
} >>"$O/layout.txt"
rc=0
( cd "$HOME/IotAgentQemu" && "$P" "$D/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" ) > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
# The tool returns before --json on profile errors. Preserve stdout verbatim.
if [ "$rc" != 0 ] && "$P" -m json.tool "$O/boot.log" >/dev/null 2>&1; then cp "$O/boot.log" "$O/boot.json"; fi
{
  echo '=== Original SquashFS metadata (numeric uid/gid and modes, before host umask) ==='
  for off in 1703228 2037325 6989535 11384652 11921348; do
     echo "source offset $off"
     unsquashfs -lln -o "$off" "$FW" > "$W/$off.ls"
     cat "$W/$off.ls"
  done
  "$P" - "$FW" "$W" <<'PY'
import lzma, pathlib, sys
fw=pathlib.Path(sys.argv[1]).read_bytes()
for pos,name in [(132,'kernel.raw'),(1891848,'licenses1.json'),(1935361,'licenses2.json')]:
    decoder=lzma.LZMADecompressor()
    data=decoder.decompress(fw[pos:])
    assert decoder.eof
    print(name, 'start',pos,'compressed',len(fw)-pos-len(decoder.unused_data),'unpacked',len(data))
    (pathlib.Path(sys.argv[2])/name).write_bytes(data)
print(fw[1891656:1891694])
PY
  file "$W/kernel.raw"; strings "$W/kernel.raw"|grep '^Linux version ' || true
  strings "$R/lib/modules/board/mscc_bsp.ko" | grep '^vermagic='
  cat "$R/etc/os-release" "$R/etc/switch.conf"
  grep -vE '^(#|$)' "$R/etc/mscc/service/switch_app.service" "$R/etc/hiawatha/hiawatha.conf"
  strings "$R/usr/bin/switch_app" | grep -E '^(/tmp/hiawatha|/var/www/|vtss_hiawatha_conf_update|FastCGIserver |/tmp/switch_app.ready)' || true
  qemu-system-mipsel -version; qemu-system-mipsel -machine help
  file "$K/vmlinux-4.19.0-21-4kc-malta"; sha256sum "$K/vmlinux-4.19.0-21-4kc-malta" "$K"/malta_419_modules/{pcnet32,mii}.ko
} >> "$O/layout.txt"
"$P" "$O/mkinit.py" loader >>"$O/unpack.log" 2>&1
# No drives or network in the vendor stage-1 test. Limit the wait for flash.
loader_rc=0
timeout -k 4 22 qemu-system-mipsel -M malta -cpu 24Kf -m 256 -accel tcg -display none -monitor none -serial stdio -no-reboot -nic none \
  -kernel "$K/vmlinux-4.19.0-21-4kc-malta" -initrd "$W/loader.cpio.gz" \
  -append 'console=ttyS0,115200 rdinit=/usr/bin/stage2-loader loglevel=7 panic=2' \
  </dev/null >"$O/console-loader.log" 2>&1 || loader_rc=$?
echo "$loader_rc" >"$O/loader.exit"
"$P" "$O/mkinit.py" system >>"$O/unpack.log" 2>&1
"$P" "$O/runvm.py" >"$O/run-summary.txt" 2>&1
"$P" "$O/verify.py" >"$O/verification.txt"
# Only this run's VMs are considered. Other tasks may be using the same server.
{
  date -Ins
  sha256sum -c "$O/sample.sha256"
  echo 'pgrep -a qemu-system (other jobs shown by PID and executable only)'
  (pgrep -a qemu-system || true) | awk -v wd="$W/" 'index($0,wd) {print; bad=1;next} {print $1,$2} END {if (bad) exit 1; print "No QEMU using this work directory."}'
  port=$("$P" -c 'import json, sys; print(json.load(open(sys.argv[1]))["host_port"])' "$O/run.json")
  echo "ss -lntp sport = :$port"
  ss -lntp sport = ":$port"
  rm -rf -- "$W"
  test ! -e "$W"
  trap - EXIT
  echo '_work removed'
} > "$O/cleanup.txt"
