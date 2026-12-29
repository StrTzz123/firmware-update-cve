#!/usr/bin/env bash
set -eu
cd "$HOME/lab_runs/B15-13"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export LC_ALL=C TMPDIR="$PWD/_work/tmp" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$PWD/_work/cache"
O=${RUN_DIR:-$PWD/out}
R=$PWD/_work/rootfs
D=_work/sysupgrade-snr-ap622-i
mkdir -p _work/tmp _work/cache out
if ! test -e out/sample.sha256; then sha256sum sample.fw > out/sample.sha256; fi
sha256sum -c out/sample.sha256
if ! test -d "$R"; then
  tar -xf sample.fw -C _work --no-same-owner
  rc=0
  unsquashfs -no-progress -processors 4 -d "$R" "$D/root" > "$O/extract.log" 2>&1 || rc=$?
  test $rc = 0 || { test $rc = 2 && grep -q 'dev/console' "$O/extract.log" && test -x "$R/sbin/init"; } || exit "$rc"
fi
{
  sha256sum sample.fw
  file sample.fw
  tar -tvf sample.fw
  cat "$D/CONTROL"; file "$D/kernel" "$D/root"
  head -c 240 "$D/kernel" | strings
  unsquashfs -s "$D/root" || true
  cat "$O/extract.log"
  cat "$R/etc/openwrt_release"
  ( cd "$R"
    for f in sbin/init sbin/procd bin/busybox sbin/ubusd sbin/rpcd usr/sbin/nginx usr/sbin/uwsgi; do
      file "$f"; readelf -h "$f"
    done
    printf '\nExtracted tree (mode, size, path, link destination)\n'
    find . -printf '%M %s %p %l\n' | sort -k3
  )
  printf '\nSquashfs device entry\n'
  unsquashfs -lln "$D/root" dev/console
} > "$O/layout.txt" 2>&1
cd ~/IotAgentQemu
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B15-13/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "$rc" > "$O/boot.exit"
# The helper prints early exits on stdout and skips its own --json writer.
if ! test -s "$O/boot.json" && python -m json.tool "$O/boot.log" >/dev/null; then
    cp "$O/boot.log" "$O/boot.json"
fi
