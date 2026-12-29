#!/bin/sh
# Runs inside the emulated DNS-320L as root after run_vm.py uploaded the forged image through
# the vendor web UI (lighttpd + system_mgr.cgi).  Reports through the virtio-serial port.
L=/dev/vport0p1
say() { echo "$*" > $L; }
say "=== BEGIN guest_web ==="
i=0
while pidof upload_firmware > /dev/null && [ $i -lt 300 ]; do sleep 1; i=$((i+1)); done
say "# updater started by the CGI: still running after ${i}s: '$(pidof upload_firmware)' (empty = finished)"
say "--- /usr/local/upload after the web upload (updater removes the staged files itself):"
ls -l /usr/local/upload > $L
say "--- upload_firmware -t (vendor status query):"
upload_firmware -t > /tmp/web_t.log 2>&1
say "--- exit code: $?"
tr -d '\r' < /tmp/web_t.log > $L
say "--- flash calls made by the CGI-spawned updater:"
cat /lab/nand/flash.log | grep -v "nanddump" > $L
echo "(+ $(grep -c nanddump /lab/nand/flash.log) nanddump read-back calls: $(grep nanddump /lab/nand/flash.log | head -1), ..., $(grep nanddump /lab/nand/flash.log | tail -1))" > $L
say "--- what the stand-in NAND now holds:"
ls -l /lab/nand/mtd1 /lab/nand/mtd2 /lab/nand/mtd3 > $L
md5sum /lab/nand/mtd1 /lab/nand/mtd2 /lab/nand/mtd3 > $L
say "--- kernel uImage name now inside the staged NAND partition mtd1: '$(dd if=/lab/nand/mtd1 bs=1 skip=32 count=32 2>/dev/null | tr -cd 'A-Za-z0-9 ._+-')'"
say "--- vendor reboot calls answered by the lab shim during this session (mydlink agent watchdog):"
cat /tmp/lab_reboot.log 2>/dev/null > $L
say "=== END guest_web ==="
