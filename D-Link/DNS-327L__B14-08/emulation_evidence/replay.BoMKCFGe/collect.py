from pathlib import Path
import sys, json, hashlib, shutil, re
d=Path('out')
src=d/sys.argv[1]
r=json.loads((src/'run.json').read_text())
assert 'end_utc' in r and r['remaining']==[]
data=(src/'console.log').read_bytes()
for f in ['console.log','host_ss.txt','netstat.txt','probes.txt','probes.err','login.txt','login.err','run.json','invocation.txt']:
 if (src/f).exists(): shutil.copyfile(src/f,d/f)
snapshots=re.findall(rb'=== B14-08 SNAP ===\r?\n(.*?)=== B14-08 END ===',data,re.S)
if snapshots:
 last=snapshots[-1]
 (d/'last_snapshot.txt').write_bytes(last)
 if b'=== B14-08 NETSTAT ===' in last:
  assert (d/'netstat.txt').read_bytes() in last
r['snapshots']=len(snapshots)
r['boot_finished_observed']=b'B14-08 boot_finished=yes' in data
r['original_init_seen']=b"'/etc/rc.sh'" in data and b'/usr/local/modules/script/system_init' in data
r['dhcp_lease_observed']=b'Lease of 10.0.2.15 obtained' in data
ref=Path('_work/rootfs/usr/local/modules/web/pages/login.html').read_bytes()
r['reference']={'file':'/usr/local/modules/web/pages/login.html','bytes':len(ref),'sha256':hashlib.sha256(ref).hexdigest()}
for p in r['probes']:
 raw=(src/p['file']).read_bytes()
 head,sep,body=raw.partition(b'\r\n\r\n')
 assert len(body)==p['body_bytes'] and hashlib.sha256(body).hexdigest()==p['sha256']
 p['identical_to_login_html']=bool(sep and ref==body)
(d/'verification.json').write_text(json.dumps(r,indent=2)+'\n')
print(r['boot_finished_observed'],r['original_init_seen'],r['dhcp_lease_observed'],[(p['status'],p['body_bytes'],p['identical_to_login_html']) for p in r['probes']])
if not (r['boot_finished_observed'] and r['original_init_seen'] and
        all(any(p['file']==name and p['status']=='HTTP/1.1 200 OK' and p['exit']==0 and p['identical_to_login_html']
                for p in r['probes']) for name in ['probes.txt','login.txt'])):
 raise SystemExit('See verification.json for incomplete boot or failed page checks')
