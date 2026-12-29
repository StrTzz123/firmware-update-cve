#!/usr/bin/env bash
# B10-25 (BDCOM 3310B EPON ONU, BD_3314): unpack, craft images, run the vendor Boot ROM code under Unicorn,
# and re-verify the static facts.  The vendor file is only read.
#
#   bash poc/reproduce.sh <vendor.bin> <scratch_dir> [evidence_dir]
#
# Needs: ~/.conda/envs/iotverify/bin/python (unicorn 2.1.4, capstone 5). Takes about 3 minutes.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
V=$(realpath "$1")
S=$(realpath -m "$2")
E=$(realpath -m "${3:-$HERE/evidence}")
PY=${PY:-$HOME/.conda/envs/iotverify/bin/python}
export PYTHONDONTWRITEBYTECODE=1
mkdir -p "$S" "$E"
cd "$S"
echo "== unpack (vendor decoder 0x8400D0D4) =="
"$PY" -I "$HERE/unpack_bdco.py" "$V" "$S" | tee "$E/unpack.log"
echo "== craft test images =="
"$PY" -I "$HERE/craft_images.py" "$V" "$S/unpacked" "$S/images" | tee "$E/craft.log"
echo "== Boot ROM loader load_image() 0x8400AB60 under Unicorn =="
"$PY" -I "$HERE/emu_loader.py" "$S/unpacked/bootstrap.bin" "$S/images" --json "$E/emu_loader.json" | tee "$E/emu_loader.log"
echo "== Boot ROM update check 0x8401F4E0 under Unicorn =="
"$PY" -I "$HERE/emu_typecheck.py" "$S/unpacked/bootstrap.bin" "$S/unpacked/rom.bin" --json "$E/emu_typecheck.json" | tee "$E/emu_typecheck.log"
echo "== static verification =="
"$PY" -I "$HERE/verify_static.py" "$V" "$S/unpacked" --disasm "$E/bootrom_disasm.txt" | tee "$E/static_verify.txt"
echo "== done: evidence in $E (scratch $S can be deleted) =="
