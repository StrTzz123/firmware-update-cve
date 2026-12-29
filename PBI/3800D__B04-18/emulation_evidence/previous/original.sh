#!/usr/bin/env bash
# Called from commands.sh. One invocation at a time, no network or disk.
set -eu
cd "$W"
opts=(-M r2d -cpu sh7751r -m 64M -accel tcg -display none -monitor none -no-reboot -nic none)
append='console=ttySC1,115200 console=ttySC0,115200 earlyprintk=serial loglevel=8 panic=-1'
for n in target 3800D; do
    for mode in ub raw fixed; do
        [[ -z ${1:-} || $mode == "$1" ]] || continue
        p="$O/$n"
        case $mode in
            ub) load=(-kernel "$W/$n/target/kernel/vmlinux.ub");;
            raw) p+=.raw; load=(-kernel "$W/$n.raw" -device loader,addr=0xac801000,cpu-num=0);;
            fixed) p+=.fixed; load=(-device "loader,file=$W/$n.raw,addr=0x00800000,force-raw=on" -device loader,addr=0x80801000,cpu-num=0);;
        esac
        cmd=(qemu-system-sh4 "${opts[@]}" -serial "file:$p.scif0.log" -serial "file:$p.scif1.log" "${load[@]}")
        [[ $mode == fixed ]] || cmd+=(-append "$append")
        if [[ $mode == ub ]]; then
            rc=0
            timeout --kill-after=2 7 "${cmd[@]}" > "$p.qemu.log" 2>&1 || rc=$?
        else
            # Save only the first 8 KiB of diagnostic trace. Keep both complete UARTs.
            timeout -k 1 3 "${cmd[@]}" -d in_asm,guest_errors 2>&1 | { head -c 8192 > "$p.trace"; cat >/dev/null; }
            rc=${PIPESTATUS[0]}
        fi
        echo "$rc" > "$p.exit"
    done
done
