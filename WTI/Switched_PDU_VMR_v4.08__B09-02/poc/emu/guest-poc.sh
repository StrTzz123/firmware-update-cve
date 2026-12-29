#!/bin/sh
# B09-02 lab stage (/lab/poc): started by /lab/init before the vendor init; runs as root on the
# vendor userland (Angstrom 2012.12) inside qemu-system-arm and writes to the serial console.
#   /lab/mode = verify       -> run the UNMODIFIED vendor checker /bin/brmd5 on the staged images, then
#                               hand an accepted incremental package to /bin/wtinwcon incrementalupgrade
#   /lab/mode = forged-boot  -> the rootfs of this VM was unpacked from the forged image: show the
#                               attacker's cron payload running
export PATH=/sbin:/bin:/usr/sbin:/usr/bin
mode=$(cat /lab/mode 2>/dev/null)
sleep 30
echo "===B09-02 TEST START ($mode)==="
echo "[lab] kernel $(uname -srm); pid 1 = $(cat /proc/1/comm 2>/dev/null); lab user $(id -un) uid=$(id -u)"
echo "[lab] /bin/brmd5 sha256 $(sha256sum /bin/brmd5 | cut -c1-64)"
if [ "$mode" = forged-boot ]; then
    echo "[lab] rootfs of this VM was unpacked from the forged image (sha256 $(cut -c1-64 /lab/img.sha256))"
    echo "[lab] attacker-added line in /etc/crontab:"; tail -n 1 /etc/crontab | sed 's/^/[lab]   /'
    echo "[lab] attacker-added file /bin/wti_lab_marker.sh:"; sed 's/^/[lab]   /' /bin/wti_lab_marker.sh
    echo "[lab] crond running: $(pidof cron || echo no)"
    n=0
    while [ $n -lt 20 ] && [ ! -e /tmp/b09-02-pwned.txt ]; do sleep 5; n=$((n+1)); done
    echo "[lab] waited $((n*5)) s for cron"
    if [ -e /tmp/b09-02-pwned.txt ]; then
        echo "[lab] /tmp/b09-02-pwned.txt:"; sed 's/^/[lab]   /' /tmp/b09-02-pwned.txt
        echo "[lab] RESULT: payload of the forged firmware executed from cron (root)"
    else
        echo "[lab] RESULT: marker file not seen"
    fi
    echo "===B09-02 DONE==="
    exit 0
fi

# ---- wait for the vendor main program, started by /etc/init.d/rmnologin when no jumper is set
n=0
while [ $n -lt 40 ] && ! pidof server >/dev/null 2>&1; do sleep 3; n=$((n+1)); done
echo "[lab] /bin/server pid(s) after $((30+n*3)) s: $(pidof server 2>/dev/null || echo 'not running')"
echo "[lab] /etc/WTI.unit on this VM:"; sed 's/^/[lab]   /' /etc/WTI.unit
if ! grep -q 'VMR\*' /etc/WTI.unit; then
    cp -f /lab/unit/vmr_8bit /etc/WTI.unit
    echo "[lab] the ramdisk ships the factory TSM/RSM list in /etc/WTI.unit; a VMR unit identity is installed for the test:"
    sed 's/^/[lab]   /' /etc/WTI.unit
fi

# ---- what bin/server runs on an uploaded file: system("/bin/brmd5 /tmp/ramdisk1/name.binary")
for case_ in official forged forged_stale; do
    rm -rf /tmp/parseOK.txt /tmp/parseFAIL.txt /tmp/unittypeextract.txt
    mkdir -p /tmp/ramdisk1
    cp -f "/lab/img/$case_.img" /tmp/ramdisk1/name.binary
    echo "--- case: $case_.img ($(stat -c %s /tmp/ramdisk1/name.binary) bytes, sha256 $(sha256sum /tmp/ramdisk1/name.binary | cut -c1-16)...) with /etc/WTI.unit=$(tr '\n' '|' < /etc/WTI.unit)"
    echo "\$ /bin/brmd5 /tmp/ramdisk1/name.binary"
    /bin/brmd5 /tmp/ramdisk1/name.binary
    echo "brmd5 exit code: $?"
    for f in /tmp/parseOK.txt /tmp/parseFAIL.txt; do
        [ -e "$f" ] && echo "$f: PRESENT" || echo "$f: absent"
    done
    echo "/tmp/unittypeextract.txt: [$(cat /tmp/unittypeextract.txt 2>/dev/null)]"
    if [ -e /tmp/parseOK.txt ]; then echo "VENDOR VERDICT: ACCEPTED (image.binary1 would be written to /dev/mtd8 by /etc/firm.sh)"
    elif [ -e /tmp/parseFAIL.txt ]; then echo "VENDOR VERDICT: REJECTED"
    else echo "VENDOR VERDICT: no marker file"; fi
done

# ---- incremental package: brmd5 -> mv -> the two commands of the generated /etc/firm.sh
rm -rf /tmp/parseOK.txt /tmp/parseFAIL.txt /tmp/unittypeextract.txt /bin/wti_lab_marker.sh /tmp/b09-02-pwned.txt
rm -rf /flash2/updates
cp -f /lab/img/inc.pkg /tmp/ramdisk1/name.binary
echo "--- incremental package: inc.pkg ($(stat -c %s /tmp/ramdisk1/name.binary) bytes: bzip2 tar with install.xml + 112-byte WTI trailer, unit field INCUPDATE1******)"
echo "\$ cat /tmp/ramdisk1/install.xml"; sed 's/^/    /' /lab/payload/install.xml
echo "\$ /bin/brmd5 /tmp/ramdisk1/name.binary"
/bin/brmd5 /tmp/ramdisk1/name.binary
echo "brmd5 exit code: $?"
for f in /tmp/parseOK.txt /tmp/parseFAIL.txt; do
    [ -e "$f" ] && echo "$f: PRESENT" || echo "$f: absent"
done
echo "/tmp/unittypeextract.txt: [$(cat /tmp/unittypeextract.txt 2>/dev/null)]"
if [ -e /tmp/parseOK.txt ]; then echo "VENDOR VERDICT: ACCEPTED"; else echo "VENDOR VERDICT: REJECTED"; fi
mv /tmp/ramdisk1/name.binary /tmp/ramdisk1/image.binary1
echo "\$ tar -jtf /tmp/ramdisk1/image.binary1 | grep -w install.xml      (firm.sh, line 1)"
tar -jtf /tmp/ramdisk1/image.binary1 | grep -w install.xml; echo "exit code: $?"
echo "\$ /bin/wtinwcon incrementalupgrade                         (firm.sh, line 2 -> /bin/server)"
/bin/wtinwcon incrementalupgrade; echo "exit code: $?"
n=0; while [ $n -lt 10 ] && [ ! -e /flash2/updates/precopy.sh ]; do sleep 2; n=$((n+1)); done
echo "[lab] waited $((n*2)) s for /bin/server"
echo "[lab] installed by /bin/server:"; ls -la /bin/wti_lab_marker.sh 2>&1 | sed 's/^/[lab]   /'
echo "[lab] /flash2/updates:"; ls -la /flash2/updates 2>&1 | sed 's/^/[lab]   /'
echo "[lab] /flash2/updates/precopy.sh:"; sed 's/^/[lab]   /' /flash2/updates/precopy.sh 2>&1
echo "\$ /bin/sh /flash2/updates/precopy.sh                        (what the boot scripts do with it)"
/bin/sh /flash2/updates/precopy.sh; echo "exit code: $?"
rm -f /bin/wti_lab_marker.sh
/bin/sh /flash2/updates/precopy.sh
echo "[lab] after removing /bin/wti_lab_marker.sh and running precopy.sh again:"; ls -la /bin/wti_lab_marker.sh 2>&1 | sed 's/^/[lab]   /'
echo "\$ /bin/sh /bin/wti_lab_marker.sh"
/bin/sh /bin/wti_lab_marker.sh; echo "exit code: $?"
echo "[lab] /tmp/b09-02-pwned.txt:"; sed 's/^/[lab]   /' /tmp/b09-02-pwned.txt 2>&1

# ---- the vendor Apache (its httpd.conf has no Listen line for this lab address)
if ! netstat -lnt 2>/dev/null | grep -q ':80 '; then
    /bin/lt-httpd -C 'Listen 80' -C 'ServerName 192.168.168.168'
    sleep 3
fi
netstat -lnt 2>/dev/null | grep -E ':80 ' | sed 's/^/[lab]   /'
echo "===B09-02 HTTPD UP==="
sleep 25
echo "===B09-02 DONE==="
