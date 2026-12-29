#!/bin/bash
source "$HOME/lab_runs/B09-29/out/verify/env.sh"
for trial in stock first-skip root-only; do
    if pgrep -a qemu-system | grep -F 'B09-29'; then exit 2; fi
    dir="$O/$trial"; mkdir "$dir"
    cmdline="console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 ramdisk_size=131072 panic=1"
    case "$trial" in
        first-skip) cmdline+=" initcall_blacklist=device_init_module";;
        root-only) cmdline+=" initcall_blacklist=device_init_module,pcmex_init_module";;
    esac
    cmd=(qemu-system-aarch64 -name "B09-29-verify-$trial" -machine virt,highmem=off,gic-version=2 -cpu cortex-a72 -accel tcg -smp 2 -m 1024M -nodefaults -display none -no-reboot -monitor none -serial "file:$dir/console.log" -kernel "$W/image/smg500_kernel" -initrd "$W/initrd.gz" -append "$cmdline" -nic none)
    printf '%q ' timeout -k 4s 18s "${cmd[@]}" > "$dir/command.sh"
    printf '\n' >> "$dir/command.sh"
    echo "=== $(date -Is) $trial ==="
    rc=0
    timeout -k 4s 18s "${cmd[@]}" > "$dir/qemu.log" 2>&1 </dev/null || rc=$?
    echo "$rc" > "$dir/qemu.exit"
    echo "exit=$rc"
    grep -aE 'PC is at|LR is at|Kernel panic|VFS: Mounted|mount: mounting /dev/mmcblk|Install fs|cannot run' "$dir/console.log" | head -20 || :
done
