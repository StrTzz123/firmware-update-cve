#!/usr/bin/env python3
import json, re, collections, os, sys
from pathlib import Path
from shutil import copyfile
o=Path('out')
root=o/'ppc'
def read(d,k):
    p=d/k
    return p.read_text(errors='replace').strip() if p.exists() else ''
def size(d,k):
    p=d/k
    return p.stat().st_size if p.exists() else '-'
with (root/'runs.tsv').open('w') as f:
    print('case','pid','qemu_exit','last_NIP','uart0_B','uart1_B','trace_stderr_B','recorded_exceptions','first_non_TLB_timer_diagnostic',sep='\t',file=f)
    for d in sorted((p.parent for p in root.glob('*/cmd.txt')),key=lambda p:(p/'cmd.txt').stat().st_mtime_ns):
        trace=read(d,'trace.log')
        ips=re.findall(r'^NIP (\w+)',read(d,'monitor.txt'),re.M)
        counts=collections.Counter(re.findall(r'Raise exception at \w+ => (\w+)',trace))
        first=next((l for l in trace.splitlines() if not any(x in l for x in ['=> ITLB','=> DTLB','=> DECR','0x4FFFFFFFC','0x4FFFFF80']) and re.search('exception|error|invalid|qemu-system|unimp',l,re.I)), '-')
        print(d.name,read(d,'pid'),read(d,'exit'),ips[-1] if ips else '-',size(d,'console.log'),size(d,'serial1.log'),read(d,'trace.bytes'),json.dumps(counts),first,sep='\t',file=f)
lan=root/'observe-lan'
for src,dest in [('console.log','console.log'),('serial1.log','serial1.log'),('listening.txt','netstat.txt'),('curl.stdout','http.raw'),('curl.stderr','curl.stderr'),('exceptions-36s.log','kernel.log'),('edr-36s.txt','edr.txt')]:
    if (lan/src).exists():copyfile(lan/src,o/dest)
with (o/'probes.txt').open('wb') as f:
    for k in ['curl.cmd','curl.stdout','curl.stderr','curl.exit']:
        p=lan/k
        f.write(f'--- {k} ({size(lan,k)} bytes) ---\n'.encode())
        if p.exists():
            data=p.read_bytes()
            f.write(data)
            if data and not data.endswith(b'\n'):f.write(b'\n')
port=read(lan,'host_port')
data={'probe_program':json.loads((o/'boot.json').read_text()),'manual_case':str(lan),'qemu_pid':read(lan,'pid'),'loopback_host_port':int(port) if port else None,'forward_target_only':'10.0.2.15:80','curl_exit':read(lan,'curl.exit'),'curl_stdout_bytes':size(lan,'curl.stdout'),'uart0_bytes':size(lan,'console.log'),'uart1_bytes':size(lan,'serial1.log'),'guest_exceptions':read(lan,'exceptions-36s.log').count('Exception current instruction address:'),'guest_fatal_task_message':'fatal kernel task-level exception!' in read(lan,'edr-36s.txt')}
(o/'manual.json').write_text(json.dumps(data,indent=2)+'\n')
