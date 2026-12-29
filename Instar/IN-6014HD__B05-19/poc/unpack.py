import sys, zipfile, hashlib, os
# usage: unpack.py <firmware.zip> <outdir>
fw, out = sys.argv[1], sys.argv[2]
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()
print('outer sha256', sha(fw))
with zipfile.ZipFile(fw) as z:
    for i in z.infolist():
        print('  outer:', i.filename, i.file_size)
    z.extractall(out)
# inner update.pkg lives in a sub dir
import glob
pk = glob.glob(os.path.join(out, '*', 'update.pkg'))
assert len(pk) == 1, pk
print('pkg', pk[0], 'sha256', sha(pk[0]))
root = os.path.join(out, 'rootfs')
with zipfile.ZipFile(pk[0]) as z:
    names = z.namelist()
    print('pkg entries', len(names))
    for n in names:
        assert n == 'mnt/' or n.startswith('mnt/mtd/'), n   # no traversal
        assert '..' not in n.split('/') and not n.startswith('/'), n
    z.extractall(root)
ipc = os.path.join(root, 'mnt/mtd/ipc')
for n in ('ipc_server', 'onvif'):
    p = os.path.join(ipc, n)
    print(n, 'is zip:', zipfile.is_zipfile(p))
    with zipfile.ZipFile(p) as z:
        for i in z.infolist():
            print('   ', i.filename, i.file_size)
        z.extractall(os.path.join(ipc, 'tmpfs'))
with zipfile.ZipFile(os.path.join(ipc, 'config_default.zip')) as z:
    z.extractall(os.path.join(out, 'default'))
print('done')
