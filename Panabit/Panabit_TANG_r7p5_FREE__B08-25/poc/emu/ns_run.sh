#!/bin/bash
# B08-25 Panabit full-system PoC inside an isolated network namespace (loopback only, no route out):
#
#   unshare -Urn bash poc/emu/ns_run.sh <lab_work_dir> <run_name> <poc/emu dir>
#
# <lab_work_dir> holds: iso/ (7z x of the firmware ISO), lab-initrd.img (vendor initrd + S99zzpoc),
# poc-dpi/panabitdb/ (attacker package files).  Steps: start the fake cloud, install the vendor
# system onto the lab disk with the vendor installer, boot it from its own GRUB, wait for the hook's
# "END POC B", then keep the VM up for queued lab commands until <run_dir>/stop exists.
set -u
W=$(realpath "$1"); RUN=$2; EMA=$(realpath "$3")
R="$W/runs/$RUN"; mkdir -p "$R"
PY=${PYTHON:-python3}
ip link set lo up || { echo "cannot bring up loopback"; exit 1; }
echo "namespace: uid=$(id -u) links=$(ip -o link | wc -l) routes=$(ip route | wc -l) resolv=$(grep -c nameserver /etc/resolv.conf 2>/dev/null)" | tee "$R/namespace.txt"

"$PY" -I "$EMA/fake_cloud.py" "$W" "$R" >"$R/cloud.stdout" 2>&1 &
FC=$!
trap 'kill $FC 2>/dev/null' EXIT
for i in $(seq 1 30); do grep -q READY "$R/cloud.stdout" 2>/dev/null && break; sleep 0.5; done
grep -q READY "$R/cloud.stdout" || { echo "fake cloud failed:"; cat "$R/cloud.stdout"; exit 1; }

date -u +%FT%TZ > "$R/install.start"
"$PY" -I "$EMA/vm.py" "$W" install "$RUN-install" > "$R/install.log" 2>&1
date -u +%FT%TZ > "$R/install.end"
if grep -aFq 'successfully installed' "$W/runs/$RUN-install/console.log"; then
  echo "INSTALL OK $(cat "$R/install.start") -> $(cat "$R/install.end")" > "$R/install.status"
else
  echo "INSTALL FAILED $(cat "$R/install.start") -> $(cat "$R/install.end")" > "$R/install.status"
fi
cat "$R/install.status"

date -u +%FT%TZ > "$R/boot.start"
"$PY" -I "$EMA/vm.py" "$W" run "$RUN" > "$R/vm.log" 2>&1 &
VM=$!
for i in $(seq 1 900); do
  if [ -s "$W/runs/$RUN/ttyS2.log" ] && grep -aq 'END POC B' "$W/runs/$RUN/ttyS2.log"; then echo "POC B done" > "$R/boot.status"; break; fi
  kill -0 $VM 2>/dev/null || { echo "VM exited" > "$R/boot.status"; break; }
  [ -e "$R/stop" ] && { echo "stop requested" > "$R/boot.status"; break; }
  sleep 1
done
date -u +%FT%TZ > "$R/boot.ready"
cat "$R/boot.status"
while kill -0 $VM 2>/dev/null && [ ! -e "$R/stop" ]; do sleep 2; done
touch "$W/runs/$RUN/stop" 2>/dev/null
wait $VM
date -u +%FT%TZ > "$R/boot.end"
echo "VM stopped $(cat "$R/boot.end")" > "$R/exit.status"
