"""Collect results only from this run. A listening slirp port does not imply a guest service."""
import json,re,sys
from pathlib import Path
out=Path(sys.argv[1])
runs=[]
for rel in ['first','diag','vendor','v1/vendor','.','v1','vendor/direct','v1/vendor/direct','rc-trace','v1/rc-trace']:
    folder=out/rel
    m=json.loads((folder/'vm.json').read_text())
    assert 'end' in m
    m['path']=rel
    runs.append(m)
runs.sort(key=lambda x:x['start'])
for prev,nxt in zip(runs,runs[1:]):
    assert prev['end'] <= nxt['start'], (prev['path'],nxt['path'])
with (out/'runs.tsv').open('w') as f:
    print('directory','pid','start_utc','end_utc','qemu_exit','host_port','serial_bytes',sep='\t',file=f)
    for m in runs:
        print(m['path'],m['pid'],m['start'],m['end'],m['qemu_exit'],m.get('host_port') or '-',
              (out/m['path']/'console.log').stat().st_size,sep='\t',file=f)
summary={}
for version,rel in [('2.10.024','.'),('1.10.026','v1')]:
    d=out/rel
    m=next(r for r in runs if r['path']==rel)
    assert (d/'boot.log').read_bytes()==(d/'boot.json').read_bytes()
    con=(d/'console.log').read_text(errors='replace')
    trace=(d/'rc-trace'/'console.log').read_text(errors='replace')
    obs=(d/'observer.log').read_text(errors='replace')
    stats=(d/'netstat.txt').read_text(errors='replace')
    sockets=re.findall(r'^\s*\d+:\s+[0-9A-F]+:[0-9A-F]{4}.*$',stats,re.M)
    times=re.findall(r'^=== end (\d+)s',obs,re.M)
    assert len(times)==stats.count('$ /bin/netstat -an')>0
    for pr in m['probes']:
        if 'tag' in pr:
            assert (d/(pr['tag']+'.stdout')).stat().st_size==pr['bytes']
            assert (d/(pr['tag']+'.stderr')).is_file()
    summary[version]=dict(harness=json.loads((d/'boot.json').read_text())['outcome'],
        busybox_init='init started:' in con,serial_shell='Built-in shell' in con,
        board_profile_failed='Single FW Board Profile init failed.' in con,
        diagnostic_iss_exit=re.findall(r'/usr/bin/ISS.exe exit=(\d+)',trace),
        guest_ipv4=sorted(set(re.findall(r'inet addr:([0-9.]+)',obs))),
        observation_times_s=list(map(int,times)),proc_inet_rows=len(sockets),
        guest_netstat_listen_lines=stats.count('LISTEN'),
        host_loopback_port=m['host_port'],guest_tcp_port=80,
        curl_get_root=[{k:p.get(k) for k in ('tag','rc','bytes','skipped') if k in p} for p in m['probes']])
(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print('Recorded',len(runs),'nonoverlapping QEMU invocations')
