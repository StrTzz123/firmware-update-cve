"""Build an additional initramfs layer and a disposable blank SD card. Run from B14-23."""
from pathlib import Path
import os, tarfile, re, struct, subprocess, shutil
W=Path(os.environ['W'])
O=Path(os.environ['O'])
layer=W/'layer'
ver='6.1.0-50-arm64'
moddir=layer/'lib/modules'/ver
moddir.mkdir(parents=True,exist_ok=True)
(layer/'etc').mkdir(exist_ok=True)
def norm(s):
    return s.replace('-','_')
with tarfile.open(W/'linux.tar') as tf:
    ko={norm(Path(t.name).stem):t for t in tf if t.name.endswith('.ko')}
    (W/'kernel.config').write_bytes(tf.extractfile('./boot/config-'+ver).read())
    deps={}
    def add(name):
        name=norm(name)
        if name in deps: return
        blob=tf.extractfile(ko[name]).read()
        req=re.search(rb'\x00depends=([^\x00]*)\x00',blob)[1].decode().strip()
        names=[norm(x) for x in req.split(',') if x]
        for d in names: add(d)
        (moddir/(name+'.ko')).write_bytes(blob)
        deps[name]=names
    want="""virtio_pci virtio_net virtio_rng sdhci_pci crc32c_generic ext4 vfat nls_cp437
    nls_ascii nls_utf8 tcp_diag udp_diag unix_diag tun af_key xfrm_user xfrm_interface
    esp4 esp6 ah4 ah6 af_alg algif_hash algif_skcipher 8021q bridge vrf dummy veth
    nf_conntrack nft_nat nft_ct nfnetlink_log nf_log_syslog nft_log nft_limit nft_masq
    nft_reject nft_reject_inet nft_counter nft_fib nft_fib_inet nft_chain_nat
    nf_tables nft_compat nft_quota nft_redir nft_hash nft_numgen nft_socket
    mpls_router mpls_iptunnel ip_tunnel ip_gre ipip ip6_tunnel vxlan
    ppp_generic pppoe ppp_async ppp_mppe pppox l2tp_ppp nfnetlink_queue""".split()
    for item in want:
        if item in ko: add(item)
    (moddir/'modules.dep').write_text(''.join(k+'.ko: '+' '.join(d+'.ko' for d in v)+'\n' for k,v in deps.items()))
    (layer/'load-modules').write_text(''.join('insmod /lib/modules/'+ver+'/'+n+'.ko || echo "LAB insmod failed: '+n+'"\n' for n in deps))
    (O/'modules.txt').write_text(''.join(ko[k].name+'\n' for k in deps))
    print('Selected modules',len(deps))
s=(W/'rootfs/etc/inittab').read_text()
needle='::sysinit:/bin/sh /sbin/fsck'
assert s.count(needle)==1
s=s.replace(needle,'::sysinit:/bin/sh /lab.sh\n'+needle)
s=s.replace('::respawn:/qtech/qdman','::sysinit:/bin/touch /tmp/lab-sysinit-complete\n::respawn:/qtech/qdman')
(layer/'etc/inittab').write_text(s)
(O/'inittab.lab').write_text(s)
shutil.copyfile(O/'guest.sh',layer/'lab.sh')
with (W/'boot.cpio').open('wb') as dest:
    with (W/'root.cpio').open('rb') as src: shutil.copyfileobj(src,dest)
    dest.flush()
    names=sorted(str(p.relative_to(layer)) for p in layer.rglob('*'))
    subprocess.run(['cpio','--quiet','-o','-H','newc','--owner=0:0'], cwd=layer,
                   input=('\n'.join(names)+'\n').encode(),stdout=dest,check=True)
# Only the guest formats FAT. Preformat ext3 at the two offsets inside this disposable file.
mbr=bytearray(512)
for i,(kind,base,size) in enumerate([(12,1,127),(131,128,128),(131,256,256)]):
    struct.pack_into('<B3sB3sII',mbr,446+i*16,0,b'\xfe\xff\xff',kind,b'\xfe\xff\xff',2048*base,2048*size)
mbr[510:]=b'\x55\xaa'
with (W/'sd.raw').open('wb') as disk:
    disk.write(mbr)
    disk.truncate(512*1024**2)
with (W/'boot.cpio').open('rb') as f:
    f.seek((W/'root.cpio').stat().st_size)
    assert f.read(6)==b'070701'
for base,size in ((128,128),(256,256)):
    subprocess.run(['mkfs.ext3','-F','-q','-b','4096','-E',f'offset={base*1048576},nodiscard,lazy_itable_init=1,lazy_journal_init=1',str(W/'sd.raw'),str(size*256)],check=True)
assert (W/'sd.raw').stat().st_size==512*1024**2
print('RAM archive size',(W/'boot.cpio').stat().st_size)
