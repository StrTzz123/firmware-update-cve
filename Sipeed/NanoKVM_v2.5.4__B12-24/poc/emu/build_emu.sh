#!/usr/bin/env bash
# Build the full-system emulation inputs for B12-24 (Codex "auto" recipe, see
# emulation_evidence/README_run.md and commands.sh, with one change: the no-video stub is copied
# into the snapshot instead of bind-mounted so the vendor updater can rename /kvmapp).
# usage: build_emu.sh <report_dir>      (run poc/emu/prep.sh first; needs clang, ld.lld, cpio)
set -eu -o pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export LC_ALL=C
base=${1:?report_dir}
here=$(cd "$(dirname "$0")" && pwd)
ev=$base/emulation_evidence; w=$base/_work; r=$w/rootfs; g=$w/gen
export TMPDIR=$w/tmp
mkdir -p "$w"/ram/{bin,newroot,dev,proc,sys} "$g"
cp "$w/bbstatic/usr/bin/busybox" "$w/ram/bin/"
# 1) kernel modules for the virt guest (incl. USB gadget/dummy_hcd used by S95nanokvm)
sed -e 's/inet_diag tcp_diag udp_diag unix_diag/inet_diag tcp_diag udp_diag unix_diag libcomposite usb_f_hid usb_f_acm usb_f_rndis usb_f_mass_storage dummy_hcd/' -e "s#'_work/#'#g" "$ev/modules.py" >"$g/modules_auto.py"
(cd "$w" && python3 -I "$g/modules_auto.py" >"$w/modules-auto.log")
# 2) no-video libkvm.so stub linked against the firmware's own libgcc_s.so.1
clang --target=riscv64-linux-musl -march=rv64gc -mabi=lp64d -O2 -fPIC -ffreestanding -c "$ev/video_unavailable.c" -o"$w/video.o"
ld.lld -m elf64lriscv -shared -soname libkvm.so -o"$w/ram/libkvm.so" "$w/video.o" --no-as-needed "$r/usr/lib/libgcc_s.so.1"
sha256sum "$w/ram/libkvm.so"
# 3) initramfs payload: init-poc (vendor init kept, stub copied), root reporter, eth0 fixup
install -m755 "$here/init-poc" "$w/ram/init"
install -m755 "$here/report-poc" "$w/ram/report"
install -m755 "$ev/S94b12net" "$w/ram/S94b12net"
install -m755 "$ev/observe" "$w/ram/observe"
(cd "$w/ram" && find . -print0 | cpio --null -o -H newc --owner=0:0 2>"$w/cpio.log" | gzip -1 >"$w/ram.gz")
ls -la "$w/ram.gz" "$w"/disk.img
echo BUILD_DONE
