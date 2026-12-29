#!/bin/bash
# End-to-end reproduction of the BAS-IP AV-04SD (B16-24) emulation PoC.
#   bash poc/emu/reproduce.sh [<firmware.img>]
# Environment: qemu-system-arm, curl, unzip, dpkg-deb, debugfs, readelf, cpio and a Python
# with capstone + pyelftools (on the Tsinghua server: ~/.conda/envs/iotverify, added to PATH).
# Everything is written under <report_dir>/_work; it is removed at the end unless KEEP=1.
# SKIP_DOWNLOAD=1 reuses <report_dir>/_work/deps from an earlier run.
# The VM has no outbound network (restrict=on); only 127.0.0.1 -> guest:80 / :5555 are forwarded.
set -euo pipefail
FW="${1:-$HOME/FirmwareUpdateAudit/downloads/batch_16/bas_ip/av-04sd-3.14.2-2026-10-26.img}"
HERE=$(cd "$(dirname "$0")" && pwd)
S=$(cd "$HERE/../.." && pwd)                      # report_dir
W="$S/_work"; OUT="$W/${OUTDIR:-out}"
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
PY="$HOME/.conda/envs/iotverify/bin/python"
VM=""
cleanup() {
    if [ -n "$VM" ] && kill -0 "$VM" 2>/dev/null; then kill -TERM "$VM"; wait "$VM" 2>/dev/null || true; fi
    left=$(pgrep -a qemu-system | grep -F -- "$W/" || true)     # only VMs started from this work dir
    if [ -n "$left" ]; then echo "$left" | cut -d' ' -f1 | xargs -r kill; sleep 2
        left=$(pgrep -a qemu-system | grep -F -- "$W/" || true); fi
    [ -z "$left" ] || { echo "ERROR: QEMU of this work dir still running: $left"; exit 1; }
    if [ "${KEEP:-0}" = 1 ]; then echo "KEEP=1: scratch left in $W"; else rm -rf -- "$W"; echo "_work removed"; fi
}
trap cleanup EXIT
mkdir -p "$W/poc/good" "$W/poc/wrongpwd"
[ "${SKIP_DOWNLOAD:-0}" = 1 ] || bash "$HERE/fetch_deps.sh" "$W/deps"
"$PY" -I "$S/poc/unpack_cramfs.py" "$FW" "$W/unpack"
"$PY" -I "$S/poc/craft_ota.py" "$W/poc/good"
"$PY" -I "$S/poc/craft_ota.py" "$W/poc/wrongpwd" --tamper password
cp "$W/poc/wrongpwd/poc-ota.img" "$W/poc/good/poc-wrongpwd.img"
bash "$HERE/build_guest.sh" "$W" "$W/poc/good"

"$PY" -I "$HERE/run_vm.py" --work "$W" --out "$OUT" --max 840 &
VM=$!
for i in $(seq 1 120); do grep -q 'lab shell connected' "$OUT/vm.log" 2>/dev/null && break; sleep 1; done
grep -q 'lab shell connected' "$OUT/vm.log" || { echo "lab shell did not come up:"; cat "$OUT/vm.log"; false; }
lab() { bash "$HERE/lab.sh" "$OUT" "$@"; }
send() { echo "cat > /tmp/$(basename "$1") <<'__EOF__'"; cat "$1"; echo "__EOF__"; }
send "$HERE/guest_poc.sh" | lab 00-load 60 >/dev/null
for s in V A B P S; do echo "sh /tmp/guest_poc.sh $s" | lab "0$s-$s" 120 >/dev/null; done
echo 'cd /dnake/data; export LD_LIBRARY_PATH=/dnake/lib:/system/lib; export PATH=/var/bin:/dnake/bin:$PATH
echo "== bas_upd (no args)"; bas_upd </dev/null; echo "[rc=$?]"; netstat -lnt; ps -o pid,comm' \
    | lab 06-usage 60 >/dev/null
P80=$("$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))['80'])" "$OUT/ports.json")
for i in $(seq 1 40); do            # the vendor web backend ('desktop') listens ~45 s after boot
    curl -q --noproxy '*' --http1.1 -s -i --max-time 4 "http://127.0.0.1:$P80/" | tr -d '\r' > "$OUT/web-root.http" || true
    head -1 "$OUT/web-root.http" | grep -q ' 200 ' && break
    sleep 3
done
head -1 "$OUT/web-root.http" | grep -q ' 200 ' || echo "vendor web UI (guest :80) not answered"
echo "sh /tmp/guest_poc.sh D" | lab 10-D 240 >/dev/null
{ send "$HERE/guest_extra.sh"; echo "sh /tmp/guest_extra.sh"; } | lab 20-B2-updfile 260 >/dev/null
printf '# timeout=60\npoweroff\n' | lab poweroff 60 >/dev/null
wait "$VM" || true
VM=""
echo "---- transcripts: $OUT/queue/*.out"; cat "$OUT/vm.log"
