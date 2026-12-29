#!/usr/bin/env python3
"""Summarize the two mature runs. Keep serial and curl logs verbatim."""
import json, re
from pathlib import Path
base=Path(__file__).resolve().parent
def read_run(root):
    result=json.loads((root/'vm.json').read_text())
    raw=(root/'console.log').read_bytes()
    net=(root/'netstat.txt').read_bytes()
    samples=re.findall(rb'LAB_NET_BEGIN\r?\n(.*?)LAB_NET_END', net, re.S)
    assert samples and raw.count(b'LAB_NET_BEGIN')==len(samples)
    states=[]
    for block in samples:
        assert b'Active Internet connections' in block and b'netstat:' not in block
        assert all(b'/proc/net/'+x+b'\r\n' in block for x in (b'tcp',b'tcp6',b'udp',b'udp6'))
        states.append(dict(guest_uptime_s=float(block.split()[0]),
                      socket_rows=[s.decode('utf-8','replace') for s in block.splitlines()
                                   if re.match(rb'^(?:tcp|udp|\s*\d+:)',s)]))
    for record in result['get']:
        i=record['elapsed_s']
        trace=(root/f'curl-{i}.stderr').read_bytes()
        ss=(root/f'host-ss-{i}.txt').read_bytes()
        assert f"pid={result['pid']},".encode() in ss
        assert f"127.0.0.1:{result['host_port']}".encode() in ss
        assert b'> GET / HTTP/1.1' in trace
        assert (root/f'curl-{i}.raw').stat().st_size==record['bytes']
        record['curl_final_line']=trace.splitlines()[-1].decode('utf-8','replace')
    result['guest_net_samples']=states
    result['init_prompt']=b'/ # ' in raw
    result['nos_pid_ps']=sorted(set(map(int,re.findall(rb'^\s*(\d+)\s+0\s+\./nos\r?$',raw,re.M))))
    result['process_states']=[s.decode() for s in re.findall(rb'^State:\s*([^\r\n]+)',raw,re.M)]
    result['signals']=[s.decode() for s in re.findall(rb'recv signal [^\r\n]+',raw)]
    result['module_errors']=[s.decode() for s in re.findall(rb"insmod: can't insert '[^']+': invalid module format",raw)]
    result['interfaces']=sorted(set(s.decode() for s in re.findall(rb'^(\S+)\s+Link encap:',net,re.M)))
    return result
runs={'.':read_run(base)}
for folder in sorted(base.glob('replay-*/')):
    if (folder/'cleanup.txt').exists() and (folder/'netstat.txt').exists():
        runs[folder.name]=read_run(folder)
print(json.dumps(runs,ensure_ascii=False,indent=2))
