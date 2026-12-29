#!/usr/bin/env bash
# B12-20 boot-time exposure of the SSH service: real command output (unedited), read-only.
# Usage: bash poc/emu/boot_surface.sh   (needs _work/rootfs from extract.sh)
set -uo pipefail
R=$(cd "$(dirname "$0")/../.." && pwd)
cd "$R"
echo '$ cat -n _work/rootfs/etc/inittab | sed -n "18p;29p;32p"        # rootfs remounted rw, rcS, serial getty'
cat -n _work/rootfs/etc/inittab | sed -n '18p;29p;32p'
echo '$ ls _work/rootfs/etc/init.d ; cat -n _work/rootfs/etc/init.d/rcS | sed -n "7p;23p"'
ls _work/rootfs/etc/init.d | tr '\n' ' '; echo
cat -n _work/rootfs/etc/init.d/rcS | sed -n '7p;23p'
echo '$ cat -n _work/rootfs/etc/init.d/S50dropbear | sed -n "7p;10p;32,33p"   # the only dropbear arguments'
cat -n _work/rootfs/etc/init.d/S50dropbear | sed -n '7p;10p;32,33p'
echo '$ ls -la _work/rootfs/etc/default/dropbear 2>&1 ; stat -c "%N" _work/rootfs/etc/dropbear     # no overlay, no shipped keys'
ls -la _work/rootfs/etc/default/dropbear 2>&1
stat -c '%N' _work/rootfs/etc/dropbear
echo '$ cat -n _work/rootfs/etc/network/interfaces | sed -n "6,7p"            # eth0 via DHCP at boot'
cat -n _work/rootfs/etc/network/interfaces | sed -n '6,7p'
echo '$ grep -rn -e iptables -e "nft " -e fail2ban _work/rootfs/etc ; ls _work/rootfs/sbin _work/rootfs/usr/sbin _work/rootfs/usr/bin | grep -ciE "iptables|nft|fail2ban|tcpd"'
grep -rn -e iptables -e 'nft ' -e fail2ban _work/rootfs/etc
ls _work/rootfs/sbin _work/rootfs/usr/sbin _work/rootfs/usr/bin | grep -ciE 'iptables|nft|fail2ban|tcpd' || true
