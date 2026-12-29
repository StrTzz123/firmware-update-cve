#!/bin/bash
# jail_run.sh <jail-root> [images-dir] <script-inside-jail> [args...]
# Runs a guest shell script inside the read-only trampoline jail under bwrap (own pid/net/ipc/uts namespaces,
# no host /proc: /proc in the jail is an empty tree with a writable drop_caches stand-in).
set -u
J=$1; shift
IMAGES=""; if [ -d "$1" ]; then IMAGES=$1; shift; fi
exec bwrap --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts \
  --die-with-parent --new-session --uid 0 --gid 0 --ro-bind "$J" / --dev /dev --tmpfs /tmp --tmpfs /run \
  --bind "$J/proc" /proc ${IMAGES:+--ro-bind "$IMAGES" /images} \
  --setenv PATH /sbin:/usr/sbin:/bin:/usr/bin --setenv HOME /root --chdir / \
  -- /xh /bin/busybox sh "$@"
