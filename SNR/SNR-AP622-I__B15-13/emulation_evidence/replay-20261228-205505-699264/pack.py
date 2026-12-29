"""Append boot files and the original console device to the rootfs newc archive."""
import stat, sys, pathlib, itertools
w=pathlib.Path('_work')
o=pathlib.Path('out')
idx=itertools.count(4000000)
def add(name, mode, data=b'', dev=(0,0)):
    name=name.encode()+b'\0'
    values=(next(idx),mode,0,0,1,0,len(data),0,0,*dev,len(name),0)
    entry=b'070701'+b''.join(b'%08x'%x for x in values)+name
    stream.write(entry+b'\0'*(-len(entry)%4)+data+b'\0'*(-len(data)%4))
with (w/'boot.cpio').open('wb') as stream:
    with (w/'root.cpio').open('rb') as base:
        import shutil
        shutil.copyfileobj(base,stream)
    add('dev/console',stat.S_IFCHR|0o600,dev=(5,1))
    add('dev/null',stat.S_IFCHR|0o666,dev=(1,3))
    add('dev/zero',stat.S_IFCHR|0o666,dev=(1,5))
    add('dev/ttyAMA1',stat.S_IFCHR|0o600,dev=(204,65))
    add('lab',stat.S_IFDIR|0o755)
    add('init',stat.S_IFREG|0o755,(o/'init.sh').read_bytes())
    add('lab/observe',stat.S_IFREG|0o755,(o/'observe.sh').read_bytes())
    for p in sorted((w/'extra').iterdir()):
        add('lab/'+p.name,stat.S_IFREG|0o755,p.read_bytes())
    add('TRAILER!!!',0)
    stream.write(b'\0'*(-stream.tell()%512))
