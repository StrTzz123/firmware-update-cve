#!/usr/bin/env bash
# Run one isolated full-system VM in the foreground. No guest disk, file share or NIC.
set -euo pipefail
cd "$RUN"
tag=$1
limit=$2
shift 2
exec 8>"$W/vm.lock"
flock -w 180 8
while pgrep -a qemu-system | grep -F -- "$RUN/" >/dev/null; do
    echo "$(date -Is) waiting for existing QEMU process(es)" >>"$O/wait.log"
    sleep 5
done
bootargs="console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=8 ignore_loglevel panic=-1 systemd.show_status=1 systemd.log_target=console systemd.log_color=0"
args=(qemu-system-aarch64 -name "B14-29-$tag" -machine virt,gic-version=3 -cpu cortex-a53 -accel tcg -smp 4 -m 2048 -nodefaults -display none -monitor none -serial stdio -nic none -no-reboot -kernel "$W/Image" -append "$bootargs" "$@")
{
 date -Is
 printf '%q ' timeout --kill-after=6s "${limit}s" "${args[@]}"
 printf '\n'
} >"$O/$tag.run"
exitcode=0
timeout --kill-after=6s "${limit}s" "${args[@]}" </dev/null >"$O/$tag.log" 2>"$O/$tag.stderr" || exitcode=$?
{
  echo "exit=$exitcode"
  date -Is
  pgrep -a qemu-system | grep -F -- "$RUN/" || echo 'No matching B14-29 qemu-system process'
} >>"$O/$tag.run"
cat "$O/$tag.run" "$O/$tag.stderr"
tail -30 "$O/$tag.log"
