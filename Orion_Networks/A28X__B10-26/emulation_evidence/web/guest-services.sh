#!/bin/sh
# Use the firmware's own CLI to request Web startup only in the RAM guest.
run_cli() {
    echo "[lab-cli] shell_cli $*"
    /sbin/shell_cli "$@"
    echo "[lab-cli] rc=$?"
}
sleep 34
echo "[lab-cli] $(cat /proc/uptime) before"
run_cli -j 'show http web-server'
run_cli -j 'configure terminal'
run_cli -m 'configure terminal
enable service web-server http
end'
sleep 5
run_cli -j 'show http web-server'
netstat -lntup
sleep 15
if ! grep -qE ':(0050|01BB) .* 0A ' /proc/net/tcp /proc/net/tcp6; then
    echo '[lab-cli] initial startup has not yielded a web listener'
    run_cli -j 'configure terminal
enable service web-server
end'
    sleep 4
    run_cli -j 'show http web-server'
    netstat -lntup
fi
echo '[lab-cli] complete'
