#!/usr/bin/env bash
# rebuild_rootfs.sh - rebuild the vendor SquashFS rootfs with a backdoor, the way an
# attacker would. Nothing here depends on a vendor key: the result is an ordinary
# SquashFS 4.0 / LZO / 128 KiB image that ubi_wrap.py later puts into the UBI volume.
#
# usage: ORIG_SQ=<vendor volume image> rebuild_rootfs.sh <rootfs-tree> <new.squashfs>
#   ORIG_SQ is only read to restore the device nodes that an unprivileged
#   unsquashfs cannot extract (38 char + 40 block devices) as mksquashfs pseudo files.
set -euo pipefail
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
R="$1"; OUT="$2"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/cv620_rootfs.XXXXXX")"
trap 'rm -rf -- "$WORK"' EXIT

python3 -I - "$ORIG_SQ" "$WORK/pseudo.txt" <<'EOF'
import re, subprocess, sys
src, dst = sys.argv[1], sys.argv[2]
listing = subprocess.run(['unsquashfs', '-ll', src], capture_output=True, text=True).stdout
row = re.compile(r'^(.)(.........)\s+\S+\s+([\d, ]+?)\s+\d{4}-\d\d-\d\d\s+\S+\s+squashfs-root/(.*)$')
kind = {'c': 'c', 'b': 'b'}
n = 0
with open(dst, 'w') as f:
    for line in listing.splitlines():
        m = row.match(line)
        if not m or m.group(1) not in kind:
            continue
        mode = '%04o' % int(''.join('0' if c == '-' else '1' for c in m.group(2)), 2)
        majors = re.findall(r'\d+', m.group(3))
        extra = (' %s %s' % (majors[0], majors[1])) if len(majors) == 2 else ''
        f.write('/%s %s %s 0 0%s\n' % (m.group(4), kind[m.group(1)], mode, extra))
        n += 1
print('[*] pseudo device definitions: %d entries' % n)
EOF

mksquashfs "$R" "$OUT" -comp lzo -b 131072 -all-root -no-xattrs -noappend -no-progress \
    -pf "$WORK/pseudo.txt" -mkfs-time 0 2>&1 | grep -vE '^$|^\[=' | tail -5
ls -l "$OUT"
unsquashfs -s "$OUT" 2>&1 | grep -E 'Filesystem size|Number of inodes|Block size|Compression|fragments'
