#!/usr/bin/env bash
# B12-20 boot-chain facts behind the persistence impact (read-only, real command output).
# Usage: bash poc/emu/bootchain_check.sh   (needs _work/sdcard.img from extract.sh)
set -uo pipefail
R=$(cd "$(dirname "$0")/../.." && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
cd "$R"
echo '$ head -c 1572864 _work/sdcard.img > _work/bootloader.bin   # first 1.5 MiB: SPL + U-Boot + u-boot.dtb'
head -c 1572864 _work/sdcard.img > _work/bootloader.bin
echo '$ python3 -I poc/emu/ivt.py    # i.MX HAB IVT header at image offset 0x8000'
"$PY" -I poc/emu/ivt.py _work/bootloader.bin
echo '$ strings -a _work/bootloader.bin | grep -c -e "Verified OK" -e "error: configuration hash mismatch"   # FIT-signature strings (0 = absent)'
strings -a _work/bootloader.bin | grep -c -e 'Verified OK' -e 'error: configuration hash mismatch' || true
echo '$ strings -a _work/bootloader.bin | grep -E "^(U-Boot 20[0-9]{2}[.][0-9]+ [(]|boot_fit=|mmcroot=|mmcargs=)"'
strings -a _work/bootloader.bin | grep -E '^(U-Boot 20[0-9]{2}[.][0-9]+ [(]|boot_fit=|mmcroot=|mmcargs=)'
echo '$ strings -a _work/bootloader.bin | grep -E "^mmcboot="'
strings -a _work/bootloader.bin | grep -E '^mmcboot='
