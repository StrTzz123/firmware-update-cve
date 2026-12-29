#!/bin/sh
# matrix.sh <output dir of run_emulation.sh>
#
# Prints, for each captured case R1..R8, the lines that decide the outcome -- straight grep
# output of the capture files, nothing is edited or re-typed.  Its output is saved as
# <output dir>/matrix.txt and shown in image/5_emulation.png:
#
#     sh poc/emu/matrix.sh poc/emu/output > poc/emu/output/matrix.txt
cd "$1" || exit 1
for f in R[1-8]-*.txt; do
    echo "--- $f"
    grep -o -E -e 'Secure-keys=[0-9], archive [^,]+' \
              -e 'Allowing unsigned firmware update[^.]*\.' \
              -e 'Firmware update lacks valid signature' \
              -e 'Firmware hash mismatch' \
              -e 'Firmware (calculated|expected) hash: .*' \
              -e 'Execute firmware update returned [0-9]+' \
              -e '^### /run after: .*' \
              -e '^### /var/run/pwned_marker: not created' \
              -e '^###   > .*' "$f"
done
