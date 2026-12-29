#!/usr/bin/env python3
"""Summarize observed evidence, using raw streams as the source of truth."""
from pathlib import Path
import json, re, hashlib, sys
O = Path(__file__).resolve().parent
def read(name):
    return name.read_text(errors='replace') if name.is_file() else ''
result = {'probe_tool':json.loads(read(O/'boot.json')) if (O/'boot.json').exists() else None,
          'vendor_kernel':None, 'qemu_runs':{}}
if (O/'console.fw.log').exists():
    result['vendor_kernel']={'serial_bytes':(O/'console.fw.log').stat().st_size,
                             'exit':int(read(O/'qemu.fw.exit'))}
for tag in ['native','virt','defaults','ramcfg','lan','diagnostics']:
    d=O/tag
    if not (d/'run.log').is_file(): continue
    lines=read(d/'run.log').splitlines()
    kernel=read(d/'console.log')
    snapshots=read(d/'observer.log') or kernel
    states=[x for x in snapshots.split('=== SNAPSHOT ===')[1:] if '=== END SNAPSHOT ===' in x]
    probes=[]
    for rawfile in sorted(d.glob('*.raw')):
        raw=rawfile.read_bytes()
        scheme,idx=rawfile.stem.split('-')
        line=next((s for s in lines if f'{scheme} {idx} exit' in s),'')
        probes.append(dict(path=tag+'/'+rawfile.name,method='GET',target='/',bytes=len(raw),
                           status=raw.split(b'\r\n',1)[0][:100].decode('latin1') if raw else None,
                           curl_result=line,sha256=hashlib.sha256(raw).hexdigest()))
    if (d/"browser.http").exists():
        raw=(d/"browser.http").read_bytes()
        probes.append(dict(path=tag+"/browser.http",method="GET",target="/",bytes=len(raw),status=raw.split(b"\r\n",1)[0][:100].decode("latin1"),curl_exit=read(d/"browser.exit").strip(),sha256=hashlib.sha256(raw).hexdigest()))
    if (d/"index.http").exists():
        raw=(d/"index.http").read_bytes()
        probes.append(dict(path=tag+"/index.http",method="GET",target="/index.htm",bytes=len(raw),status=raw.split(b"\r\n",1)[0][:100].decode("latin1"),curl_exit=read(d/"index.exit").strip(),sha256=hashlib.sha256(raw).hexdigest()))
    watch=['Linux version ','B10-20: exec /init','init: Console is alive','procd: - ','Loading data from ',
           'The data center is Running','DUT_boot_up_done','init complete','Kernel panic']
    result['qemu_runs'][tag]={'start_utc':lines[0].split()[0],'end':lines[-1],
       'ports_guest_to_loopback':json.loads(read(d/'ports.json')),
       'serial_markers':[s[:250] for s in kernel.splitlines() if any(needle in s for needle in watch)],
       'pid1_procd_seen':bool(re.search(r'^\s*1\s+\S+\s+\d+\s+\S+\s+/sbin/procd',snapshots,re.M)),
       'boot_marker':'DUT_boot_up_done' in kernel,
       'completed_snapshots':len(states),'snapshots_with_lan_ip':snapshots.count('lan_ipaddr=192.168.1.1'),
       'probes':probes}
    if states:
        chunk=states[-1].split('=== END SNAPSHOT ===')[0]
        (d/'last-snapshot.txt').write_text(chunk.strip()+'\n')
(O/'summary.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
