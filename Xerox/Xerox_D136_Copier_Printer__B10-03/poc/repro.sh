#!/bin/bash
# B10-03 - clean-state reproduction of the PoC for the Xerox D136 (software 35.02.21).
#
# usage (from the report_dir):   bash poc/repro.sh /path/to/Xerox_DCopier...zip <workdir>
#   e.g.  bash poc/repro.sh /path/Xerox_D136_CopierPrinterSW_35_02_21.zip _work/repro
#
# Needs only the Python standard library for steps 1-2, the conda env `iotverify`
# (capstone + unicorn) for steps 3 and 5.  Everything is written inside <workdir>.
# The firmware file is opened read-only; nothing is executed natively: the vendor code runs in Unicorn.
set -eu
ZIP="$1"
W="$2"
P="$(cd "$(dirname "$0")/.." && pwd)"
PY="$HOME/.conda/envs/iotverify/bin/python"
BIN="$W/D136CP_XC_350221_171006.bin"
mkdir -p "$W"

echo "## 1. unpack (python3 -I poc/unpack.py)"
python3 -I "$P/poc/unpack.py" "$ZIP" "$W"

echo
echo "## 2. static string evidence (python3 -I poc/verify_static.py) against poc/evidence_static_strings.txt"
if python3 -I "$P/poc/verify_static.py" "$W" | diff - "$P/poc/evidence_static_strings.txt" > "$W/static.diff"; then
  echo "identical"
else
  echo "DIFFERENT - see $W/static.diff"; exit 3
fi

echo
echo "## 3. boot gate context (capstone) against poc/evidence_gate_context.txt"
"$PY" -I "$P/poc/gate_context.py" "$W/rom-fff00000.bin" > "$W/gate_context.txt"
if diff "$W/gate_context.txt" "$P/poc/evidence_gate_context.txt" > "$W/gate.diff"; then
  echo "identical"; command grep -A6 'call sites' "$W/gate_context.txt"
else
  echo "DIFFERENT - see $W/gate.diff"; exit 3
fi

echo
echo "## 4. forge the package (python3 -I poc/forge_package.py)"
python3 -I "$P/poc/forge_package.py" "$BIN" "$W/forged.bin" | tee "$W/forge.txt"

echo
echo "## 5. run the vendor boot-ROM gate on the shipped package and on the forged one (Unicorn, PPC32 BE)"
"$PY" -I "$P/poc/emu_minios_dlid.py" "$BIN" > "$W/transcript.txt"
"$PY" -I "$P/poc/emu_minios_dlid.py" "$W/forged.bin" > "$W/transcript_forged.txt"
if cmp -s "$W/transcript.txt" "$P/poc/evidence_emulation.txt"; then
  echo "transcript of the shipped package == poc/evidence_emulation.txt"
else
  echo "transcript DIFFERS from poc/evidence_emulation.txt"; diff "$W/transcript.txt" "$P/poc/evidence_emulation.txt" || true; exit 4
fi
if tail -n +8 "$P/poc/evidence_forged.txt" | cmp -s - "$W/transcript_forged.txt"; then
  echo "transcript of the forged package == poc/evidence_forged.txt (lines 8-end)"
else
  echo "transcript DIFFERS from poc/evidence_forged.txt"; exit 4
fi

echo
echo "## verdict lines (vendor code deciding on the dlID record)"
command grep -E '^\[|stop  \|' "$W/transcript.txt"
command grep -E '^\[|stop  \||image \|' "$W/transcript_forged.txt"
