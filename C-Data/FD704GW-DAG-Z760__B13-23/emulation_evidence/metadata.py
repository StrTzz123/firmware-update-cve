"""Read original UBIFS inode metadata without creating privileged device nodes."""
import os, stat, struct, json
from pathlib import Path
from ubireader.scripts.ubireader_extract_files import ubi_file, ubi, ubifs, leb_virtual_file
from ubireader.ubifs.output import walk

root = Path(os.environ['ROOT'])
f = ubi_file(os.environ['W'] + '/ubi.bin', 131072, 0, None)
u = ubi(f)
vol = u.images[0].volumes["rootfs"]
fs = ubifs(leb_virtual_file(u, vol.get_blocks(u.blocks)))
inodes, bad = {}, []
walk.index(fs, fs.master_node.root_lnum, fs.master_node.root_offs, inodes, bad)
assert not bad, bad
manifest = {}
def record(ino, name):
    entry = inodes[ino]
    n = entry['ino']
    p = root / name
    mode = n.mode
    dev = 0
    dest = ''
    if stat.S_ISBLK(mode) or stat.S_ISCHR(mode):
        dev = struct.unpack_from('<I', n.data)[0]
        dest = ' %d:%d' % (os.major(dev), os.minor(dev))
    else:
        assert stat.S_IFMT(p.lstat().st_mode) == stat.S_IFMT(mode), name
        if stat.S_ISREG(mode):
            assert p.stat().st_size == n.size, name
            if mode & 0o111:
                p.chmod(0o700)
        if stat.S_ISLNK(mode):
            dest = ' -> '+os.readlink(p)
    print('%s %5d:%-5d %10d  %s%s' % (stat.filemode(mode), n.uid, n.gid, n.size, name, dest))
    manifest[name] = [mode, n.uid, n.gid, n.mtime_sec, dev]
    if stat.S_ISDIR(mode):
        for child in sorted(entry.get('dent', []), key=lambda d:d.name):
            assert child.name not in ('.','..') and '/' not in child.name
            record(child.inum, str(Path(name)/child.name))
record(1, '.')
f.close()
Path(os.environ['W'], 'inodes.json').write_text(json.dumps(manifest))
print('Entries including root:',len(manifest))
