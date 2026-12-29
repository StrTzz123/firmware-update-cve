#!/bin/bash
# Build the lab initramfs for Flyingvoice FTA5102E2 V3.32 (B05-13) and the PoC image.
# usage: build.sh <workdir>   (workdir must already contain the extracted rootfs in <workdir>/rootfs)
# Writes only inside <workdir>. The firmware file is only read.
set -euo pipefail
W=$1
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_05/flyingvoice/FTA5102E2_V3.32_202401091650_RC.bin
R=$W/rootfs
LAB=$R/lab
IMG=$W/img
mkdir -p "$LAB/state" "$IMG"

# --- lab helpers that stand in for hardware the Malta kernel cannot provide ---
cp "$HOME"/datasets/kernels/malta_419_modules/{mii,pcnet32}.ko "$LAB/"
clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -mno-abicalls -fno-pic -c "$HERE/nic.S" -o "$IMG/nic.o"
ld.lld -m elf32ltsmip -static -e _start "$IMG/nic.o" -o "$LAB/nic"
clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -Os -fPIC -fno-builtin -ffreestanding -c "$HERE/nvram.c" -o "$IMG/nvram.o"
ld.lld -m elf32ltsmip -shared --hash-style=sysv -o "$LAB/nvram.so" "$IMG/nvram.o"
cp "$HERE/guest-boot.sh" "$LAB/boot"
chmod 755 "$LAB/boot"

# --- PoC image: vendor image with a re-packed (marker-carrying) rootfs ---
cp "$FW" "$LAB/orig_fw.bin"
rm -rf "$W/rootfs_bk"
cp -a "$R/." "$W/rootfs_bk/"
rm -rf "$W/rootfs_bk/lab"
printf '\necho "[LAB-BACKDOOR] attacker-modified firmware booted (marker appended to etc_ro/rcS)"\n' >> "$W/rootfs_bk/etc_ro/rcS"
mksquashfs "$W/rootfs_bk" "$IMG/root_bk.squashfs" -comp xz -b 131072 -no-xattrs -all-root -noappend -no-progress -no-recovery > "$IMG/mksquashfs.log" 2>&1
python3 -I "$HERE/mkpoc.py" "$FW" "$W/rootfs_bk" "$IMG/root_bk.squashfs" "$IMG"
cp "$IMG/poc_fw.bin" "$IMG/poc_fw_nocrc.bin" "$LAB/"
( cd "$IMG" && sha256sum "$FW" poc_fw.bin )

# --- initramfs: vendor rootfs (+ lab helpers) and, for the persistence check, the attacker rootfs ---
python3 -I "$HERE/mkinitrd.py" "$R" "$W/rootfs.cpio.gz"
mkdir -p "$W/rootfs_bk/lab/state"
cp "$LAB"/{nic,nvram.so,boot,mii.ko,pcnet32.ko} "$W/rootfs_bk/lab/"
python3 -I "$HERE/mkinitrd.py" "$W/rootfs_bk" "$W/rootfs_bk.cpio.gz"
ls -l "$W/rootfs.cpio.gz"
