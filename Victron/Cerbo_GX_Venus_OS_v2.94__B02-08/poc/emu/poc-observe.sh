#!/bin/sh
# Lab observer for the B02-08 PoC boot. NOT part of the attack: it only reads state and
# prints it on the second serial port (ttyS1 -> host file). Started by /data/rcS.local.
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
echo "POC-OBSERVER start: $(date -u +%T) uptime=$(cut -d' ' -f1 /proc/uptime)"
uname -a
cat /proc/cmdline
echo "observer runs as: $(id)"
n=0
done=0
while [ $n -lt 40 ]; do
    sleep 5
    n=$((n+1))
    echo "=== SAMPLE $n uptime=$(cut -d' ' -f1 /proc/uptime) runlevel=$(runlevel | cut -d' ' -f2) ==="
    echo "--- /proc/partitions"
    cat /proc/partitions
    echo "--- loaded modules (usb_storage|sd_mod|ehci)"
    grep -E "usb_storage|sd_mod|ehci" /proc/modules
    echo "--- mounts under /media and /data"
    grep -E " /(run/)?media/| /data " /proc/mounts
    echo "--- ls /media/*/"
    ls -la /media/*/ 2>&1
    echo "--- ls -la /data (top level)"
    ls -la /data/
    for f in /data/poc-prehook-evidence.txt /data/poc-unpacked-marker.txt /data/poc-posthook-evidence.txt; do
        if [ -f "$f" ]; then
            echo "--- cat $f"
            cat "$f"
        fi
    done
    if [ -e /data/initscript ]; then
        echo "--- planted /data/initscript"
        ls -la /data/initscript
        cat /data/initscript
    fi
    if [ -e /data/PERSISTENT-BACKDOOR-RAN-initscript ]; then
        echo "--- /data/PERSISTENT-BACKDOOR-RAN-initscript EXISTS: vendor init executed the planted file"
        ls -la /data/PERSISTENT-BACKDOOR-RAN-initscript
    fi
    echo '--- processes matching pre-hook|post-hook|update-data|initscript|rc 5'
    ps w | grep -E "pre-hook|post-hook|update-data|initscript|init.d/rc" | grep -v grep
    echo "=== END SAMPLE $n ==="
    if [ -f /data/poc-posthook-evidence.txt ] && [ -e /data/PERSISTENT-BACKDOOR-RAN-initscript ]; then
        done=$((done+1))
        if [ $done -ge 2 ]; then
            echo "=== POC SUMMARY ==="
            echo "pre-hook evidence file     : $(test -f /data/poc-prehook-evidence.txt && echo present || echo MISSING)"
            echo "file unpacked into /data   : $(test -f /data/poc-unpacked-marker.txt && echo present || echo MISSING)"
            echo "post-hook evidence file    : $(test -f /data/poc-posthook-evidence.txt && echo present || echo MISSING)"
            echo "planted initscript executed: $(test -e /data/PERSISTENT-BACKDOOR-RAN-initscript && echo YES || echo NO)"
            echo "=== END POC SUMMARY ==="
            exit 0
        fi
    fi
done
echo "=== POC SUMMARY ==="
echo "timed out waiting for PoC markers"
echo "=== END POC SUMMARY ==="
