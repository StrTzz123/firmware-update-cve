#!/bin/bash
# Run the unmodified vendor webroot/cgi-bin/ota-upgrade-cgi under qemu-user with a multipart body on stdin.
# usage: l2_cgi.sh <rootfs> <body.bin> <query-string> [extra bwrap args...]
# Jailed: no network / IPC / UTS namespace, host file system read-only, private /tmp and /proc.
# The vendor /etc is overlaid (so fopen("/etc/product") reads the firmware's own file) and optional
# extra arguments bind lab files over /dev/mtdN (the host has no flash).
set -u
R="$1"; BODY="$2"; Q="$3"; shift 3
CL=$(stat -c %s "$BODY")
exec bwrap --unshare-pid --unshare-user --unshare-net --unshare-ipc --unshare-uts --die-with-parent --new-session \
  --ro-bind / / --dev /dev --tmpfs /tmp --proc /proc --chdir / --ro-bind "$R/etc" /etc "$@" \
  /usr/bin/qemu-arm -L "$R" -E CONTENT_LENGTH="$CL" -E REQUEST_METHOD=POST -E QUERY_STRING="$Q" \
  -E REMOTE_ADDR=192.168.1.66 -E SERVER_SOFTWARE=busybox -E PATH=/sbin:/bin:/usr/sbin:/usr/bin \
  "$R/webroot/cgi-bin/ota-upgrade-cgi" < "$BODY"
