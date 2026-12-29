"""Build newc by reading regular files and symlink targets only. No host chown or mknod."""
import gzip,json,os,stat,sys,struct,difflib
from pathlib import Path
work=Path('_work'); root=work/'rootfs'; out=Path('out')
kernel=Path.home()/'datasets/kernels/arm_virt'
mode=sys.argv[1]
run=out/mode
run.mkdir(exist_ok=True)
meta=json.loads((work/'meta.json').read_text())
payload={}
def add(path,data=b'',mode=0o100755,uid=0,gid=0,major=0,minor=0):
    payload[path]=(data,mode,uid,gid,major,minor)
for path,(bits,uid,gid) in sorted(meta.items()):
    if path=='.': continue
    f=root/path
    if stat.S_ISREG(bits): data=f.read_bytes()
    elif stat.S_ISLNK(bits): data=os.fsencode(os.readlink(f))
    elif stat.S_ISDIR(bits): data=b''
    else: raise ValueError(path)
    add(path,data,bits,uid,gid)
add('dev/console',b'',0o020600,major=5,minor=1)
add('dev/null',b'',0o020666,major=1,minor=3)
add('lab',b'',0o40755)
for k in 'virtio_mmio failover net_failover virtio_net virtio_console virtio-rng'.split():
    add('lab/'+k+'.ko',(kernel/'modules'/(k+'.ko')).read_bytes(),0o100644)
init=(out/'guest-init.sh').read_bytes()
intervals={'baseline':'4 6 6','serial':'4 6 6','tmpfs':'4 6 8 12 12',
           'nocss':'10 15 15 12 15 15 15','framebuffer':'10 15 15 12 12 12',
           'simplefb':'10 15 15 12 15 15 15','romres':'10 15 15 12 14 14','compat':'3 6 8 12 12','compat-wire':'4 12 12','compat-http':'4 8 8'}
observe=(out/'observe.sh').read_bytes().replace(b'@SLEEPS@',intervals[mode].encode())
# mode-specific overlays
if mode!='baseline':
    add('etc/default/bootlogd',b'BOOTLOGD_ENABLE=no\n',0o100644)
if mode not in ('baseline','serial'):
    name='etc/rc5.d/S80hlscript'
    orig=(root/name).read_text()
    a=orig.index('ubiattach /dev/ubi_ctrl -m 4')
    b=orig.index('sleep 1\nmknod /dev/keypad',a)
    replacement="""echo '[lab] /hlfs tmpfs in place of missing UBI'
mount -t tmpfs -o size=128m tmpfs /hlfs
mkdir -p /hlfs/hlcfg
cp /lab/RES_*.zip /hlfs/
"""
    if mode in ('romres','compat','compat-wire','compat-http'):
        replacement=replacement.replace('cp /lab/RES_*.zip /hlfs/', 'mkdir -p /hlfs/rom\ncp /lab/RES_*.zip /hlfs/rom/')
    for resource in sorted((work/'resources').glob('RES_*.zip')):
        add('lab/'+resource.name,resource.read_bytes(),0o100644)
    updated=orig[:a]+replacement+orig[b:]
    (run/'S80.patch').write_text(''.join(difflib.unified_diff(orig.splitlines(True),updated.splitlines(True),name,name+'.guest')))
    add(name,updated.encode())
if mode in ('compat','compat-wire','compat-http'):
    # Separate, minimal document root: static firmware landing page and ONLY its linked CGI.
    add('lab/www',b'',0o40755)
    add('lab/www/index.html',(root/'data/index.html').read_bytes(),0o100644)
    add('lab/www/content.cgi',b'#!/bin/sh\necho "[lab] exec /data/content.cgi" >/dev/console\ncd /data || exit 1\nexec /data/content.cgi\n')
    if mode=='compat-http':
        # This CGI emits HTML directly. Add the missing CGI header in this run only.
        wrapper=payload['lab/www/content.cgi'][0]
        wrapper=wrapper.replace(b'exec /data/content.cgi\n',b"printf 'Content-Type: text/html\\r\\n\\r\\n'\nexec /data/content.cgi\n")
        add('lab/www/content.cgi',wrapper)
        (run/'cgi-wrapper.sh').write_bytes(wrapper)
    add('lab/httpd.conf',b'*.cgi:/bin/sh\n',0o100644)
    observe=observe.replace(b'for n in ',b"""sleep 15
echo '[lab] explicit BusyBox httpd for compatibility test' >/dev/console
/bin/busybox httpd -f -vv -p 192.168.0.1:80 -c /lab/httpd.conf -h /lab/www >/dev/console 2>&1 &
for n in """)
add('init',init)
add('lab/observe',observe)
with gzip.open(work/'boot.cpio.gz','wb',compresslevel=1) as g:
    def write(data):
        g.write(data); g.write(b'\0'*(-len(data)%4))
    add('TRAILER!!!',b'',0)
    for i,(path,(data,bits,uid,gid,major,minor)) in enumerate(payload.items(),1):
        name=os.fsencode(path)+b'\0'
        fields=(i,bits,uid,gid,1,0,len(data),0,0,major,minor,len(name),0)
        write(b'070701'+b''.join(b'%08x'%x for x in fields)+name)
        write(data)
    g.write(b'\0'*(-g.tell()%512))
print(mode,len(payload)-1,'entries, compressed bytes:',(work/'boot.cpio.gz').stat().st_size)
