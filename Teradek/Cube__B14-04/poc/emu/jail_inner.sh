#!/bin/bash
# B14-04 PoC, Level 2, step 2b: runs as PID 1 of the private namespaces
# (uid 0 mapped to the invoking user; user + mount + pid + net namespaces; everything mounted here vanishes on exit).
#   invoked by jail_run.sh:  jail_inner.sh <jail root> <official|attack|tampered> (uid 0 mapped to the invoking user; user+mount+pid+net namespaces).
set -u
R="$1"; img="$2"
mkdir -p "$R/proc" "$R/dev" "$R/tmp" "$R/data" "$R/var/run" "$R/home/www"
mount --rbind /proc "$R/proc"
mount --rbind /dev "$R/dev"
mount -t tmpfs tmpfs "$R/tmp"
mount -t tmpfs tmpfs "$R/data"
mount -t tmpfs tmpfs "$R/var/run"
# idle-device state as upgrade_prepare() leaves it (fw_upgrade --setup-only): status "ready", empty log
echo ready > "$R/data/upgrade.status"; : > "$R/data/upgrade.log"
exec chroot "$R" /bin/sh /emu/case.sh "$img"
