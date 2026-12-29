set -euo pipefail
source "$HOME/lab_runs/B07-08/out/recheck/env.sh"
isolate_lab "$PY" out/recheck/extract.py -k -s 64 -p 131072 -o "$W/extracted" sample.fw >"$O/unpack-modes.log" 2>&1
test -x "$R/linuxrc" && test -x "$R/bin/busybox"
{
  sha256sum sample.fw
  file sample.fw
  cat "$O"/{binwalk.txt,ubi-info.txt,unpack-modes.log}
  cd "$R"
  cat version
  file boot/uImage linuxrc etc/rc.d/rc.sysinit sbin/init usr/sbin/{launchd,httpd,wsxavante,fwupdate} usr/share/lua/{initial,scenario,wsxavante}.lua usr/www/skin.tar
  for f in bin/busybox usr/sbin/utilbox usr/bin/lua usr/sbin/dropbear lib/ld-uClibc-0.9.33.2.so; do
    file "$f"
    readelf -h "$f"
    readelf -A "$f"
  done
  echo "=== rootfs (mode size name -> link), host owner, no setuid ==="
  find . -printf '%M %s %p %l\n' | LC_ALL=C sort -k3
  echo "=== usr/www/skin.tar ==="
  tar tf usr/www/skin.tar
} >"$O/layout.txt" 2>&1
