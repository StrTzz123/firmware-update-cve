#!/usr/bin/env python3
"""Build the guest initramfs (newc) for the PoC run: the unmodified vendor rootfs, the
device nodes from the SquashFS listing (unsquashfs -lln output; not created on the host
because the job is not root), plus the lab helpers under /lab.
usage: pack.py <rootfs> <lab dir> <sqfs-list.txt> <early.sh> <observe.sh> <out.cpio>
"""
import json, os, re, stat, sys
root, lab, listfile, early, observe, out = sys.argv[1:7]
data = (open(os.path.join(root, 'etc/defaults.bin'), 'rb').read())
count = int.from_bytes(data[:4], 'little')
pos = 4
def field():
    global pos
    n = data[pos]; pos += 1
    s = data[pos:pos + n]; pos += n
    return s.decode('ascii')
rows = [(field(), field()) for i in range(count)]
assert pos == len(data), (pos, len(data))
assert rows[-1] == ('', '') and all(k for k, v in rows[:-1])
kv = dict(rows[:-1])                      # last record wins
print("defaults.bin records", count, "distinct keys", len(kv), "(empty terminator excluded)")
print({k: kv.get(k) for k in ('lan_ipaddr', 'lan_netmask', 'http_enable', 'http_lanport', 'http_wanport',
                              'http_username', 'http_passwd', 'telnetd_enable', 'remote_management')})
open(os.path.join(lab, 'seed.json'), 'w').write(json.dumps({'FACTORY': kv}))
ino = 0
f = open(out, 'wb')
def pad():
    f.write(b'\0' * (-f.tell() % 4))
def put(path, md, blob=b'', maj=0, minor=0):
    global ino
    ino += 1
    name = os.fsencode(path) + b'\0'
    fields = [ino, md, 0, 0, 2 if stat.S_ISDIR(md) else 1, 0, len(blob), 0, 0, maj, minor, len(name), 0]
    f.write(b'070701' + b''.join(('%08x' % n).encode() for n in fields) + name)
    pad(); f.write(blob); pad()
def walk(base, prefix=''):
    for entry in sorted(os.scandir(base), key=lambda e: e.name):
        name = prefix + entry.name
        md = entry.stat(follow_symlinks=False).st_mode
        if stat.S_ISLNK(md): put(name, md, os.fsencode(os.readlink(entry.path)))
        elif stat.S_ISDIR(md): put(name, md); walk(entry.path, name + '/')
        elif stat.S_ISREG(md): put(name, md, open(entry.path, 'rb').read())
        else: raise ValueError(name)
walk(root)
devices = re.findall(r'^([cb])\S+\s+0/0\s+(\d+),\s*(\d+)\s+\S+\s+\S+\s+\S+/(dev/\S+)$', open(listfile).read(), re.M)
for typ, maj, minor, path in devices:
    put(path, (stat.S_IFCHR if typ == 'c' else stat.S_IFBLK) | 0o644, b'', int(maj), int(minor))
print('device nodes from SquashFS listing:', len(devices))
put('dev/zero', stat.S_IFCHR | 0o666, b'', 1, 5)
put('dev/tty', stat.S_IFCHR | 0o666, b'', 5, 0)
put('lab', stat.S_IFDIR | 0o700)
walk(lab, 'lab/')
put('lab/early', stat.S_IFREG | 0o700, open(early, 'rb').read())
put('lab/observe', stat.S_IFREG | 0o700, open(observe, 'rb').read())
put('TRAILER!!!', 0)
f.write(b'\0' * (-f.tell() % 512))
f.close()
print("cpio bytes", os.path.getsize(out))
