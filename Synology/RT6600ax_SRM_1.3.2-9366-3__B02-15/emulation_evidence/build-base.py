"""Pack the vendor tar archives directly into a guest-only newc stream."""
from pathlib import Path
import os,sys,stat,tarfile,re,subprocess,hashlib
W,O=Path(os.environ['W']),Path(os.environ['O'])
os.chdir(W)
assert hashlib.sha256(Path('base.pat').read_bytes()).hexdigest()=='b33c8dbaab6f15d533c9ae82a36dbd69a83e1f7f5dea18be805f89c55943a703'
v=Path('base/VERSION').read_text()
assert 'unique="synology_cypress_rt6600ax"' in v and 'buildnumber="9366"' in v
out=sys.stdout.buffer
ino=0
def write(b):
    out.write(b); out.write(b'\0'*(-len(b)%4))
def add(name,mode,data=b'',uid=0,gid=0,mt=0,maj=0,mnr=0):
    global ino
    ino+=1
    n=os.fsencode(name)+b'\0'
    h=[ino,mode,uid,gid,1,int(mt),len(data),0,0,maj,mnr,len(n),0]
    write(b'070701'+b''.join(b'%08x'%(i&0xffffffff) for i in h)+n)
    write(data)
def walk(archive,defaults=False):
    with tarfile.open(archive,mode='r:') as t:
        for m in t:
            name=os.path.normpath(m.name)
            assert not name.startswith('/') and '..' not in name.split('/')
            if name=='.': continue
            data=b''
            if m.isdir(): typ=stat.S_IFDIR
            elif m.issym(): typ=stat.S_IFLNK; data=os.fsencode(m.linkname)
            elif m.isfile() or m.islnk(): typ=stat.S_IFREG; data=t.extractfile(m).read()
            elif m.ischr(): typ=stat.S_IFCHR
            elif m.isblk(): typ=stat.S_IFBLK
            elif m.isfifo(): typ=stat.S_IFIFO
            else: raise ValueError(name)
            paths=[name]
            if defaults:
                for d in ['etc','usr/syno/etc','var']:
                    if name==d or name.startswith(d+'/'):
                        paths.append(d+'.defaults'+name[len(d):]);break
            for fn in paths:
                add(fn,typ|m.mode,data,m.uid,m.gid,m.mtime,m.devmajor or 0,m.devminor or 0)
            if name in ('usr/bin/httpd','sbin/init','usr/syno/synoman/webman/index.cgi','lib/ld.so.1'):
                tmp=W/'tmp'/Path(name).name
                tmp.write_bytes(data)
                print('SRM base /'+name, file=sys.stderr,flush=True)
                for c in [['file',str(tmp)],['readelf','-h',str(tmp)]]:
                    subprocess.run(c,stdout=sys.stderr,check=True)
            if name in ('etc/synoinfo.conf','etc/httpd/conf/httpd.conf-sys','etc/httpd/conf/extra/httpd-ssl.conf-sys'):
                print(name,[l for l in data.decode(errors='replace').splitlines() if re.match('^(Listen |DocumentRoot |admin_port=|secure_admin_port=|unique=)',l)],file=sys.stderr)
    print(archive,'entries so far',ino,file=sys.stderr,flush=True)
if sys.argv[1:]==['--overlay']:
    for row in (O/'package_order.txt').read_text().splitlines():
        if ' extract ' not in row: continue
        arch=Path('packages')/row.split()[-1]
        with open('member.tar','wb') as f:
            subprocess.run(['dpkg-deb','--fsys-tarfile',str(arch)],check=True,stdout=f)
        walk('member.tar')
    add('TRAILER!!!',0)
else:
    walk('hda1.tar')
    walk('us.tar',True)
    walk('db.tar')
    add('TRAILER!!!',0)
