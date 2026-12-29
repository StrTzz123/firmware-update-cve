"""Select a virtual-board init sequence inside the guest RAM image only."""
import os,difflib,sys
from pathlib import Path
R,W,O=(Path(os.environ[k]) for k in ('ROOT','W','OUT'))
name=sys.argv[1]
assert name in ('native','virt','dual','pon','boardread')
dest=O/name
dest.mkdir(exist_ok=True)
rc=(R/'etc/init.d/rcS').read_bytes()
if name!='native':
    edits=[
        (b'\t# Ignore dangling symlinks for now.', b'\tcase "$i" in */S43BSPDriver|*/S99modules) echo "B13 no board drivers: $i"; continue;; esac\n\t# Ignore dangling symlinks for now.'),
        (b'\nfw_flashing -x /dev/mtd10\n', b'\necho "B13 no mtd10: skipping board config read"\n'),
        (b'myMac=`setmac 2 32769 | grep e0`', b'echo "B13 no board MAC reader: using virtual NIC"\nmyMac='),
    ]
    if name=='boardread':
        edits=[x for x in edits if not x[0].startswith(b'myMac=')]
    if name=='pon':
        edits.append((b'\npc&\n',b'\nif /lab/board; then\n    chroot /lab/view /bin/pc &\nelse\n    echo "B13 board setup failed"\n    pc &\nfi\n'))
    orig=rc
    for a,b in edits:
        assert a in rc, a
        rc=rc.replace(a,b)
    rc=b'\n'.join(b'pon_mode=8 # Guest choice: GPON' if line.lstrip().startswith(b'pon_mode=`cat $PON_MODE_FILE') else line for line in rc.split(b'\n'))
    (dest/'rcS.diff').write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,orig.splitlines(keepends=True),rc.splitlines(keepends=True),b'firmware/etc/init.d/rcS',b'initramfs/etc/init.d/rcS',n=0)))
(W/'rcS').write_bytes(rc)
