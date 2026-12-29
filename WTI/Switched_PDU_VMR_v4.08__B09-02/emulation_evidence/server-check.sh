#!/bin/sh
# Observe the unmodified runlevel scripts first. Do not interact with the login console.
sleep 5
snapshot early
sleep 30
snapshot sysv
sleep 3
if /bin/busybox pidof server >/dev/null 2>&1; then
    echo '[lab] server already present'
else
    echo '[lab] separate service start of /bin/server'
    ( /bin/server; rc=$?; echo "[lab] /bin/server exited rc=$rc" ) &
fi
sleep 10
snapshot server
sleep 12
snapshot final
sleep 5
echo '===DONE==='
