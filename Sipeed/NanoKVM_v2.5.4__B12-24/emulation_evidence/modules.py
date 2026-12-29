"""Copy just the modules needed by a RISC-V virt guest in dependency order."""
from pathlib import Path
import lzma, re
src = next(Path('_work/linux/usr/lib/modules').glob('6.*'))
target = Path('_work/ram/modules')
target.mkdir(parents=True,exist_ok=True)
def key(p):
    return Path(p).stem.replace('-','_')
catalog = {key(p): p for p in (src/'modules.order').read_text().splitlines()}
builtin = {key(p) for p in (src/'modules.builtin').read_text().splitlines()}
seen=set()
order=[]
def add(name):
    name=name.replace('-','_')
    if not name or name in seen or name in builtin: return
    seen.add(name)
    if name not in catalog:
        print('not modular:',name)
        return
    data = lzma.decompress((src/(catalog[name]+'.xz')).read_bytes())
    for deps in re.findall(rb'\x00depends=([A-Za-z0-9_,-]*)\x00',data):
        for d in deps.decode().split(','): add(d)
    (target/(name+'.ko')).write_bytes(data)
    order.append(name)
    print(name, catalog[name])
for n in '''virtio_mmio virtio_blk virtio_net virtio_rng crc32c_generic ext4
            nls_cp437 nls_iso8859-1 nls_ascii nls_utf8 vfat configfs
            nf_tables nft_compat nft_ct xt_state xt_conntrack xt_tcpudp
            ip_tables iptable_filter inet_diag tcp_diag udp_diag unix_diag'''.split(): add(n)
(target/'order').write_text(' '.join(order)+'\n')
