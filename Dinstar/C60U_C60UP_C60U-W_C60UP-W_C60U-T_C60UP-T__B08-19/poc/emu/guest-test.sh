#!/bin/sh
# B08-19 lab test: run the UNMODIFIED vendor upgrader on ROM images inside the emulated phone.
# The images are listed in /lab/roms/list (one file name per line).
echo "[lab-test] begin uptime=$(cut -d' ' -f1 /proc/uptime)s"
# ROM images arrive on a lab-only virtio disk (raw cpio archive), not through the firmware rootfs
mkdir -p /lab/roms && cd /lab/roms && dd if=/dev/vda bs=512 2>/dev/null | cpio -idm 2>/dev/null; cd /
echo "[lab-test] ROM images: $(ls -la /lab/roms | tail -n +4 | awk '{print $9"("$5"B)"}' | tr '\n' ' ')"
cat /proc/mounts | grep -c tmpfs >/dev/null
echo "[lab-test] $(uname -a)"
echo "[lab-test] processes: $(ps | grep -c -e lighttpd -e fcgiserver -e pmonitor) of lighttpd/fcgiserver/pmonitor running"
echo "[lab-test] /dev/mtd* entries: $(ls /dev/mtd* 2>/dev/null | wc -l)  (no flash hardware is emulated)"
# ---- stand-ins for hardware that the QEMU virt board does not have (vendor files are not touched) ----
# (1) device identity / licence store: a plain 64 KiB file instead of the "configdata" char device
[ -e /dev/configdata ] || dd if=/dev/zero of=/dev/configdata bs=64k count=1 2>/dev/null
echo "[lab-test] /dev/configdata: $(ls -la /dev/configdata)"
# (2) NAND unique id: /proc is over-mounted with a symlink farm of the real proc plus a regular
#     file flash_uniqid (the driver exports the 8-byte SPI-NAND id as 16 hex digits)
mkdir -p /tmp/realproc /tmp/fakeproc
mount -t proc proc /proc 2>/dev/null
mount --bind /proc /tmp/realproc
for f in /tmp/realproc/*; do n=${f##*/}; ln -sf "$f" "/tmp/fakeproc/$n"; done
echo -n 0102030405060708 > /tmp/fakeproc/flash_uniqid
mount --bind /tmp/fakeproc /proc
echo "[lab-test] /proc/flash_uniqid: $(cat /proc/flash_uniqid)"
# (3) the vendor helper /tmp/reboot must not reboot the VM between tests
echo "reboot blocked by lab" > /tmp/reboot; chmod 644 /tmp/reboot
# vendor logs go through syslog(): send syslogd to the serial console
killall syslogd 2>/dev/null; sleep 1
syslogd -O /dev/console
sleep 1
cp /basic/bin/upgrader /tmp/upgrader_tool
chmod 755 /tmp/upgrader_tool
echo "[lab-test] upgrader: $(sha256sum /basic/bin/upgrader)"
echo "[lab-test] devinfo:   $(sha256sum /usr/bin/devinfo)"
# (4) hardware version: on a real phone it is provisioned at the factory; use the vendor's own
#     provisioning tool to store the version that matches this ROM (device id 60 = 0x3c)
for v in 60.0.0.0.0.0.0.0; do
    echo "[lab-test] --- devinfo -s deviceid $v"; devinfo -s deviceid "$v"; echo "[lab-test] rc=$?"
    echo "[lab-test] --- devinfo -g deviceid"; devinfo -g deviceid; echo "[lab-test] rc=$?"
done
sleep 2
while read -r r; do
    [ -n "$r" ] || continue
    f="/lab/roms/$r"
    # a finished upgrader leaves its SysV semaphores behind; remove them so the next run gets the lock
    ipcs -s 2>/dev/null | awk 'NR>3 && NF>=5 && $2 ~ /^[0-9]+$/ {print $2}' | while read -r id; do ipcrm -s "$id" 2>&1; done; echo "[lab-test] semaphores left: $(ipcs -s 2>/dev/null | awk 'NR>3 && NF>=5' | wc -l)"
    killall syslogd 2>/dev/null; sleep 1; syslogd -O /dev/console; sleep 1   # killapps.sh of a previous run stops the logger
    echo "[lab-test] ================= RUN $r ($(sha256sum "$f" | cut -c1-64), $(wc -c <"$f") bytes) as /basic/bin/upgrader"
    /basic/bin/upgrader "$f" </dev/null
    echo "[lab-test] ================= END $r exit=$?"
    sleep 3
done </lab/roms/list
echo "[lab-test] finished uptime=$(cut -d' ' -f1 /proc/uptime)s"
sleep 1
sync
poweroff -f
