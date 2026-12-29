"""Build the guest cpio as an ordinary host user. Never follow vendor symlinks."""
import gzip, os, re, stat
from pathlib import Path
base=Path.cwd()
work=base/'_work'
out=Path(__file__).resolve().parent
root=work/'rootfs'
kernel_dir=Path.home()/'datasets/kernels'
modules=kernel_dir/'malta_419_modules'
ino=0
def entry(f,name,mode,data=b'',major=0,minor=0):
    global ino
    ino+=1
    key=os.fsencode(name)+b'\x00'
    fields=(ino,mode,0,0,1,0,len(data),0,0,major,minor,len(key),0)
    h=b'070701'+b''.join(b'%08x'%n for n in fields)+key
    f.write(h+b'\x00'*(-len(h)%4))
    f.write(data+b'\x00'*(-len(data)%4))
def tree(f,folder):
    for path in sorted(folder.iterdir()):
        mode=path.lstat().st_mode
        name=path.relative_to(root).as_posix()
        if stat.S_ISLNK(mode):
            entry(f,name,mode,os.fsencode(os.readlink(path)))
        elif stat.S_ISDIR(mode):
            entry(f,name,mode)
            tree(f,path)
        elif stat.S_ISREG(mode):
            entry(f,name,mode,path.read_bytes())
        else:
            raise ValueError(name)
with gzip.GzipFile(str(work/'boot.cpio.gz'),'wb',compresslevel=1,mtime=0) as f:
    tree(f,root)
    print('vendor files, symlinks and directories (excludes root)',ino)
    count=0
    for line in (out/'layout.txt').read_text().splitlines():
        m=re.match(r'^([cb])([rwx-]{9})\s+0/0\s+(\d+),\s*(\d+)\s+\S+\s+\S+\s+squashfs-root/(dev/\S+)$',line)
        if m:
            kind,perm,maj,minor,name=m.groups()
            mode=(stat.S_IFCHR if kind=='c' else stat.S_IFBLK) | int(''.join('0' if x=='-' else '1' for x in perm),2)
            entry(f,name,mode,b'',int(maj),int(minor))
            count+=1
    assert count==137,count
    print('original device nodes in cpio',count)
    entry(f,'lab',0o40755)
    for n in ['mii.ko','pcnet32.ko']:
        entry(f,'lab/'+n,0o100644,(modules/n).read_bytes())
    extra=work/'linux/lib/modules/4.19.0-21-4kc-malta/kernel'
    mods="""net/llc/llc net/802/stp net/802/mrp net/802/garp net/8021q/8021q net/bridge/bridge net/bridge/br_netfilter
crypto/crc32c_generic lib/libcrc32c net/ipv4/netfilter/nf_defrag_ipv4 net/ipv6/netfilter/nf_defrag_ipv6 net/netfilter/nf_conntrack
net/netfilter/x_tables net/ipv4/netfilter/ip_tables net/netfilter/nf_nat net/ipv4/netfilter/nf_nat_ipv4 net/ipv4/netfilter/iptable_nat net/ipv4/netfilter/iptable_filter
drivers/net/dummy""".split()
    for name in mods:
        path=extra/(name+'.ko')
        entry(f,'lab/'+path.name,0o100644,path.read_bytes())
    entry(f,'lab/modules',0o100644,(' '.join(Path(m).name+'.ko' for m in mods)+'\n').encode())
    entry(f,'lab/busybox',0o100755,(work/'tools/bin/busybox').read_bytes())
    for n in ['init','observe.sh']:
        entry(f,'lab/'+n,0o100755,(out/n).read_bytes())
    entry(f,'TRAILER!!!',0)
    print('entries including trailer',ino)
