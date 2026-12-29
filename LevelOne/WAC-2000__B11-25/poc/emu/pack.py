"""Append a minimal lab archive behind the unmodified vendor CPIO (initramfs).

Nothing inside the vendor archive is replaced.  The lab archive only adds
/dev/console, /dev/null, two NIC kernel modules for the Malta kernel, a synthetic
board-MAC partition (the Malta machine has no flash) and the lab scripts.
Recipe first worked out in the Codex full-system run (emulation_evidence/, mode 6).

Env: W = scratch dir with vendor.cpio and poc_accepted.bin / poc_badmd5.bin
     O = output dir, D = this directory
"""
import gzip, os, pathlib, stat
P = pathlib.Path
W = P(os.environ["W"])
D = P(__file__).resolve().parent
mods = P.home() / "datasets/kernels/malta_419_modules"
buf = bytearray()


def pad():
    buf.extend(b'\0' * (-len(buf) % 4))


def add(name, mode=0, data=b'', major=0, minor=0):
    name = name.encode() + b'\0'
    fields = (len(buf) + 1, mode, 0, 0, 1, 0, len(data), 0, 0, major, minor, len(name), 0)
    buf.extend(b'070701' + b''.join(b'%08x' % x for x in fields) + name)
    pad()
    buf.extend(data)
    pad()


add('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
add('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
add('b11', stat.S_IFDIR | 0o755)
add('b11/pre', stat.S_IFREG | 0o755, (D / 'pre').read_bytes())
add('b11/pocwatch', stat.S_IFREG | 0o755, (D / 'pocwatch').read_bytes())
add('b11/board-setup', stat.S_IFREG | 0o755, (D / 'board-setup').read_bytes())
add('b11/early', stat.S_IFREG | 0o444, b'1')
add('b11/no-button', stat.S_IFREG | 0o444, b'1')
# 64 KiB synthetic "factory" partition: two distinct unicast MACs for the two NICs,
# enough for the vendor rcS not to enter its factory-MAC branch.
board = bytearray(65536)
for offset, last in ((4, 0x57), (0x28, 0x57), (0xe000, 0x56)):
    board[offset:offset + 6] = bytes([0x52, 0x54, 0x00, 0x12, 0x34, last])
add('b11/factory.bin', stat.S_IFREG | 0o444, board)
for f in ('mii.ko', 'pcnet32.ko'):
    add('b11/' + f, stat.S_IFREG | 0o644, (mods / f).read_bytes())
for img in ('poc_accepted.bin', 'poc_badmd5.bin'):
    if (W / 'poc' / img).exists():
        add('b11/' + img, stat.S_IFREG | 0o444, (W / 'poc' / img).read_bytes())
add('TRAILER!!!')
buf.extend(b'\0' * (-len(buf) % 512))
vendor = (W / 'vendor.cpio').read_bytes()
assert len(vendor) % 4 == 0 and b'TRAILER!!!' in vendor[-1024:]
with (W / 'boot.cpio.gz').open('wb') as fp:
    fp.write(gzip.compress(vendor + buf, compresslevel=2, mtime=0))
print('boot.cpio.gz: vendor %d bytes + lab archive %d bytes' % (len(vendor), len(buf)))
