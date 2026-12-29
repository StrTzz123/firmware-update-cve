#!/usr/bin/env bash
# Offline verification of the static evidence quoted in the B04-08 CVE report.
# Read-only: prints numbered excerpts of the vendor files, re-computes the MD5-crypt
# hashes of the factory-default password with the salts found in /etc/shadow, and
# lists what the update chain does (not) call for verification.
#
# usage: poc/verify_static.sh <firmware.bin> <rootfs-dir>
#   <rootfs-dir>  SquashFS of the image extracted at offset 0x160000, e.g.
#                 unsquashfs -offset 1441792 -dest /tmp/b04-08/rootfs <firmware.bin>
#                 (unsquashfs from the conda env iotverify; exit code 2 is expected,
#                  see poc/emu/reproduce.sh)
set -euo pipefail
fw=$(realpath "$1")
r=$(cd "$2" && pwd)
[ -f "$r/etc/shadow" ] && [ -d "$r/www/cgi-bin" ] || { echo "not the Dragino rootfs: $r" >&2; exit 2; }

show() { # show <file in rootfs> <first line> <last line>
    echo "### $1:$2-$3"
    awk -v a="$2" -v b="$3" 'NR>=a && NR<=b {printf "%5d  %s\n", NR, $0}' "$r/$1"
}

cmd() { echo; echo "\$ $*"; }

cmd "sha256sum $fw"; sha256sum "$fw"
cmd "readelf -h rootfs/bin/busybox | grep -E 'Class|Data|Machine'"
readelf -h "$r/bin/busybox" | grep -E 'Class|Data|Machine'
cmd "cat rootfs/etc/openwrt_release"; cat "$r/etc/openwrt_release"
cmd "grep -E 'Version|Build' rootfs/etc/banner"; grep -E 'Version|Build' "$r/etc/banner"

echo
echo "===== 1. shipped credentials (root cause) ====="
show etc/shadow 1 2
show etc/passwd 1 2
cmd "openssl passwd -1 -salt MAkVl34c dragino    # salt of root, etc/shadow:1"
openssl passwd -1 -salt MAkVl34c dragino
cmd "openssl passwd -1 -salt LUZRGIy6 dragino    # salt of admin, etc/shadow:2"
openssl passwd -1 -salt LUZRGIy6 dragino
cmd "openssl passwd -1 -salt MAkVl34c admin      # control: a different guess does not reproduce the hash"
openssl passwd -1 -salt MAkVl34c admin

echo
echo "===== 2. where the credentials are enforced: uhttpd (HTTP Basic) and dropbear (SSH) ====="
show etc/config/http.conf 1 2
show etc/config/uhttpd 1 22
cmd "ls -l rootfs/etc/rc.d | grep -E 'uhttpd|dropbear'"
ls -l "$r/etc/rc.d" | grep -E 'uhttpd|dropbear'
show etc/config/dropbear 1 5
show www/cgi-bin/system-general.has 5 18
show etc/config/wireless 15 24

echo
echo "===== 3. network exposure (default configuration) ====="
show etc/config/network 7 18
show etc/config/firewall 8 23

echo
echo "===== 4. what an authenticated web session reaches: firmware update path ====="
show www/cgi-bin/system-firmware.has 7 14
show www/cgi-bin/system-firmware.has 46 55
show www/cgi-bin/system-firmware.has 116 131
show sbin/sysupgrade 190 192
show lib/upgrade/fwtool.sh 10 17
show lib/upgrade/platform.sh 177 178
show lib/upgrade/platform.sh 210 215
show lib/upgrade/platform.sh 441 443
show lib/upgrade/common.sh 218 225
show sbin/sysupgrade 278 286
cmd "grep -n -E 'usign|ucert|openssl|check_signature' sbin/sysupgrade lib/upgrade/platform.sh lib/upgrade/common.sh lib/upgrade/fwtool.sh www/cgi-bin/system-firmware.has etc/opkg.conf"
grep -n -E 'usign|ucert|openssl|check_signature' "$r/sbin/sysupgrade" "$r/lib/upgrade/platform.sh" \
    "$r/lib/upgrade/common.sh" "$r/lib/upgrade/fwtool.sh" "$r/www/cgi-bin/system-firmware.has" \
    "$r/etc/opkg.conf" | sed "s#$r/##" || echo "(no match: no signature tool is called anywhere in the update chain)"
cmd "wc -l etc/opkg.conf"; wc -l < "$r/etc/opkg.conf"
