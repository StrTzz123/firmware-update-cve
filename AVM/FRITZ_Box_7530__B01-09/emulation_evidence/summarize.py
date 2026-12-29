#!/usr/bin/env python3
"""Build a small index of evidence; retain raw serial logs as the source of truth."""
import json, re, sys
from pathlib import Path
out = Path(sys.argv[1])
summary = dict(sample_sha256=(out/'sample.sha256').read_text().split()[0],
               harness=json.loads((out/'boot.json').read_text()),runs={})
for name in sys.argv[2:]:
    root = out/name
    console = (root/'console.log').read_bytes().decode('utf-8','replace')
    log = (root/'run.log').read_text()
    state = summary['runs'][name] = {}
    state['start'], _, http, https = log.splitlines()[0].split()
    state['qemu_pid'] = int(log.splitlines()[1].split()[1])
    state['qemu_exit'] = int(re.search(r'qemu exit (-?\d+)', log)[1])
    state['targets_reached'] = list(dict.fromkeys(re.findall(r'reached target (\S+\.target)',console)))
    state['services_notified_ready'] = sorted(set(re.findall(r'Info: (\S+)\.service notified: ready',console)))
    state['services_exit_error_seen'] = sorted(set(re.findall(r'Info: (\S+)\.service exit error',console)))
    state['snapshots'] = len(re.findall('=== LAB END SNAP ',console))
    rows = []
    for chunk in re.findall(r'=== LAB NETSTAT ===(.*?)=== LAB END NETSTAT ===',console,re.S):
        table = []
        for line in chunk.splitlines():
            fields = line.split()
            if len(fields)>=6 and fields[0] in ('tcp','udp','tcp6','udp6') and fields[1].isdigit():
                table.append(dict(protocol=fields[0],local=fields[3],process=fields[-1]))
        rows.append(table)
    state['last_netstat_snapshot'] = rows[-1] if rows else []
    state['tcp_listeners_seen'] = sorted(set(row['local']+' '+row['process'] for snap in rows for row in snap if row['protocol'].startswith('tcp')))
    state['probes'] = {}
    exits = re.findall(r'curl exit (\d+) bytes (\d+)',log)
    for (scheme,port,guest),(rc,n) in zip([('http',http,80),('https',https,443)],exits):
        resp = (root/(scheme+'.raw')).read_bytes()
        assert len(resp)==int(n)
        state['probes'][scheme] = dict(method='GET', path='/', host_header='fritz.box',
                    forwarded_from='127.0.0.1:'+port,guest='192.168.178.1:'+str(guest),
                    curl_exit=int(rc),bytes=len(resp),
                    status_line=resp.splitlines()[0].decode('latin1') if resp.startswith(b'HTTP/') else None)
    if (root/'ip-host.raw').exists():
        resp=(root/'ip-host.raw').read_bytes()
        state['probes']['http_ip_host'] = dict(method='GET',path='/',host_header='192.168.178.1',
            forwarded_from='127.0.0.1:'+http,guest='192.168.178.1:80',
            curl_exit=int((root/'ip-host.log').read_text().split()[-1]),bytes=len(resp),
            status_line=resp.splitlines()[0].decode('latin1') if resp.startswith(b'HTTP/') else None)
(out/'summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
