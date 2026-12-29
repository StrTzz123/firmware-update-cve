#!/bin/sh
# Lab helper on ttyS1 (second UART). Only environment plumbing, no vendor file is touched:
# 1. wait until the vendor init has created its LAN bridge, then attach the QEMU NIC to it
#    (Codex recipe, emulation_evidence/lan/observe.sh);
# 2. wait for the vendor "Boot time (phase 2)" log line;
# 3. start a line-oriented command server on ttyS1 for the host-side driver (vmd.py).
export PATH=/lab:/bin:/sbin:/usr/bin:/usr/sbin
tries=0
while [ "$tries" -lt 120 ]; do
    if [ -d /sys/class/net/br0/brif/eth2.1 ]; then
        brctl addif br0 eth0
        break
    fi
    tries=$((tries+1))
    sleep 1
done
tries=0
while [ "$tries" -lt 150 ]; do
    if /usr/bin/logread 2>/dev/null | grep -q 'Boot time (phase 2)'; then
        break
    fi
    tries=$((tries+1))
    sleep 1
done
sleep 3
echo '[B15] ready'
# Non-interactive command server on ttyS1 (clean transcripts): the host driver sends
#   @@BEGIN / command lines / @@END  and the block is run by one `sh` with stdin from /dev/null
#   stdout+stderr go to a file (never a tty) that is streamed to the UART, so vendor CLIs
#   such as dmsc never enter their interactive line editor (which floods the UART with
#   cursor escape sequences) and a hanging command cannot stall the whole run.
/lab/busybox stty -echo < /dev/ttyS1 2>/dev/null
exec 3</dev/ttyS1
while IFS= read -r line <&3; do
    case "$line" in
        '') continue ;;
        '@@BEGIN') rm -f /tmp/labcmd.sh ;;
        '@@END') rm -f /tmp/labcmd.out
                 sh /tmp/labcmd.sh </dev/null >/tmp/labcmd.out 2>&1 &
                 pid=$!; n=0; t=0
                 # stream new output every 0.5 s; a block never runs longer than 240 s
                 while /lab/busybox kill -0 "$pid" 2>/dev/null && [ "$t" -lt 480 ]; do
                     s=$(/lab/busybox stat -c %s /tmp/labcmd.out)
                     if [ "$s" -gt "$n" ]; then /lab/busybox tail -c +"$((n+1))" /tmp/labcmd.out; n=$s; fi
                     /lab/busybox sleep 0.5; t=$((t+1))
                 done
                 if /lab/busybox kill -0 "$pid" 2>/dev/null; then
                     echo "[lab] block timed out after 240 s, killing it"; /lab/busybox pkill -9 -P "$pid"; /lab/busybox kill -9 "$pid" 2>/dev/null
                 fi
                 wait "$pid" 2>/dev/null; rc=$?
                 s=$(/lab/busybox stat -c %s /tmp/labcmd.out)
                 if [ "$s" -gt "$n" ]; then /lab/busybox tail -c +"$((n+1))" /tmp/labcmd.out; fi
                 echo "@@RC=$rc@@" ;;
        *) echo "$line" >> /tmp/labcmd.sh; echo "lab> $line" ;;
    esac
done
