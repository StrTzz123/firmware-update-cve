#!/usr/bin/env bash
# Render image/4_emulation.png (serial console of the QEMU run) and image/5_emulation.png
# (whole-application boot, Codex evidence) from the real logs.
# usage: emu_shots.sh <report_dir>
set -eu -o pipefail
RD="$1"; W="$RD/_work"; P="$RD/poc/emu"; E="$RD/emulation_evidence"; L="$P/run_console.log"
mkdir -p "$W/shots"
MS="python3 -I $P/mkshot.py"
SH="python3 $HOME/FirmwareUpdateAudit/tools/shot/shot.py"

$MS "$W/shots/s4.json" "$RD/image/4_emulation.png" \
  "QEMU full-system ARM (virt / cortex-a15 / TCG, Linux 6.1.0-50-armmp, armhf OpenJDK 17.0.19): poc/emu/run_console.log - unmodified vendor handler, serial console" \
  --hl "$L:52" --hl "$L:57" --hl "$L:60" --hl "$L:83" --hl "$L:85" --hl "$L:110" --hl "$L:113" \
  --hl "$L:122" --hl "$L:125" --hl "$L:147" --hl "$L:150" --hl "$L:159" \
  "$L:15-18" "$L:32-33" "$L:35-40" "$L:43-52" "$L:53" "$L:57" "$L:59-60" "$L:64" "$L:66" "$L:74-83" "$L:85" \
  "$L:93" "$L:101-110" "$L:112-113" "$L:118" "$L:120-125" "$L:127-128" "$L:130" "$L:138-147" "$L:149-150" \
  "$L:155" "$L:157-160" "$L:162"
$SH "$W/shots/s4.json"

$MS "$W/shots/s5.json" "$RD/image/5_emulation.png" \
  "Whole-application boot in full-system QEMU (ARM virt, armhf OpenJDK 17): emulation_evidence/app.log and boot.log - stops at licence check, no HTTP listener" \
  --hl "$E/app.log:3" --hl "$E/app.log:5" --hl "$E/app.log:9" --hl "$E/app.log:13-15" --hl "$E/boot.log:10" \
  "$E/app.log:3-15" "$E/boot.log:2-10"
$SH "$W/shots/s5.json"
rm -f "$RD"/image/*.html
