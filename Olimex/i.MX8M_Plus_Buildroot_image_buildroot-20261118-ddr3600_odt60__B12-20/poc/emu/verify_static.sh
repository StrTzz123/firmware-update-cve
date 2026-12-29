#!/usr/bin/env bash
# B12-20 static verification of the default root password (read-only, prints real command output).
# Usage: bash poc/emu/verify_static.sh   (needs _work/root.img and _work/rootfs from extract.sh)
set -uo pipefail
R=$(cd "$(dirname "$0")/../.." && pwd)
PY=$HOME/.conda/envs/iotverify/bin/python
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
cd "$R"
H='$5$basiA.kc$NKTc3HlV2mH0fsC8yoXal8QVlYmdmJvRHPBZWfuZJl7'
echo "\$ debugfs -R 'cat /etc/shadow' _work/root.img        # straight from the ext4 partition of the image"
debugfs -R "cat /etc/shadow" _work/root.img 2>/dev/null | sed -n "1p"
echo "\$ debugfs -R 'stat /etc/shadow' _work/root.img | grep -E 'Mode|User:'    # on-image inode: mode/owner"
debugfs -R "stat /etc/shadow" _work/root.img 2>/dev/null | grep -E 'Mode|User:'
echo "\$ cat -n _work/rootfs/etc/shadow | sed -n '1p'     # extracted rootfs copy"
cat -n _work/rootfs/etc/shadow | sed -n "1p"
echo "\$ python3 -I -c \"import crypt; print(crypt.crypt('olimex', HASH) == HASH)\"   # iotverify python 3.11"
"$PY" -W ignore -I -c "import crypt,sys; h=sys.argv[1]; print(crypt.crypt('olimex', h) == h, crypt.crypt('olimex', h))" "$H"
echo "\$ for p in root Olimex admin password toor buildroot; do crypt.crypt(p) == HASH ?; done"
"$PY" -W ignore -I -c "
import crypt, sys
h = sys.argv[1]
for p in ('root', 'Olimex', 'admin', 'password', 'toor', 'buildroot'):
    print(p.ljust(10), crypt.crypt(p, h) == h)" "$H"
echo "\$ openssl passwd -5 -salt basiA.kc olimex                   # independent implementation"
openssl passwd -5 -salt basiA.kc olimex
echo "\$ grep -a -m1 -o 'SSH-2.0-dropbear_[0-9.]*' usr/sbin/dropbear    # vendor SSH server version"
grep -a -m1 -o "SSH-2.0-dropbear_[0-9.]*" _work/rootfs/usr/sbin/dropbear
