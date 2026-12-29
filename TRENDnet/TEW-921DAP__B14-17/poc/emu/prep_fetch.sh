#!/usr/bin/env bash
# Preparation step 2 of the full-system PoC (see ../README.md): emulation-only helper files (generic ARMv8 kernel
# for qemu-system-aarch64 virt, static BusyBox for the observer shell), downloaded with checksum verification.
# usage: bash prep_fetch.sh
set -uo pipefail
R=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/TRENDnet/TEW-921DAP__B14-17
W=$R/_work
D=$W/dl
mkdir -p "$D"
K=openwrt-22.03.7-armvirt-64-Image
url=https://downloads.openwrt.org/releases/22.03.7/targets/armvirt/64
{
  curl -q -fsSL --max-time 120 --retry 2 "$url/$K" -o "$D/$K"; echo "kernel curl exit=$?"
  echo "a932a389ce820cbaea01060b2fba07bcd38a4600aa80b72bec3a67f2ad451bdf  $D/$K" | sha256sum -c -
  M=https://mirrors.tuna.tsinghua.edu.cn/debian
  P=pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_arm64.deb
  H=732c9135564fc71337e0e05fb4da4d11e6c28c1834bce3e405e575afef2a52f5
  curl -q -fsSL --max-time 120 --retry 2 "$M/$P" -o "$D/bb.deb"; echo "bb curl exit=$?"
  echo "$H  $D/bb.deb" | sha256sum -c -
  mkdir -p "$D/bb" && dpkg-deb -x "$D/bb.deb" "$D/bb"; echo "dpkg exit=$?"
  ls -la "$D" "$D/bb/bin"
} > "$D/fetch.log" 2>&1
echo FETCH_DONE >> "$D/fetch.log"
