#!/bin/bash
set -eu
argv=()
for x; do
    case "$x" in user,id=n0,*) x="${x/user,id=n0,/user,id=n0,restrict=on,ipv6=off,}";; esac
    argv+=("$x")
done
printf '%s\n' "$$" >> "$B10_OUT/harness.pids"
printf '%q ' /usr/bin/qemu-system-arm -name B10-17-harness "${argv[@]}" >> "$B10_OUT/harness.argv"
echo >> "$B10_OUT/harness.argv"
exec /usr/bin/qemu-system-arm -name B10-17-harness "${argv[@]}"
