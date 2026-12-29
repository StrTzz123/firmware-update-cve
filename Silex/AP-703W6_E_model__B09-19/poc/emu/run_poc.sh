#!/usr/bin/env bash
# One full-system PoC run of the Silex AP-703W6 E model lab (one VM at a time).
#  1. run_vm.py boots the vendor userland in qemu-system-aarch64 (virt, TCG);
#  2. the in-guest driver (pocwatch, baked into the initramfs by build_vm.sh) performs the PoC on
#     the vendor web UI / CLI updater and logs to guest.log + console.log;
#  3. when it reports "in-guest PoC finished", the LAN-side driver poc_web.py repeats login +
#     forged-firmware upload from the host through the forwarded port (90 s window);
#  4. the guest then reboots itself (procd shutdown -> /etc/init.d/firmware stop) and QEMU exits.
# usage: bash run_poc.sh <workdir> <out_dir> <forged.bin> [limit_seconds]
set -u
W=$1; O=$2; IMG=$3; LIMIT=${4:-1500}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$O"
python3 -I "$here/run_vm.py" "$W" "$O" "$LIMIT" > "$O/vm_driver.log" 2>&1 &
vm=$!
echo "$(date -u +%FT%TZ) run_vm.py pid $vm"
i=0
while [ "$i" -lt "$LIMIT" ]; do
  if grep -aq 'in-guest PoC finished' "$O/guest.log" 2>/dev/null; then
    echo "$(date -u +%FT%TZ) in-guest PoC finished -> LAN-side run"
    python3 -I "$here/poc_web.py" "$O" "$IMG" > "$O/poc_lan_stdout.log" 2>&1
    echo "$(date -u +%FT%TZ) poc_web.py exit $?"
    break
  fi
  if grep -aqE 'reaped' "$O/run.log" 2>/dev/null; then
    echo "$(date -u +%FT%TZ) VM exited before the in-guest PoC finished"
    break
  fi
  sleep 3
  i=$((i + 3))
done
# wait for the guest's own reboot; stop the VM if it is still up after the window
j=0
while kill -0 "$vm" 2>/dev/null && [ "$j" -lt 200 ]; do sleep 5; j=$((j + 5)); done
if kill -0 "$vm" 2>/dev/null; then touch "$W/stop"; fi
wait "$vm"
echo "$(date -u +%FT%TZ) run_vm.py done"
pgrep -a qemu-system | grep -F -- '-name B09-19-poc ' && echo "WARNING: VM still running" || echo "no B09-19-poc VM left"
