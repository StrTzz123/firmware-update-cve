#!/usr/bin/env bash
# B07-24 (Ricoh SP C261SF/C260SFL, firmware V1.25): function-level emulation of the
# vendor firmware-update path with Unicorn (user-mode component emulation).
#
#   usage: run_unicorn.sh <main.bin> <1.25.brn> <outdir>
#
#   main.bin  application image decompressed from 1.25.brn
#             (brn_tool.py extract <1.25.brn> <dir>  ->  <dir>/main.bin)
#   1.25.brn  the vendor image (only its bytes are read: flash model + checksums)
#
# Four attacker streams are built with brn_tool.py and fed to the unmodified
# vendor functions (see emu_update_firmware.py for what is modelled):
#   A  wrong checksum, target = boot-ROM area      -> must be rejected
#   B  correct additive sum, target 0xF8000000     -> boot-ROM area programmed
#   C  correct additive sum, target 0xF8020000     -> application area programmed
#   D  type 0xD1, load address 0x02800000          -> section copied to RAM and executed
set -euo pipefail
MAIN=$(readlink -f "$1")
BRN=$(readlink -f "$2")
OUT=$(readlink -m "$3")
HERE=$(cd "$(dirname "$0")" && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
mkdir -p "$OUT"
T="$HERE/brn_tool.py"
E="$HERE/emu_update_firmware.py"

"$PY" -I "$T" mkpayload "$OUT/payload.bin"
"$PY" -I "$T" mkcode "$OUT/code.bin"
"$PY" -I "$T" forge "$OUT/A_bad_checksum.bin"    --data "$OUT/payload.bin" --target 0xF8000000 --id 0xAA --sum bad
"$PY" -I "$T" forge "$OUT/B_forged_bootrom.bin"  --data "$OUT/payload.bin" --target 0xF8000000 --id 0xAA --sum ok
"$PY" -I "$T" forge "$OUT/C_forged_app.bin"      --data "$OUT/payload.bin" --target 0xF8020000 --id 0xAA --sum ok
"$PY" -I "$T" forge "$OUT/D_ram_exec.bin"        --data "$OUT/code.bin" --type 0xD1 --load 0x02800000 --id 0xD1 --sum ok

for s in A_bad_checksum B_forged_bootrom C_forged_app; do
  timeout 120 "$PY" -I "$E" "$MAIN" "$BRN" "$OUT/$s.bin" > "$OUT/$s.log" 2>&1 || echo "exit status $?" >> "$OUT/$s.log"
done
timeout 120 "$PY" -I "$E" "$MAIN" "$BRN" "$OUT/D_ram_exec.bin" --ram-exec > "$OUT/D_ram_exec.log" 2>&1 || echo "exit status $?" >> "$OUT/D_ram_exec.log"
grep -H -E '^\[result\]|\[trace\]' "$OUT"/*.log | sed "s#$OUT/##"
