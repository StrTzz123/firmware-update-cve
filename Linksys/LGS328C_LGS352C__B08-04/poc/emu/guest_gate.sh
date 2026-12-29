#!/bin/sh
# B08-04 PoC, level 1 (full-system QEMU). Started in the background by /lab/init and
# replayed inside the booted vendor userland (Realtek SDK 3.2.0, MIPS32 BE, uClibc).
#
# The lines marked "device step n" are the command strings that the vendor Mercury.snos
# passes to popen() in SNUpgradeFileCheck (0x1bcb930), taken byte for byte from .rodata
# 0x02629708 .. 0x026299d8 (the C code substitutes the uploaded file name and the model
# for %s). The flashing step that follows a successful check is NOT executed: the
# emulated Malta board has no NAND (no /dev/mtd*).
#
# /lab/orig.imag                  unmodified vendor image (control)
# /lab/tampered_stale_crc.imag    modified tar, CRC fields left untouched (control)
# /lab/tampered.imag              modified tar + CRC32 fields recomputed (the forged image)
sleep 20
MODEL=LGS328C
echo "@@GATE-BEGIN"
echo "== [1] emulated device"
echo "\$ uname -a"; uname -a
echo "\$ grep -E '^(Name|Uid|Gid):' /proc/self/status"; grep -E '^(Name|Uid|Gid):' /proc/self/status
echo "\$ cat /etc/version"; cat /etc/version
echo "\$ ls -l /bin/CreateImage"; ls -l /bin/CreateImage | cat
echo "\$ netstat -lnt | grep -E ':(8000|8088)'"; netstat -lnt 2>/dev/null | grep -E ':(8000|8088) '
echo "\$ cat /etc/passwd"; cat /etc/passwd
echo "\$ cksum /lab/orig.imag /lab/tampered_stale_crc.imag /lab/tampered.imag"
cksum /lab/orig.imag /lab/tampered_stale_crc.imag /lab/tampered.imag
rm -f /tmp/forged_marker.txt

for f in orig.imag tampered_stale_crc.imag tampered.imag; do
    echo
    echo "== [2] upgrade upload '$f'"
    cp /lab/$f /tmp/app/$f
    # device step 1 (0x02629708)
    echo "\$ mv '/tmp/app/$f' /tmp/upgrade   (after rm -r /tmp/upgrade; mkdir /tmp/upgrade)"
    rm -rf /tmp/upgrade; mkdir /tmp/upgrade; mv "/tmp/app/$f" /tmp/upgrade
    # device step 2 (0x026297fc)
    echo "\$ CreateImage -g '07600001' -d '/tmp/upgrade/$f' -o /tmp/upgrade 2> /dev/null"
    CreateImage -g '07600001' -d "/tmp/upgrade/$f" -o /tmp/upgrade 2> /dev/null
    echo "[device step 2] exit code: $?"
    # device step 3 (0x02629868)
    echo -n "[device step 3] magic number line: '"
    echo -n "$(cat /tmp/upgrade/file_info.txt 2> /dev/null  | grep 'magic number' | awk 'FS=" "{print $3}')"
    echo "'"
    if [ ! -s /tmp/upgrade/file_info.txt ]; then
        echo "[device step 3] file_info.txt missing -> SNUpgradeFileCheck returns failure, nothing is extracted"
        continue
    fi
    # device step 5 (0x0262991c)
    echo "\$ cd /tmp/upgrade; tar -xf BKS-RTL93xx.image; rm BKS-RTL93xx.image"
    (cd /tmp/upgrade; tar -xf BKS-RTL93xx.image; rm BKS-RTL93xx.image)
    # device step 6 (0x02629960)
    echo -n "[device step 6] package type (1 = firmware, 3 = config): "
    if [ -e /tmp/upgrade/current_config ];then echo 3 ;else if [ -e /tmp/upgrade/image ];then echo 1 ;else echo 2 ;fi;fi;
    echo "\$ ls -l /tmp/upgrade/image"; ls -l /tmp/upgrade/image | cat
    echo "\$ sed -n '4,\$p' /tmp/upgrade/image/supportlist.txt   # last line of the package's own support list"
    sed -n '4,$p' /tmp/upgrade/image/supportlist.txt
    # device step 7 (0x026299d8), once with the real model and once with a made-up one
    echo "\$ cd /tmp/upgrade/image;./iss_imagecheck.sh $MODEL"
    echo -n "[device step 7] result (0 = supported, 1 = rejected): "
    (cd /tmp/upgrade/image;./iss_imagecheck.sh $MODEL)
    echo "\$ cd /tmp/upgrade/image;./iss_imagecheck.sh NOT-A-LINKSYS-BOARD"
    echo -n "[device step 7] result (0 = supported, 1 = rejected): "
    (cd /tmp/upgrade/image;./iss_imagecheck.sh NOT-A-LINKSYS-BOARD)
    echo "\$ cat /tmp/forged_marker.txt"; cat /tmp/forged_marker.txt 2>&1
done
echo "@@GATE-END"
