#!/usr/bin/env bash
set -eu
args=()
while (( $# > 0 )); do
    case "$1" in
        -nic) args+=(-nic "$2,restrict=on"); shift 2 ;;
        -serial)
            sock=${2#unix:}; sock=${sock%%,*}
            args+=(-chardev "socket,id=labserial,path=$sock,server=on,wait=off,logfile=$RUNOUT/harness-console.log" -serial chardev:labserial)
            shift 2 ;;
        *) args+=("$1"); shift ;;
    esac
done
printf '%q ' /usr/bin/qemu-system-mips "${args[@]}" > "$RUNOUT/harness-qemu.txt"
echo >> "$RUNOUT/harness-qemu.txt"
exec /usr/bin/qemu-system-mips "${args[@]}"
