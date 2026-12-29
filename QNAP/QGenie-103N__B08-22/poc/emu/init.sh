#!/bin/sh
# B08-22 PoC guest - PID 1 of the full-system VM (qemu-system-mipsel -M malta, Debian kernel 4.19.0-21-4kc-malta).
# / is the vendor rootfs exactly as extracted from the SquashFS of QGenie_Recovery.bix (unmodified); /lab holds the
# emulator helpers (busd, labnv.so, mtdshim.so, kernel modules of the emulated NIC, observe.sh).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
echo '[b08] vendor BusyBox is PID 1; starting the volatile NVRAM bus'
/lab/busd --bus nvram --sock /lab/nvram_socket </dev/null >/lab/busd.log 2>&1 &
sleep 1
[ -S /lab/nvram_socket ] && echo '[b08] NVRAM bus ready' || cat /lab/busd.log
# emulator adaptations, inherited by every vendor process: NVRAM back-end + flash back-end
export LD_PRELOAD=/lab/labnv.so:/lab/mtdshim.so
/lab/observe.sh </dev/null >/dev/console 2>&1 &
echo '[b08] PID 1 exec /etc/preinit (vendor boot: preinit -> init -> rcS -> R12httpd)'
exec /etc/preinit
