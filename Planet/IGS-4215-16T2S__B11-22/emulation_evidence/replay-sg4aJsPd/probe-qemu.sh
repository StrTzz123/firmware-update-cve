#!/bin/bash
set -eu
args=()
for arg in "$@"; do
  case "$arg" in
    user,model=pcnet,*) arg="$arg,restrict=on" ;;
  esac
  args+=("$arg")
done
printf '%q ' /usr/bin/qemu-system-mips "${args[@]}" >>"$O/harness-qemu.cmd"
printf '\n' >>"$O/harness-qemu.cmd"
echo "$$" >"$W/harness.pid"
exec /usr/bin/qemu-system-mips "${args[@]}"
