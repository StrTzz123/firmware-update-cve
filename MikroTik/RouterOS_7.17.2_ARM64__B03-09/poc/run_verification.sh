#!/bin/bash
# Re-verify, statically and read-only, the NPK signature handling of the RouterOS
# boot-time installer.  usage: run_verification.sh [out_dir] [firmware.npk]
# Everything is written below out_dir (scratch); the firmware is never modified.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$PWD/_work/verify}"
FW="${2:-/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_03/mikrotik/routeros-7.17.2-arm64.npk}"
mkdir -p "$OUT"

echo "### 1. NPK container and TLV chain"
python3 -I "$HERE/npk_tlv.py" "$FW" "$OUT"

echo
echo "### 2. SquashFS root file system (stdlib reader) and /nova/bin/installer"
python3 -I "$HERE/sqfs.py" "$OUT/root.squashfs" "$OUT/rootfs" /nova/bin/installer \
  | grep -E "^magic|EXTRACTED|regular files"
file "$OUT/rootfs/nova/bin/installer" | sed "s#$OUT/##"

echo
echo "### 3. Direct-call graph of the installer (llvm-objdump listing)"
llvm-objdump -d --no-show-raw-insn "$OUT/rootfs/nova/bin/installer" > "$OUT/installer.asm"
echo "listing: $(wc -l < "$OUT/installer.asm") lines"
python3 -I "$HERE/callgraph.py" "$OUT/installer.asm" 0x1d990 0x1ccd0 0x1c600

echo
echo "### 4. Offline reproduction of the Ed25519 signature check"
python3 -I "$HERE/verify_signature.py" "$FW" "$OUT/rootfs/nova/bin/installer"
