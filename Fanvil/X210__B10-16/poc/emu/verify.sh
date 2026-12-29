#!/bin/sh
# verify.sh - lab-only: show what the vendor updater wrote into the fake NAND.
echo "==V_BEGIN=="
echo "--- files standing in for the NAND partitions"
ls -l /dev/mtd[0-7] | grep -v '^c'
echo "--- partitions that are no longer blank (non-0xFF bytes)"
for i in 1 2 3 4 5 6 7; do printf 'mtd%d: ' $i; tr -d '\377' < /dev/mtd$i | wc -c; done
echo "--- MD-5 of the written partitions (busybox md5sum)"
md5sum /dev/mtd3 /dev/mtd5
echo "--- attacker marker inside the root1 (target bank) partition"
grep -a -c 'B10-16 PoC' /dev/mtd5
grep -a -m1 'B10-16 PoC' /dev/mtd5
echo "--- first bytes written: k1 (zImage code) and root1 (UBI# magic)"
head -c 8 /dev/mtd3 | od -An -tx1
head -c 4 /dev/mtd5 | od -An -tx1
if [ -f /lab/forged-root.bin ]; then
    echo "--- byte comparison of root1 with the uploaded rootfs payload (UBI PEB = 0x20000, EC header = first 64 B)"
    cmp -l /lab/forged-root.bin /dev/mtd5 > /tmp/cmp.txt 2>/tmp/cmp.err
    echo "differing bytes: $(wc -l < /tmp/cmp.txt)   differing bytes outside the EC headers: \
$(awk '{ o = $1 - 1; if (o % 131072 >= 64) bad++ } END { print bad + 0 }' /tmp/cmp.txt)"
    head -3 /tmp/cmp.err
fi
echo "==V_END=="
