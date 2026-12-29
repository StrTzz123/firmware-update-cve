#!/bin/sh
collect() {
    section=$1
    shift
    "$@" > /tmp/.b05-snapshot 2>&1
    rc=$?
    echo
    echo "===B05-07:$section:BEGIN==="
    cat /tmp/.b05-snapshot
    echo "===B05-07:END:$rc==="
}
sleep 5
collect uptime1 cat /proc/uptime
collect ps1 ps
collect netstat1 netstat -lntup
sleep 13
collect uptime cat /proc/uptime
collect mounts cat /proc/mounts
collect modules cat /proc/modules
collect ps ps
collect interfaces ifconfig -a
collect netstat netstat -lntup
collect tcp cat /proc/net/tcp
collect udp cat /proc/net/udp
collect data ls -la /data
collect version ls -l /home/arm_version_file
echo '===B05-07:READY==='
sleep 12
collect finaltime cat /proc/uptime
collect finalps ps
collect finalnet netstat -lntup
case "$(cat /lab/mode)" in
    cold|minimal)
        sleep 22
        collect later_time cat /proc/uptime
        collect later_ps ps
        collect later_net netstat -lntup
        collect later_version ls -l /home/arm_version_file
        if [ "$(cat /lab/mode)" = cold ]; then sleep 32; fi
        collect end_time cat /proc/uptime
        collect end_ps ps
        collect end_net netstat -lntup
        collect end_data ls -la /data
        collect end_version ls -l /home/arm_version_file
        ;;
esac
echo '===B05-07:DONE==='
