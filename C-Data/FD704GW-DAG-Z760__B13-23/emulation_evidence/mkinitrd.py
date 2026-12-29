"""Make a newc initramfs. Use UBIFS attributes for guest files, never mknod on host."""
import os, stat, json, gzip, sys
from pathlib import Path
W, O, R, K = (Path(os.environ[s]) for s in ('W', 'OUT', 'ROOT', 'KDIR'))
meta = json.loads((W/'inodes.json').read_text())
idx = 0
def add(name, mode, uid=0, gid=0, mtime=0, dev=0, body=b''):
    global idx
    idx += 1
    nb = os.fsencode(name)+b'\0'
    fields = [idx, mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1,
              mtime, len(body), 0, 0, os.major(dev), os.minor(dev), len(nb), 0]
    header = b'070701' + ''.join('%08x'%n for n in fields).encode() + nb
    gz.write(header + b'\0'*(-len(header)%4))
    gz.write(body + b'\0'*(-len(body)%4))
with gzip.GzipFile(str(W/'root.cpio.gz'), 'wb', compresslevel=3, mtime=0) as gz:
    for name, attr in meta.items():
        mode = attr[0]
        p = R/name
        if stat.S_ISLNK(mode):
            data = os.fsencode(os.readlink(p))
        elif stat.S_ISREG(mode):
            data = p.read_bytes()
        else:
            data = b''
        if name == "etc/init.d/rcS": data = (W/"rcS").read_bytes()
        add(name, *attr, body=data)
    assert 'lab' not in meta
    add('lab', 0o40755)
    for m in ['failover', 'net_failover', 'virtio_mmio','virtio_net']:
        add('lab/'+m+'.ko', 0o100644, body=(K/'modules'/(m+'.ko')).read_bytes())
    for s in ['early','observe'] + (['board'] if sys.argv[1]=='pon' else []):
        add('lab/'+s, 0o100755, body=(O/sys.argv[1]/(s+'.sh')).read_bytes())
    add('TRAILER!!!',0)
print('newc entries including trailer:', idx)
