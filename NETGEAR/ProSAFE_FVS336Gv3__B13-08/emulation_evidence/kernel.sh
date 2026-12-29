#!/bin/bash
set -euo pipefail
cd "$HOME/lab_runs/B13-08/_work"
url=https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-5kc-malta_4.19.249-2_mips.deb
echo "$url"
curl -q -fSL --connect-timeout 12 --max-time 150 --retry 2 -o kernel.deb "$url"
echo "e7da070b41db1560b68fbe3252680e90e4a1056425b46409d94f5c9acddae465  kernel.deb" | sha256sum -c -
dpkg-deb --fsys-tarfile kernel.deb | tar xf - --wildcards './boot/config-*' './boot/vmlinux-*' '*/mii.ko' '*/pcnet32.ko' '*/8021q.ko' '*/garp.ko' '*/mrp.ko' '*/stp.ko' '*/llc.ko' '*/bridge.ko' '*/dummy.ko' '*/br_netfilter.ko'
file boot/vmlinux-*
grep -E '^CONFIG_(MIPS32|64BIT|CPU_MIPS64|DEVTMPFS|PCNET32|OCTEON|BRIDGE=|VLAN_8021Q|MIPS_FP)' boot/config-*
