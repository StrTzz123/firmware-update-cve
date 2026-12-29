#!/usr/bin/env bash
set -euo pipefail
source out/qt242/env.sh
E=out/qt242
sha256sum _work/qt242/flash.bin > "$E/poc_flash_before_${1:-poc}.sha256"   # image after run 1 minus the 64 PoC bytes; the running guest keeps writing its TFFS
# state of the kernel flash region 0x10020000 BEFORE the PoC
{ echo "# flash.bin (emulated NOR) offset 0x20000 = guest 0x10020000, before PoC"; xxd -s 0x20000 -l 96 _work/qt242/flash.bin; } > "$E/poc_flash_before_${1:-poc}.txt"
LAB_FPGA=1 LAB_EMAC=1 NOR_RESTORE=1 NOR_SAVE=1 DELAYS='0.3 2 10 25 25 23 20 22 24' SCRIPT="$LAB/out/qt242/poc.uart" bash "$E/poc_vm.sh" "${1:-poc}"
