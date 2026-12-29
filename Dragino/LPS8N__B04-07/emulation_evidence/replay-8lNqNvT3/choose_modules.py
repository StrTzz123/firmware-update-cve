"""Add Malta bridge, OpenWrt packet filter dependencies and NIC modules for this Debian kernel."""
from pathlib import Path
import re
release='4.19.0-21-4kc-malta'
def norm(key):
    return key.replace('-','_')
mods={norm(f.stem):f for f in Path('_work/malta/lib/modules',release,'kernel').rglob('*.ko')}
chosen={}
def include(name):
    name=norm(name)
    if name in chosen: return
    if name not in mods: return
    src=mods[name]
    deps=re.search(rb'\x00depends=([^\x00]*)',src.read_bytes())
    assert deps, src
    for dep in deps[1].decode().split(','):
        if dep: include(dep)
    chosen[name]=src
for key in ['mii','pcnet32','bridge','crc32c_generic','8021q','evdev','xt_addrtype','xt_CT','xt_pkttype','iptable_raw','ip6table_raw','xt_REDIRECT','xt_MASQUERADE','xt_connmark','xt_mark','xt_tcpudp','xt_comment','xt_LOG']:
    include(key)
for cfg in sorted(Path('_work/rootfs/etc/modules.d').iterdir()):
    if cfg.name.startswith(('ipt-','nf','42-ip6','49-ipt')):
        for line in cfg.read_text().splitlines():
            if line.strip(): include(line.split()[0])
for name in ['mii','pcnet32','llc','stp','bridge']:
    assert name in chosen
for name in ['mii','pcnet32']:
    assert chosen[name].read_bytes()==(Path.home()/'datasets/kernels/mipseb/modules'/(name+'.ko')).read_bytes()
manifest=''.join(str(f)+'\n' for f in chosen.values())
Path('out/module-files.txt').write_text(manifest)
print('Matched',len(chosen),'modules')
