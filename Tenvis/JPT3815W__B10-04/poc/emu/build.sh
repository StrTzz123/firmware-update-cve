#!/bin/bash
# Build the lab pieces.  The vendor rootfs is NOT modified (see extract.sh); these are extra files:
#   netinit   (Go, mipsle)      Malta NIC setup in the initramfs
#   watch     (Go, mipsle)      observer / attacker HTTP server
#   labdev.so (C, mipsel)       LD_PRELOAD device model: NVRAM/GPIO/watchdog ioctls, stand-in MTD
#   pack/forged_ok.bin, pack/forged_bad.bin, pack/expected.json   (see ../forge.py)
set -euo pipefail
cd "$(dirname "$0")" && . ./env.sh
export GOTELEMETRY=off GOENV=off GOOS=linux GOARCH=mipsle GOMIPS=softfloat CGO_ENABLED=0
go build -trimpath -ldflags='-s -w' -o "$W/netinit" "$EMU/netinit.go"
go build -trimpath -ldflags='-s -w' -o "$W/watch" "$EMU/watch.go"
CFLAGS=(--target=mipsel-linux-gnu -march=mips32 -mabi=32 -fPIC -G0 -O2 -fno-stack-protector -ffreestanding -fno-builtin -DIDLE_RESET -DIDLE_KEYS)
clang "${CFLAGS[@]}" -c "$EMU/devices_poc.c" -o "$W/poc.o"
ld.lld -shared -m elf32ltsmip --hash-style=sysv -soname labdev.so -o "$W/labdev.so" "$W/poc.o" "$ROOT/lib/libdl.so.0"
file "$W/netinit" "$W/watch" "$W/labdev.so" | sed 's/^/built: /'
"$PY" -I "$REPORT/poc/forge.py" "$ROOT/bin/goahead" "$W/IPC_TVS_V2.7.24.bin" "$PACK"
