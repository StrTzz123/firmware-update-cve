#!/usr/bin/env bash
set -eu
"$P" "$O/boot_mips.py" "$1" 24Kf --secs "$2" --image "$3" --late --observe --http --trace in_asm,unimp,guest_errors,invalid_mem --extra="-bios $W/mask.bin -device loader,file=$W/status.be,addr=0x01ffc008,force-raw=on -device loader,file=$W/read.bin,addr=0x1900000,force-raw=on -device loader,file=$W/$4,addr=0x1000000,force-raw=on" >"$O/$1_run.log" 2>&1
