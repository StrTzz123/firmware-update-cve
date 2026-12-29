#!/bin/sh
# Guest-side PoC driver, runs as root in the emulated MAKI Live after the vendor
# /etc/init.d/rcS -> /app/shell/start.sh has come up. Output goes to the serial console.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
export LD_LIBRARY_PATH=/lib:/app/lib
echo "=== B05-03 POC DRIVER LOADED (waiting for vendor start.sh) ==="
n=0
while [ $n -lt 120 ]; do
  if [ -f /var/Model ] && pidof httpd >/dev/null 2>&1; then break; fi
  sleep 1
  n=$((n + 1))
done
sleep 3
echo "=== B05-03 POC BEGIN ==="
echo "[guest] kernel: $(uname -a)"
echo "[guest] driver runs as: $(id)"
echo "[guest] /var/Model (vendor start.sh:222): '$(cat /var/Model 2>&1)'"
echo "[guest] vendor binary sha256:"
sha256sum /app/service/upgradeimg /app/lib/libbsp_upgrade.so 2>/dev/null || md5sum /app/service/upgradeimg /app/lib/libbsp_upgrade.so
echo "[guest] flash devices exposed by this VM:"
cat /proc/mtd 2>&1
ls -l /dev/mtd* /dev/ubi* 2>&1
# appmain creates /var/uppartnow at start-up (appmain main 0x4091c) and removes it in
# SetMcuCondition (0x5d582) once the application is up. In this VM appmain aborts during
# media init (no SigmaStar drivers on the compat kernel), so its start-up lock is stale.
echo "[guest] appmain alive: $(pidof appmain >/dev/null 2>&1 && echo yes || echo no); start-up lock /var/uppartnow present: $([ -e /var/uppartnow ] && echo yes || echo no)"
if [ -e /var/uppartnow ]; then
  rm -f /var/uppartnow
  echo "[guest] removed the stale start-up lock (steady state on a booted device: lock absent)"
fi
rm -f /tmp/b05-03-*
echo "[guest] marker files before run: $(ls /tmp/b05-03-* 2>/dev/null | wc -l)"
echo "[guest] image sha256:"
sha256sum /qemu/poc.img /qemu/stock.img 2>/dev/null || md5sum /qemu/poc.img /qemu/stock.img

run_upgrader() {
  echo "[guest] ---- RUN $2: /app/service/upgradeimg $1 ----"
  /app/service/upgradeimg "$1" &
  p=$!
  n=0
  while kill -0 $p 2>/dev/null && [ $n -lt 150 ]; do
    sleep 1
    n=$((n + 1))
  done
  if kill -0 $p 2>/dev/null; then
    echo "[guest] upgradeimg still running after ${n}s, killing it"
    kill -9 $p
    wait $p 2>/dev/null
    rc=killed
  else
    wait $p
    rc=$?
  fi
  echo "[guest] upgradeimg exit code: $rc"
  echo "[guest] ---- END RUN $2 ----"
}

run_upgrader /qemu/poc.img 1-crafted-XML
echo "[guest] marker files after RUN 1: $(ls /tmp/b05-03-* 2>/dev/null | wc -l)"
for f in /tmp/b05-03-*; do
  [ -f "$f" ] && { echo "[guest] ---- $f ----"; cat "$f"; }
done
echo "[guest] /var/CANNOTBEUP exists: $([ -e /var/CANNOTBEUP ] && echo yes || echo no)"

rm -f /tmp/b05-03-*
run_upgrader /qemu/stock.img 2-original-vendor-package-control
echo "[guest] marker files after RUN 2 (control): $(ls /tmp/b05-03-* 2>/dev/null | wc -l)"
echo "=== B05-03 POC DONE ==="
