#!/bin/sh
# B08-17 PoC harness: rdinit script (lab hook, runs instead of the vendor /sbin/init as PID 1 and then execs it).
# It only prepares the emulated hardware; no vendor file is modified.
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo "[lab] B08-17 harness: vendor rootfs (rootfs=/, miservice=/config, customer=/customer) on Debian armmp kernel"
for mod in virtio_mmio failover net_failover virtio_net; do
    insmod "/lab/$mod.ko" || echo "[lab] insmod $mod failed"
done
sleep 1
ifconfig lo up
ifconfig eth0 192.168.0.1 netmask 255.255.255.0 up

# Lab hook: the camera application talks its "KSProtocal" to the host PC through
#   /dev/ttyS3  (115200 8N1 control UART, opened by KSDspInit -> KSUartInit)  and
#   /dev/hidg0  (USB HID gadget node, opened by KSHidGadgetOpen).
# QEMU has no SigmaStar UART / USB gadget controller, so two emulated PCI 16550 ports
# are exposed under those names. rcS remounts /dev as tmpfs (line 18), hence the loop.
(
    i=0
    while [ "$i" -lt 900 ]; do
        ks=""; hid=""
        for d in /sys/class/tty/ttyS*; do
            [ -e "$d/device" ] || continue
            case "$(readlink -f "$d/device")" in
                */pci*)
                    if [ -z "$ks" ]; then ks="/dev/$(basename "$d")"; else hid="/dev/$(basename "$d")"; fi
                    ;;
            esac
        done
        if [ -n "$ks" ] && [ -n "$hid" ]; then
            if [ "$(readlink /dev/ttyS3 2>/dev/null)" != "$ks" ] || [ ! -e /dev/hidg0 ]; then
                rm -f /dev/ttyS3 /dev/hidg0
                ln -s "$ks" /dev/ttyS3
                ln -s "$hid" /dev/hidg0
                # HID reports arrive atomically on real USB (one read() = one report). A tty has no message
                # framing, so canonical mode is abused: one report = one "line" of 513 bytes (512 + '\n'),
                # every special character disabled, echo off. The device reads 512 bytes per read(), so each
                # read returns exactly "BB 00 <510 image bytes>"; the trailing '\n' is read alone and ignored.
                stty icanon -echo -echoe -echok -echonl -isig -iexten -ixon -opost -icrnl -inlcr -igncr \
                    intr undef quit undef erase undef kill undef eof undef eol undef eol2 undef susp undef \
                    rprnt undef werase undef lnext undef flush undef < "$hid" 2>/dev/null
                echo "[lab] linked /dev/ttyS3 -> $ks (KS UART) and /dev/hidg0 -> $hid (HID gadget)"
            fi
        fi
        i=$((i + 1))
        usleep 100000
    done
) &
echo "[lab] exec /sbin/init (vendor init: inittab -> rcS -> demo.sh -> ipcamera)"
exec /sbin/init
