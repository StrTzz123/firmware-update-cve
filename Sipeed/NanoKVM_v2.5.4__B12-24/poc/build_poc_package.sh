#!/usr/bin/env bash
# Build the proof-of-concept (offline) update package for Sipeed NanoKVM 2.5.4 (B12-24).
#
# The package is the firmware's own /kvmapp tree (so it passes every structural check in
# NanoKVM-Server: single top-level directory, version file, server/NanoKVM-Server,
# kvm_system/kvm_system, system/init.d/S95nanokvm) with exactly one attacker change:
# hook.sh is inserted after the shebang of system/init.d/S95nanokvm. No signature of any
# kind is needed - the only integrity value the device checks is the SHA-256 that the
# uploader sends in the X-SHA256-Checksum header (see nanokvm_chain_poc.py).
#
# usage: build_poc_package.sh <extracted_rootfs_dir> <output_dir>
set -eu -o pipefail
rootfs=${1:?extracted rootfs}
out=${2:?output dir}
here=$(cd "$(dirname "$0")" && pwd)
# the server accepts only names matching ^nanokvm_[0-9]+\.[0-9]+\.[0-9]+\.tar\.gz$ and requires
# the archive's single top-level directory to be named like the package without ".tar.gz"
name=${POC_VERSION:-9.9.9}
top=nanokvm_$name
rm -rf "$out/$top"
mkdir -p "$out"
cp -a "$rootfs/kvmapp" "$out/$top"
printf '%s\n' "$name" >"$out/$top/version"
{ head -1 "$out/$top/system/init.d/S95nanokvm"; cat "$here/hook.sh"; tail -n +2 "$out/$top/system/init.d/S95nanokvm"; } >"$out/$top/system/init.d/S95nanokvm.new"
chmod 755 "$out/$top/system/init.d/S95nanokvm.new"
mv "$out/$top/system/init.d/S95nanokvm.new" "$out/$top/system/init.d/S95nanokvm"
# optional emulation aid: POC_LIBKVM=<no-video stub> replaces the CVI video library so that the
# restarted server can also run inside QEMU (not needed on real hardware)
if [ -n "${POC_LIBKVM:-}" ]; then cp "$POC_LIBKVM" "$out/$top/server/dl_lib/libkvm.so"; fi
# sanity: apart from the hook and the version file the tree equals the vendor tree
diff <(tail -n +8 "$out/$top/system/init.d/S95nanokvm") <(tail -n +2 "$rootfs/kvmapp/system/init.d/S95nanokvm")
tar -czf "$out/$top.tar.gz" -C "$out" "$top"
ls -la "$out/$top.tar.gz"
sha256sum "$out/$top.tar.gz"
