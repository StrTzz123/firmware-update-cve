#!/usr/bin/env python3
"""Produce a machine-readable index. The original byte streams stay in place."""
import re, hashlib, os, json
from pathlib import Path
O=Path(os.environ['O'])
def sha(b):
    return hashlib.sha256(b).hexdigest()
def read(dir,name):
    f=dir/name
    return f.read_bytes() if f.is_file() else b''
def attempt(dir):
    console=read(dir,'console.log')
    guest=read(dir,'guest.log')
    driver=read(dir,'qemu.log').decode(errors='replace').splitlines()
    probes=read(dir,'probes.txt').decode(errors='replace')
    result=dict(log_dir=str(dir.relative_to(O)),
        forward=json.loads(read(dir,'ports.json') or '{}'),
        init_is_firmware=b'/sbin/init' in guest and b'INIT: version 2.88 booting' in console,
        runlevel_3=b'Entering runlevel: 3' in console,
        config_ready=b'config inited' in console,
        web_started=b'Webs started.' in console,
        switch_restart=b'Switch detection failed! Force restart!' in console,
        reboot=b'reboot: Restarting system' in console,
        host_stopped_vm=b'Controlled shutdown' in read(dir,'qemu.log'),
        guest_uptimes_s=[float(t) for t in re.findall(rb'--- SNAPSHOT ---\r?\n([0-9.]+) ',guest)],
        guest_netstat=read(dir,'netstat.txt').decode(errors='replace').splitlines()[2:],
        guest_file_checksums={p.decode():h.decode() for h,p in re.findall(rb'(?m)^([0-9a-f]{64})  (/(?:usr/bin/smg/webspp|home/web/index.html))',guest)},
        qemu_status=driver[-1] if driver else None,
        probes=[])
    for meta in re.finditer(r'(?m)^# (\S+) (https?-\d+(?:-login)?)\n\$ (curl [^\n]+)\n',probes):
        stamp,name,command=meta.groups()
        raw=read(dir,name+'.raw')
        stderr=read(dir,name+'.stderr')
        headers,_,body=raw.partition(b'\r\n\r\n')
        loc=re.search(rb'(?mi)^location:\s*([^\r\n]+)',headers)
        exitcode=re.search(r'\[curl exit=(\d+), bytes=(\d+)\]',probes[meta.end():])
        result['probes'].append(dict(time=stamp,file=name+'.raw',url=command.split()[-1],
            curl_exit=int(exitcode[1]) if exitcode else None,bytes=len(raw),
            status_line=headers.split(b'\r\n',1)[0].decode('latin1') if headers else None,
            location=loc[1].decode('latin1') if loc else None,
            body_bytes=len(body),body_sha256=sha(body) if body else None,
            stderr=stderr.decode(errors='replace').strip()))
    return result
data=dict(sample_sha256=(O/'sample.sha256').read_text().split()[0],probe_tool=json.loads((O/'boot.json').read_text()),
          vendor_console_bytes=len(read(O,'console.vendor.retry.log')),
          arm_virt_with_switch=attempt(O/'with-switch'),arm_virt_without_switch=attempt(O))
(O/'results.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
