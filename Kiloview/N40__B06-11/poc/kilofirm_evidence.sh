#!/bin/bash
# Evidence log for the "signature" tool of the Kiloview N40 firmware (B06-11): static facts about the vendor
# kilofirm binary (extracted from the firmware's initramfs) + dynamic facts from running that very binary under
# qemu-arm (Level 2 emulation).  Every output line is real command output; text after '#' on a command line is a
# comment.
#
# Prepare <workdir>:
#   python3 -I unpack_firmware.py <firmware.bin> <out>           -> <out>/initramfs.cpio, boot/*, ...
#   python3 -I extract_initramfs.py <out>/initramfs.cpio <workdir>/initrd_root
#   python3 -I forge_firmware.py <firmware.bin> <workdir>/forged
#   ln -s <firmware.bin> <workdir>/orig.bin
# usage: kilofirm_evidence.sh <workdir> <log>
# needs: qemu-arm, readelf, strings, llvm-objdump, xxd, tar
set -u
W=$1; LOG=$2
IR=initrd_root; KF=$IR/usr/bin/kilofirm
cd "$W" || exit 1
exec > >(tee "$LOG") 2>&1
Q="qemu-arm -L $IR $KF --match=wukong"
echo "# vendor kilofirm (ARM EABI5, stripped, 10200 bytes), extracted from boot.tar.gz/rootfs.cpio.gz.u-boot"
echo "\$ readelf -d $KF | grep NEEDED"
readelf -d $KF | grep NEEDED
echo "\$ strings -t x $KF | grep -aE 'KiloView|--sign|--cha|--match'"
strings -t x $KF | grep -aE 'KiloView|--sign|--cha|--match'
echo "\$ llvm-objdump -d --triple=thumbv7-linux-gnueabihf $KF | grep -E '^ +(8d6|8da|8e0|8e4|8ea|8ee|8f4|8f8):'"
llvm-objdump -d --triple=thumbv7-linux-gnueabihf $KF | grep -E '^ +(8d6|8da|8e0|8e4|8ea|8ee|8f4|8f8):'
echo "\$ xxd -s 0x2058 -l 32 $KF      # .data 0x12058: MD5 T[0..7] d76aa478 e8c7b756 242070db c1bdceee ..."
xxd -s 0x2058 -l 32 $KF
echo
echo "# same binary under qemu-arm ($(qemu-arm --version | head -1 | cut -d' ' -f1-3))"
echo "\$ printf '' | $Q --sign        # empty input: state = raw salt"
printf '' | $Q --sign; echo "  [exit $?]"
echo "\$ tail -n+16 orig.bin | $Q --sign     # ORIGINAL payload (133,601,280 bytes)"
tail -n+16 orig.bin | $Q --sign; echo "  [exit $?]"
echo "\$ head -n 15 orig.bin | grep -a '^SIGN='"
head -n 15 orig.bin | grep -a '^SIGN='
echo "\$ head -n 15 forged/c_forged.bin | grep -a '^SIGN='    # image forged offline by poc/forge_firmware.py"
head -n 15 forged/c_forged.bin | grep -a '^SIGN='
echo "\$ tail -n+16 forged/c_forged.bin | $Q --sign"
tail -n+16 forged/c_forged.bin | $Q --sign; echo "  [exit $?]"
echo "\$ tail -n+16 forged/c_forged.bin | $Q --cha=b11989b059b3290e69e4a354a95c1f7f | tar tv"
tail -n+16 forged/c_forged.bin | $Q --cha=b11989b059b3290e69e4a354a95c1f7f | tar tv; echo "  [tar exit ${PIPESTATUS[1]}]"
echo "\$ head -n 15 forged/a_wrong_sign.bin | grep -a '^SIGN='  # control: same payload, zero SIGN"
head -n 15 forged/a_wrong_sign.bin | grep -a '^SIGN='
echo "\$ tail -n+16 forged/a_wrong_sign.bin | $Q --sign"
tail -n+16 forged/a_wrong_sign.bin | $Q --sign; echo "  [exit $?]"
