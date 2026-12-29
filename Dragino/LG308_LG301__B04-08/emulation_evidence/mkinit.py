"""Pack the extracted tree as newc, without following symlinks or requiring mknod."""
import os, stat, sys
from pathlib import Path
base=Path.home()/'lab_runs/B04-08'
root=base/'_work/rootfs'
out=base/'out'
kdir=Path.home()/'datasets/kernels/mipseb'
mode=sys.argv[1]
assert mode in ('stock','bridge','full','runtime')
seq=0
def put(name,perm,data=b'',major=0,minor=0,mtime=1530291533):
    global seq
    seq+=1
    key=os.fsencode(name)+b'\0'
    fields=(seq,perm,0,0,2 if stat.S_ISDIR(perm) else 1,mtime,len(data),0,0,major,minor,len(key),0)
    archive.write(b'070701'+b''.join(b'%08x'%f for f in fields)+key)
    archive.write(b'\0'*(-archive.tell()%4))
    archive.write(data)
    archive.write(b'\0'*(-archive.tell()%4))
def add_dir(folder):
    for entry in sorted(folder.iterdir()):
        rel=entry.relative_to(root).as_posix()
        st=entry.lstat()
        if stat.S_ISLNK(st.st_mode):
            data=os.fsencode(os.readlink(entry))
        elif stat.S_ISREG(st.st_mode):
            data=entry.read_bytes()
        elif stat.S_ISDIR(st.st_mode):
            data=b''
        else:
            raise ValueError(rel)
        put(rel,st.st_mode,data,mtime=int(st.st_mtime))
        if stat.S_ISDIR(st.st_mode):
            add_dir(entry)
with (base/'_work/guest.cpio').open('wb') as archive:
    add_dir(root)
    for key,maj,minor in [('console',5,1),('null',1,3),('ttyS0',4,64),('ttyS1',4,65)]:
        put('dev/'+key,stat.S_IFCHR|0o600,b'',maj,minor)
    put('lab',stat.S_IFDIR|0o755)
    early=(out/'early.sh').read_bytes()
    modules='lib/modules/4.19.0-21-4kc-malta'
    folder=modules if mode!='stock' else 'lab'
    if mode!='stock':
        put(modules,stat.S_IFDIR|0o755)
        early=early.replace(b'in mii pcnet32;',b'in mii pcnet32 llc stp bridge;').replace(b'/lab/$m.ko',b'/'+os.fsencode(modules)+b'/$m.ko')
        for path in sorted((base/'_work/modules').glob('*.ko')):
            put(modules+'/'+path.name,stat.S_IFREG|0o644,path.read_bytes())
        if mode=='runtime':
            for label in ('S99Z_varcheck','S99b_varcheck','S99zz_observe'):
                put('etc/rc.d/'+label,stat.S_IFREG|0o755,(out/'var-check.sh').read_bytes())
        else:
            put('etc/rc.d/S99zz_observe',stat.S_IFREG|0o755,(out/('last-full.sh' if mode=='full' else 'last.sh')).read_bytes())
    for name in ('mii','pcnet32'):
        put(folder+'/'+name+'.ko',stat.S_IFREG|0o644,(kdir/'modules'/(name+'.ko')).read_bytes())
    put('lab/start',stat.S_IFREG|0o755,early)
    put('lab/observe',stat.S_IFREG|0o755,(out/('observe.sh' if mode=='stock' else ('observe-final.sh' if mode in ('full','runtime') else 'observe-full.sh'))).read_bytes())
    put('TRAILER!!!',0)
    archive.write(b'\0'*(-archive.tell()%512))
    print(mode,seq-1,'entries',archive.tell(),'bytes')
