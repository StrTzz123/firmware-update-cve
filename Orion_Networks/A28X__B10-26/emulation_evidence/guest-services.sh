#!/bin/sh
# Use built-in firmware command tools, in the temporary guest only.
run_cli() {
    echo "[lab-cli] shell_cli $*"
    /sbin/shell_cli -d -j -f utf8 -t gbk "$@"
    rc=$?; echo
    echo "[lab-cli] rc=$rc"
}
web_status() {
    echo "[lab-cli] status $(cat /proc/uptime)"
    /sbin/web_cli exec 0 0 0 '' '' 'show http web-server'
    rc=$?; echo
    netstat -lntup
}
sleep 28
echo '[lab] mount table'
cat /proc/mounts
echo '[lab] http startup diagnostics'
ls -l /tmp/dm/.sysmac; cat /tmp/vsd/0/oam/httpd/.http_dump.txt
echo '[lab] end diagnostics'
echo '[lab-cli] help'
/sbin/shell_cli -h
web_status
run_cli -M exec 'show http web-server'
run_cli -M exec 'configure terminal'
run_cli -M config 'enable service web-server http'
sleep 4
web_status
if ! grep -qE ':(0050|01BB) .* 0A ' /proc/net/tcp /proc/net/tcp6; then
   run_cli -M exec 'configure terminal
enable service web-server http
end
'
   sleep 4
   web_status
fi
echo '[lab-cli] relevant startup messages'
grep -iE 'http|web-server|rg-upgrade|cli-server|dm_app|ssa_process|redis|init complete' /tmp/log.txt | tail -30
ls -la /tmp/vsd/0/oam/httpd /tmp/vsd/0/mng/cli/ | grep -iE 'http|\.cli_session|\.cli_event_http'
sleep 24
if ! grep -qE ':(0050|01BB) .* 0A ' /proc/net/tcp /proc/net/tcp6; then
   run_cli -M exec 'show http web-server'
   run_cli -M config 'enable service web-server'
   sleep 5
   web_status
fi
echo '[lab-cli] complete'
echo '[lab] http final diagnostics'
ls -l /tmp/dm/.sysmac; cat /tmp/vsd/0/oam/httpd/.http_dump.txt
echo '[lab] end diagnostics'
echo '[lab] guest HTTP process'
pidof httpd.elf
echo '[lab] guest upgrade processes'
pidof rg-upgrade upgrade_mgmt
echo '[lab] done'
