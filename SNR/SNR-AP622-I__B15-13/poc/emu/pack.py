"""Append lab files, PoC images and console device nodes to the vendor rootfs newc archive."""
import stat, pathlib, itertools, shutil, sys
w = pathlib.Path(sys.argv[1])          # _work
lab = pathlib.Path(sys.argv[2])        # scripts dir
idx = itertools.count(4000000)
def add(name, mode, data=b'', dev=(0, 0)):
    name = name.encode() + b'\0'
    values = (next(idx), mode, 0, 0, 1, 0, len(data), 0, 0, *dev, len(name), 0)
    entry = b'070701' + b''.join(b'%08x' % x for x in values) + name
    stream.write(entry + b'\0' * (-len(entry) % 4) + data + b'\0' * (-len(data) % 4))
with (w / 'boot.cpio').open('wb') as stream:
    with (w / 'root.cpio').open('rb') as base:
        shutil.copyfileobj(base, stream)
    add('dev/console', stat.S_IFCHR | 0o600, dev=(5, 1))
    add('dev/null', stat.S_IFCHR | 0o666, dev=(1, 3))
    add('dev/zero', stat.S_IFCHR | 0o666, dev=(1, 5))
    add('dev/ttyAMA1', stat.S_IFCHR | 0o600, dev=(204, 65))
    add('lab', stat.S_IFDIR | 0o755)
    add('init', stat.S_IFREG | 0o755, (lab / 'init.sh').read_bytes())
    add('lab/poc', stat.S_IFREG | 0o755, (lab / 'poc.sh').read_bytes())
    add('lab/attacker.pem', stat.S_IFREG | 0o644, (w / 'attacker.pem').read_bytes())
    for p in sorted((w / 'extra').iterdir()):
        add('lab/' + p.name, stat.S_IFREG | 0o755, p.read_bytes())
    for p in sorted((w / 'craft').glob('*.bin')):
        if p.name in ('evil.bin', 'ctrl_otherboard.bin'):
            add('lab/' + p.name, stat.S_IFREG | 0o644, p.read_bytes())
    add('lab/orig.bin', stat.S_IFREG | 0o644, (w / 'orig.fw').read_bytes())
    add('TRAILER!!!', 0)
    stream.write(b'\0' * (-stream.tell() % 512))
print('boot.cpio bytes', (w / 'boot.cpio').stat().st_size)
