#!/bin/sh
# Lab shim, first in PATH of the PoC driver only. The updater ends every attempt with
# "/tmp/bin/reboot.sh &" -> "reboot -f"; here the call is logged and swallowed so the VM
# stays up for the next test. No vendor file is changed.
echo "[lab] reboot intercepted (called as: $0 $*)"
exit 0
