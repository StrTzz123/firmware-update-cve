"""Build a newc initramfs directly, preserving symlinks and synthesizing device nodes without host root."""
from pathlib import Path
import os, stat, sys
root = Path('_work/rootfs')
kernel = Path.home()/'datasets/kernels/mipseb'
dest = Path('_work/guest.cpio')
release = '4.19.0-21-4kc-malta'
ino = 0
f = dest.open('wb')
def align(n=4):
    f.write(bytes(-f.tell() % n))
def entry(name, mode, data=b'', major=0, minor=0, mtime=0):
    global ino
    ino += 1
    label = os.fsencode(name) + b'\x00'
    fields = (ino, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 1, major, minor, len(label), 0)
    f.write(b'070701' + ''.join('%08x' % n for n in fields).encode() + label)
    align()
    f.write(data)
    align()
for path in sorted(root.rglob('*')):
    name = str(path.relative_to(root))
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode):
        data = os.fsencode(os.readlink(path))
    elif stat.S_ISREG(st.st_mode):
        data = path.read_bytes()
    elif stat.S_ISDIR(st.st_mode):
        data = b''
    else:
        raise ValueError(name)
    entry(name,st.st_mode,data,mtime=int(st.st_mtime))
for dev, major, minor, mode in [('console',5,1,0o600),('null',1,3,0o666),('ttyS1',4,65,0o600)]:
    entry('dev/'+dev,stat.S_IFCHR|mode,major=major,minor=minor)
entry('lab',stat.S_IFDIR|0o755)
for script in ['start','observe']:
    entry('lab/'+script,stat.S_IFREG|0o755,Path('out',script).read_bytes())
entry('lib/modules/'+release,stat.S_IFDIR|0o755)
for mod in Path('out/module-files.txt').read_text().splitlines():
    fpath=Path(mod)
    entry('lib/modules/'+release+'/'+fpath.name,stat.S_IFREG|0o644,fpath.read_bytes())
entry('etc/rc.d/S99b_lab',stat.S_IFREG|0o755,Path('out/rc-var').read_bytes())
entry('etc/rc.d/S99zz_lab',stat.S_IFREG|0o755,Path('out/rc-end').read_bytes())
entry('TRAILER!!!',0)
align(512)
f.close()
print(dest, dest.stat().st_size, 'bytes')
