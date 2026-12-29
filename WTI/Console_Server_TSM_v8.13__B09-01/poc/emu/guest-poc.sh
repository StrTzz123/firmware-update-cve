#!/bin/ash
# B09-01 lab PoC stage (/lab/poc). Runs as root inside the emulated device (unmodified vendor
# rootfs) once the vendor SysV init has started /bin/server.  It replays exactly the commands
# that bin/server runs on an uploaded file:
#   system("/bin/brmd5 /tmp/ramdisk1/name.binary")        string @ vaddr 0x3d9018
#   system("mv /tmp/ramdisk1/name.binary /tmp/ramdisk1/image.binary1")   @ vaddr 0x3d9064
#   Writefirmdotsh() @ 0x327464 -> /etc/firm.sh (run by cron as root every minute)
# The destructive tail of firm.sh (eraseall/cp to /dev/mtd0, nandwrite, init 6) is NOT run:
# this VM has no MTD device.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
B=/bin/busybox
$B sleep 15
i=0
while [ "$i" -lt 90 ]; do
  if $B pidof server >/dev/null; then break; fi
  i=$((i+1)); $B sleep 1
done
$B sleep 20
echo "=== LAB 1: emulated device (vendor rootfs, unmodified) ==="
$B uname -mr
echo "/bin/server pid(s): $($B pidof server)"
$B ls -l /bin/brmd5 /bin/server
echo "md5 of /bin/brmd5: $($B md5sum /bin/brmd5)"
echo "--- /etc/crontab (last lines) ---"; $B tail -n 3 /etc/crontab
echo "--- /etc/WTI.unit ---"; $B cat /etc/WTI.unit
echo "--- /etc/firm.sh (factory image) ---"; $B cat /etc/firm.sh
echo "MTD devices in this VM: $(ls /dev/mtd* 2>/dev/null | $B wc -l)"
$B mkdir -p /tmp/ramdisk1
$B gunzip -c /lab/vendor.bin.gz > /tmp/ramdisk1/vendor.bin
$B gunzip -c /lab/forged.bin.gz > /tmp/ramdisk1/forged.bin
N=$($B stat -c%s /tmp/ramdisk1/forged.bin)
# same forged payload, but with the vendor file's (now stale) digest field
$B head -c $((N-32)) /tmp/ramdisk1/forged.bin > /tmp/ramdisk1/tampered.bin
$B tail -c 32 /tmp/ramdisk1/vendor.bin >> /tmp/ramdisk1/tampered.bin
# same forged payload with an older version record: with / without the "vX.XX" lock-bypass record
$B head -c $((N-80)) /tmp/ramdisk1/forged.bin > /tmp/ramdisk1/forged_v6.00.bin
$B cat /lab/tail_v6.00 >> /tmp/ramdisk1/forged_v6.00.bin
$B head -c $((N-80)) /tmp/ramdisk1/forged.bin > /tmp/ramdisk1/forged_vX.XX.bin
$B cat /lab/tail_vX.XX >> /tmp/ramdisk1/forged_vX.XX.bin
echo "=== LAB 2: test files in /tmp/ramdisk1 ==="
$B ls -l /tmp/ramdisk1

test_one() {
  echo "=== TEST $1: /bin/brmd5 /tmp/ramdisk1/name.binary ==="
  $B cp -f "/tmp/ramdisk1/$2" /tmp/ramdisk1/name.binary
  echo "input: $($B stat -c%s /tmp/ramdisk1/name.binary) bytes; last 112 bytes of the input:"
  $B tail -c 112 /tmp/ramdisk1/name.binary | $B hexdump -C
  /bin/brmd5 /tmp/ramdisk1/name.binary; rc=$?
  echo "[lab] /bin/brmd5 exit code: $rc"
  $B ls -l /tmp/parseOK.txt /tmp/parseFAIL.txt 2>&1
  echo "[lab] /tmp/unittypeextract.txt:"; $B cat /tmp/unittypeextract.txt 2>&1; echo
  echo "[lab] file size after brmd5 (brmd5 cut 32 bytes): $($B stat -c%s /tmp/ramdisk1/name.binary 2>&1)"
}

test_one "1 vendor file (control)" vendor.bin
test_one "2 tampered payload, vendor digest left in place" tampered.bin
test_one "3 FORGED payload, digest recomputed" forged.bin
test_one "4 forged payload, version record v6.00" forged_v6.00.bin
test_one "5 forged payload, version record vX.XX (lock bypass)" forged_vX.XX.bin

echo "=== LAB 3: what bin/server does when brmd5 returns 0 (vaddr 0x3d9064 + Writefirmdotsh 0x327464) ==="
$B cp -f /tmp/ramdisk1/forged.bin /tmp/ramdisk1/name.binary
rm -f /tmp/parseOK.txt /tmp/parseFAIL.txt
/bin/brmd5 /tmp/ramdisk1/name.binary; echo "[lab] brmd5 exit code: $?"
mv /tmp/ramdisk1/name.binary /tmp/ramdisk1/image.binary1
$B ls -l /tmp/ramdisk1/image.binary1 /tmp/parseOK.txt
cat > /tmp/lab_firm_head.sh <<'EOF'
#!/bin/bash
# firm.sh as written by Writefirmdotsh() (bin/server 0x327464, strings 0x445e3c..0x44611c) up to the
# DOUBLECHECK; the flash/reboot tail of the real script is replaced by one echo line in this VM
if [ -f /tmp/ramdisk1/image.binary1 ]
then
tar -jtf /tmp/ramdisk1/image.binary1 | grep -w install.xml
if [ $? -eq 0 ]; then
/bin/wtinwcon incrementalupgrade
exit 0
else
file=/etc/WTI.unit
DOUBLECHECK=
while IFS= read -r varname; do
printf '%s\n' "$varname"
grep -F "$varname" /tmp/unittypeextract.txt
if [ $? -eq 0 ]; then
DOUBLECHECK="BINGO"
break;
fi
done < "$file"
if [[ "$DOUBLECHECK" != BINGO ]]; then
echo "DOUBLECHECK failed -> exit 1 (no flash)"
exit 1
fi
echo "DOUBLECHECK=$DOUBLECHECK -> real script continues: eraseall /dev/mtd0; cp image.binary1 /dev/mtd0; nandwrite /dev/mtd8; init 6"
fi
fi
EOF
echo "cron entry that runs it: $(grep -n 'firm.sh' /etc/crontab)"
/bin/bash /tmp/lab_firm_head.sh 2>&1; echo "[lab] firm.sh check part exit code: $?"
echo "=== DONE ==="
