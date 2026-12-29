#!/bin/sh
# Runs INSIDE the jail as guest: /bin/busybox sh /lab/case.sh <image>   (image name under /lab)
echo "### command: /opt/app/bin/update -u /lab/$1"
# /lab/update is a 2-line shim: "#!/tmp/xl /opt/app/bin/update" -> the unmodified vendor ELF under qemu
/lab/update -u "/lab/$1" 2>/lab/update.err
echo "### updater exit status: $?"
echo "### updater stderr:"
cat /lab/update.err
echo "### eMMC partition stand-ins after the run:"
ls -l /dev/mmcblk1p* | awk '{print "###   " $5, $9}'
if [ -f /mnt/nand4/etc_Model/etc_EMMC_EVB/init.d/S99pwned ]; then
    echo "### /mnt/nand4 (extracted fs2): injected init script is present:"
    ls -l /mnt/nand4/etc_Model/etc_EMMC_EVB/init.d/S99pwned | sed 's/^/###   /'
    sed 's/^/###   | /' /mnt/nand4/etc_Model/etc_EMMC_EVB/init.d/S99pwned
fi
echo "### init scripts in extracted fs2: $(ls /mnt/nand4/etc_Model/etc_EMMC_EVB/init.d/ 2>/dev/null | tr '\n' ' ')"
echo "### programs the vendor updater started through /bin/sh (trampoline log /tmp/xl.log):"
sed 's/^/###   /' /tmp/xl.log 2>/dev/null | cut -c1-160
