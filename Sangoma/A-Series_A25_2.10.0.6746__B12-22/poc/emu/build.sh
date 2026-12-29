#!/usr/bin/env bash
# Rebuild the diagnostic image copies used for the QEMU Malta boot (methods taken from the recorded run;
# every derived file is written under $W only; sample.fw is never modified).
set -euo pipefail
E="$1"; S="$E/scripts"; W="$E/w"; O="$E/out"; P="$HOME/.conda/envs/iotverify/bin/python"
export W O   # the recorded patch scripts read their paths from the environment
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$E/tmp" TMP="$E/tmp" TEMP="$E/tmp"
cd "$E"
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
sha256sum sample.fw | tee "$O/sample.sha256"
{
  date -Is; uname -srm; file sample.fw w/image.bin; qemu-system-mips --version | head -1; clang --version | head -1
} > "$O/environment.txt" 2>&1
# 1) boot ROM stub: maps the absent 0xff400000 peripheral window onto RAM and masks the Malta PIC
clang -target mips-linux-gnu -march=mips32 -EB -c "$S/refill.S" -o "$W/refill.o"
llvm-objcopy --only-section=.text -O binary "$W/refill.o" "$W/refill.bin"
clang -target mips-linux-gnu -march=mips32 -EB -DMASK_MALTA_PIC -c "$S/refill.S" -o "$W/mask.o"
llvm-objcopy --only-section=.text -O binary "$W/mask.o" "$W/mask.bin"
printf '\000\000\000\002' > "$W/status.be"
# 2) staged patches on a COPY of the decoded VxWorks image
"$P" -I "$S/mmio.py"        > "$O/mmio.txt"
"$P" -I "$S/diagnostic.py"  > "$O/diagnostic.txt"
"$P" -I "$S/spi.py"         > "$O/spi.txt"
# 3) read-only flash reader stub + 8 MiB NOR model assembled from the real update payload
clang -target mips-linux-gnu -march=mips32 -EB -c "$S/flashread.S" -o "$W/read.o"
llvm-objcopy --only-section=.text -O binary "$W/read.o" "$W/read.bin"
"$P" -I "$S/flash.py"       > "$O/flash.txt"
"$P" -I "$S/extended.py"    > "$O/extended.txt"
(cd "$W" && sha256sum image.bin backup.rfs refill.bin mask.bin read.bin status.be mmio.bin diagnostic.bin spi.bin nor.bin flash-test.bin extended.bin) > "$O/build-check.txt"
echo BUILD_OK
