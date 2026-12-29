#!/bin/sh
# Lab hook, executed by the unmodified /etc/init.d/custom-rc-early.sh (rcS.d/S99).
# It only starts the observer; it changes no interface and no vendor service.
stty -F /dev/ttyS1 115200 raw -echo
/data/poc-observe </dev/null >/dev/ttyS1 2>&1 &
exit 0
