#!/bin/sh
# B09-02 PoC, Level 2: runs inside the jail under the vendor bash (ARM, qemu-arm) as root.
# For every "<image>:<WTI.unit variant>" argument it does what the device's main program does after
# an upload:   system("/bin/brmd5 /tmp/ramdisk1/name.binary")   and then looks at the marker files.
#   /tmp/parseOK.txt   -> accepted, the image is renamed to image.binary1 and flashed by /etc/firm.sh
#   /tmp/parseFAIL.txt -> rejected ("File failed MD5 unpacking, aborting.")
PATH=/sbin:/usr/sbin:/bin:/usr/bin; export PATH
echo "# guest: $(uname -m) / $(cat /etc/angstrom-version 2>/dev/null | tr -s '\n' ' ') user=$(id -un) uid=$(id -u)"
echo "# vendor checker : /bin/brmd5     sha256 $(sha256sum /emu/real/bin/brmd5 | cut -c1-64)"
echo "# vendor debug   : /bin/brmd5_dbg sha256 $(sha256sum /emu/real/bin/brmd5_dbg | cut -c1-64) (shipped in this firmware)"
echo "# /etc/WTI.unit as shipped in the ramdisk (before the main program rewrites it at start-up):"
sed 's/^/#     /' /emu/unit/stock
for case_ in "$@"; do
    name=${case_%%:*}; unit=${case_#*:}
    rm -rf /tmp/parseOK.txt /tmp/parseFAIL.txt /tmp/unittypeextract.txt /tmp/versionBYPASS.txt
    mkdir -p /tmp/ramdisk1
    /bin/cp -f "/emu/img/$name.img" /tmp/ramdisk1/name.binary
    [ "$unit" = "stock" ] && /bin/cp -f /emu/unit/stock /etc/WTI.unit || /bin/cp -f "/emu/unit/$unit" /etc/WTI.unit
    echo
    echo "=== case: $(basename "$name") with /etc/WTI.unit=$unit ==="
    echo "\$ cat /etc/WTI.unit"; sed 's/^/    /' /etc/WTI.unit
    echo "\$ ls -l /tmp/ramdisk1/name.binary"; ls -l /tmp/ramdisk1/name.binary | awk '{print "    " $5 " bytes  " $NF}'
    echo "\$ /bin/brmd5 /tmp/ramdisk1/name.binary"
    /bin/brmd5 /tmp/ramdisk1/name.binary
    rc=$?
    echo "brmd5 exit code: $rc"
    for f in /tmp/parseOK.txt /tmp/parseFAIL.txt; do
        [ -e "$f" ] && echo "$f: PRESENT" || echo "$f: absent"
    done
    echo "/tmp/unittypeextract.txt: [$(cat /tmp/unittypeextract.txt 2>/dev/null)]"
    if [ -e /tmp/parseOK.txt ]; then echo "VENDOR VERDICT: ACCEPTED (would be renamed to image.binary1 and flashed)"
    elif [ -e /tmp/parseFAIL.txt ]; then echo "VENDOR VERDICT: REJECTED (parseFAIL.txt -> 'File failed MD5 unpacking, aborting.')"
    else echo "VENDOR VERDICT: no marker file"; fi
    if [ "${B09_DEBUG:-1}" = 1 ]; then
        echo "--- same image, vendor debug build /bin/brmd5_dbg (prints each check) ---"
        rm -rf /tmp/parseOK.txt /tmp/parseFAIL.txt /tmp/unittypeextract.txt
        /bin/cp -f "/emu/img/$name.img" /tmp/ramdisk1/name.binary
        /bin/brmd5_dbg /tmp/ramdisk1/name.binary
        echo "brmd5_dbg exit code: $?"
    fi
done
/bin/cp -f /emu/unit/stock /etc/WTI.unit
echo "=== B09-02 L2 DONE ==="
exit 0
