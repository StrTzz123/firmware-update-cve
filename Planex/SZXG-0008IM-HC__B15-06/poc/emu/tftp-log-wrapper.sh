#!/bin/sh
# B15-06 lab: installed as /usr/bin/tftp in the emulated guest (it replaces the busybox symlink only).
# It prints the exact command line the vendor updater runs to the serial console and then execs the
# firmware's own busybox tftp applet, unmodified.
echo "[lab] vendor updater executed: tftp $*" > /dev/console
exec /bin/busybox tftp "$@"
