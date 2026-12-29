set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
rmdir _work/rootfs/app
mv _work/ubi/123456789/customer _work/rootfs/app
# UBI Reader without root exports regular files with no executable bit.
"$PY" - <<'PY'
from pathlib import Path
for p in sorted(Path('_work/rootfs/app').rglob('*')):
    if not p.is_symlink() and p.is_file():
        with p.open('rb') as f: magic=f.read(4)
        if magic==b'\x7fELF' or magic.startswith(b'#!') or p.suffix in {'.sh','.script'}:
            p.chmod(0o755)
PY
{
  cat out/sample.sha256 out/archive.txt out/parts.txt
  strings _work/Image | grep '^Linux version [0-9]'
  strings _work/m6.dtb | head -5
  echo 'UBI customer -> /app (from /etc/init.d/rcS). Modes below are staging modes.'
  cd _work/rootfs
  for bin in bin/busybox bin/srv_upgrade bin/guide_param app/service/{appmain,systemCtrl,ViscaOverIp,upgradeimg,tinyhttpd} app/bin/{httpd,lighttpd,nopoll-listener}; do
    echo "== /$bin =="; file "$bin"; readelf -h "$bin"; readelf -l "$bin" | grep 'interpreter' || true
    readelf -d "$bin" | grep -E 'NEEDED|RPATH|RUNPATH' || true
  done
  echo '== rootfs (including /app) =='
  LC_ALL=C find . -printf '%y %m %s %p %l\n' | LC_ALL=C sort -k4
} >out/layout.txt 2>&1
