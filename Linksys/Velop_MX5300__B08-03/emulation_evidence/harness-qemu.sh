#!/usr/bin/env bash
set -eu
args=()
for a; do
  case "$a" in user,id=n0,*) a="${a/user,id=n0,/user,id=n0,restrict=on,}" ;; esac
  args+=("$a")
done
printf '%q ' /usr/bin/qemu-system-arm "${args[@]}" >"$OUT/harness.argv"
printf '\n' >>"$OUT/harness.argv"
exec /usr/bin/qemu-system-arm "${args[@]}"
