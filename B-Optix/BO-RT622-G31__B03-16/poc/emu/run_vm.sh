#!/bin/bash
# B03-16 lab VM launcher (the launcher used for the report, with paths passed as arguments).
# usage: bash run_vm.sh <emu_dir> <out_dir> <max_seconds>
#   <emu_dir>/dl/{linux,initrd.gz}          Debian bookworm arm64 netboot kernel + initrd
#   <emu_dir>/build/{virt.cpio,board.dtb}   built by emu_build.py
#   <emu_dir>/www/                          lab HTTP root (cmd/1, cmd/2, images, update.xml, mtd.ko)
# Starts ONE QEMU VM inside a private user+net namespace (guest can only reach the two lab HTTP servers,
# nothing leaves the host) and closes it through QMP on timeout, on a file named "stop" in <emu_dir>, or on signal.
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
export LC_ALL=C
here="$(cd "$(dirname "$(realpath "$0")")" && pwd)"
emu="$(realpath "$1")"
mkdir -p "$2"
out="$(realpath "$2")"
cd "$emu"
exec unshare -Urn "$HOME/.conda/envs/iotverify/bin/python" -I "$here/emu_run.py" "$emu" "$out" "$3"
