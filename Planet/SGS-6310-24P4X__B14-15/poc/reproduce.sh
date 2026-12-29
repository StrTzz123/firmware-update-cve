#!/usr/bin/env bash
# Reproduce the PoC: unpack -> craft images -> run the vendor check code under Unicorn.
# Usage: bash reproduce.sh <FW-SGS-6310-24P4X_2.2.0F_118865.zip> <scratch_dir> [evidence_dir]
# Needs: 7z, python3 with unicorn (on the analysis server: ~/.conda/envs/iotverify/bin/python).
set -euo pipefail
ZIP=$1; WORK=$2; EVID=${3:-}
PY=${PYTHON:-$HOME/.conda/envs/iotverify/bin/python}
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p "$WORK" "$EVID"
run() { echo "\$ $*"; "$@"; echo; }

run "$PY" -I -u "$HERE/unpack_bdco.py" "$ZIP" "$WORK"
BIN=$(ls "$WORK"/unzip/*.bin)
run "$PY" -I -u "$HERE/craft_images.py" "$BIN" "$WORK/images"
run "$PY" -I -u "$HERE/emu_fw_check.py" "$WORK/payload/firmware.bin" "$WORK/images" --json "$WORK/emu_results.json"
if [[ -n $EVID ]]; then
  "$PY" -I - "$WORK" "$EVID" <<'EOF'
import hashlib, sys, zlib
from pathlib import Path
work, evid = Path(sys.argv[1]), Path(sys.argv[2])
out = ["# static cross-checks (python hashlib / zlib over the unpacked flash image)", ""]
for f in sorted((work / "images").glob("*.bin")):
    b = f.read_bytes()
    tail = b[-64:]
    shown = tail.decode("ascii") if all(48 <= c <= 57 or 97 <= c <= 102 for c in tail) else "<not lowercase hex>"
    out.append(f"{f.name:26s} size={len(b):8d} sha256(file[:-64])={hashlib.sha256(b[:-64]).hexdigest()} "
               f"tail64={shown}")
for n in sorted((work / "rar").glob("*.rar")):
    out.append(f"rar chunk {n.name}: crc32={zlib.crc32(n.read_bytes()):08x}")
(evid / "static_crosscheck.txt").write_text("\n".join(out) + "\n")
EOF
fi
