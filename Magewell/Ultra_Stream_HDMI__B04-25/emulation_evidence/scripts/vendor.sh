#!/bin/bash
source out/scripts/env.sh
guard_vm
native=(qemu-system-arm -M virt,highmem=off -cpu cortex-a7 -m 512 -smp 1 -nographic -monitor none -serial stdio -no-reboot -nic none
  -kernel "$W/e/kernel@1" -initrd "$W/e/ramdisk@1" -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=8 rdinit=/init mw_total_mem=512 mw_os_mem=352')
{ date -Is; printf '%q ' timeout -k 4 20 "${native[@]}"; echo; } > "$O/vendor-run.txt"
rc=0
timeout -k 4 20 "${native[@]}" </dev/null > "$O/vendor-console.log" 2>"$O/vendor-stderr.log" || rc=$?
{ date -Is; echo "exit=$rc"; wc -c "$O/vendor-console.log"; project_vms; } >> "$O/vendor-run.txt"
guard_vm
cat "$O/vendor-run.txt" "$O/vendor-stderr.log"
