"""Extract both supplied FIT zImages, their built-in newc archives and the main program."""
from pathlib import Path
import zlib, lzma, stat, struct, re, os, hashlib, subprocess
def digest(data):
    return hashlib.sha256(data).hexdigest()
for rev in ('R1','R2'):
    img, = Path('_work/fw').glob('*/*_'+rev+'.0_*.img')
    target=Path('_work')/rev
    root=target/'rootfs'
    root.mkdir(parents=True)
    b=img.read_bytes()
    assert b[0x100:0x104]==bytes.fromhex('d00dfeed')
    off=0x1d4
    size=struct.unpack_from('>I',b,off-8)[0]
    z=b[off:off+size]
    assert z[36:40]==bytes.fromhex('18286f01') and len(z)==struct.unpack_from('<I',z,44)[0]
    print('\n###',rev,img, 'FIT @ 0x100 / Broadcom iProc Linux zImage @ 0x1d4',len(z),digest(z))
    (target/'zImage').write_bytes(z)
    x=zlib.decompress(b[0x48ec:],31)
    print('gzip @ 0x48ec decompressed kernel',len(x),digest(x))
    print(x[x.index(b'Linux version '):].split(b'\0',1)[0].decode())
    config=zlib.decompress(x[x.index(b'IKCFG_ST')+8:],31)
    Path(os.environ.get('B09_LOGDIR','out'),rev+'.kernel.config').write_bytes(config)
    print('\n'.join(i for i in config.decode().splitlines() if re.search(r'CONFIG_(MACH_GH2|ARCH_XGS_IPROC|ARCH_VIRT|CPU_BIG_ENDIAN|CPU_ENDIAN_BE8|SERIAL_AMBA_PL011|VIRTIO_MMIO|CMDLINE=|INITRAMFS_SOURCE)',i)))
    for dt in re.finditer(b'\xd0\x0d\xfe\xed',b[off+size:]):
        pos=off+size+dt.start()
        blob=b[pos:pos+struct.unpack_from('>I',b,pos+4)[0]]
        print('FDT @',hex(pos),len(blob),re.findall(rb'[\x20-\x7e]{7,}',blob)[:9])
        (target/('devicetree-%x.dtb'%pos)).write_bytes(blob)
    start=re.search(rb'070701[0-9a-fA-F]{104}\.\x00',x).start()
    archive=x[start:]
    p=0
    print('newc initramfs in decompressed kernel @',hex(start))
    print('mode uid:gid size device path')
    while True:
        assert archive[p:p+6]==b'070701'
        ino,mode,uid,gid,nlink,tm,size,dmaj,dmin,rmaj,rmin,ns,crc=[int(archive[p+j:p+j+8],16) for j in range(6,110,8)]
        name=archive[p+110:p+110+ns-1].decode()
        dataoff=(p+110+ns+3)&~3
        data=archive[dataoff:dataoff+size]
        p=(dataoff+size+3)&~3
        if name=='TRAILER!!!':
            break
        path=root/name
        assert not name.startswith('/') and '..' not in Path(name).parts and (path==root or path.parent.resolve().is_relative_to(root.resolve()))
        assert not path.is_symlink()
        print(stat.filemode(mode),f'{uid}:{gid}',size,f'{rmaj}:{rmin}',name,'-> '+os.fsdecode(data) if stat.S_ISLNK(mode) else '')
        if path==root: continue
        path.parent.mkdir(exist_ok=True,parents=True)
        if stat.S_ISDIR(mode): path.mkdir(exist_ok=True)
        elif stat.S_ISREG(mode):
            path.write_bytes(data)
            path.chmod(0o700 if mode & 0o111 else 0o600)
        elif stat.S_ISLNK(mode): path.symlink_to(os.fsdecode(data))
        # Device nodes are preserved in the original cpio, never created on host.
    cpio=archive[:p]
    (target/'root.cpio').write_bytes(cpio)
    print('root.cpio',len(cpio),digest(cpio))
    nos=lzma.decompress((root/'nos.lzma').read_bytes(),format=lzma.FORMAT_ALONE)
    (target/'nos').write_bytes(nos)
    print('nos.lzma -> nos',len(nos),digest(nos),flush=True)
    for f in (target/'zImage',target/'root.cpio',root/'nos.lzma',target/'nos',root/'nos_console',root/'bin/busybox',root/'lib/ld-2.18.so'):
        subprocess.run(['file',str(f)],check=True)
        if f.read_bytes()[:4]==b'\x7fELF':
            subprocess.run(['readelf','-h',str(f)],check=True)
            subprocess.run(['readelf','-A',str(f)],check=True)
