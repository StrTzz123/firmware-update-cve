"""Verify the rootfs FIT range and the final evidence before removing _work."""
from pathlib import Path
from fit import props
import hashlib,json
O=Path(__file__).resolve().parent
w=Path('_work')
d=w/'sysupgrade-bo-rt622-g31'
t={(p,k):v for p,k,v,o in props((d/'kernel').read_bytes())}
root=(d/'root').read_bytes()
n=int.from_bytes(t['/rootfs','size'],'big')
sha1=hashlib.sha1(root[:n]).digest()
print('root bytes',len(root),'FIT rootfs size',n,'trailing bytes',len(root)-n)
print('FIT SHA1',t['/rootfs/hash@2','value'].hex(),'measured',sha1.hex())
assert sha1==t['/rootfs/hash@2','value']
assert (O/'boot.log').read_bytes()==(O/'boot.json').read_bytes()
assert sum('squashfs-root' in l for l in (O/'layout.txt').read_text().splitlines())==2749
print('layout 2749; boot.log == boot.json')
result=json.loads((O/'manual_boot.json').read_text())
assert result['qemu_exited'] and result['init_complete'] and result['fwupdated_in_last_ps']
guest=(O/'guest.log').read_bytes()
for name in ['ps.txt','netstat.txt','logread.txt','interfaces.txt','board-lan.txt']:
    snap=(O/name).read_bytes()
    assert len(snap)>50 and snap in guest
    print(name,len(snap),'bytes in guest.log')
assert (O/'console.log').read_bytes()==(O/'console.lan.log').read_bytes()
assert b'procd: - init complete -' in (O/'logread.txt').read_bytes()
assert b'/uhttpd' in (O/'netstat.txt').read_bytes()
assert len(result['probes'])==4
for p in result['probes']:
    raw=(O/p['raw']).read_bytes()
    assert raw in (O/'probes.txt').read_bytes()
    print(p['raw'],p['status'],len(raw))
    if p['request']=='GET /':
        assert p['matches_original_index'] and '200' in p['status']
    else:
        assert b'BO-RT622-G31 - UI' in raw and b'login.js' in raw
print('All three index bodies match /www/index.html. LuCI UI references login.js.')
