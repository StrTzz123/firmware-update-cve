#!/usr/bin/env python3
"""Summarize serial and curl evidence. Does not open any sockets."""
from pathlib import Path
import hashlib, json, re, sys
o=Path(sys.argv[1]).resolve()
original=(Path(__file__).resolve().parent.parent/'_work/rootfs/www/index.html')
dig=hashlib.sha256(original.read_bytes()).hexdigest() if original.exists() else (o/'index.sha256').read_text().split()[0]
if not (o/'index.sha256').exists():
    (o/'index.sha256').write_text(dig+'  www/index.html\n')
def text(d,name):
    f=d/name
    return f.read_text(errors='replace') if f.exists() else ''
def summarize(d):
    log=text(d,'console.log')
    net=text(d,'netstat.txt')
    ps=text(d,'ps.txt')
    proc=text(d,'run.log')
    info=text(d,'firmware.txt')
    checks={}
    for fname in sorted(d.glob('*.http')):
        packet=fname.read_bytes()
        head,sep,body=packet.partition(b'\r\n\r\n')
        report={'line':head.split(b'\r\n')[0].decode('latin1'), 'bytes':len(packet)}
        if 'root' in fname.stem:
            report['body_equals_squashfs_www_index']=bool(sep) and hashlib.sha256(body).hexdigest()==dig
        if 'luci' in fname.stem:
            title=re.search(rb'<title>([^<]*)</title>',body,re.I)
            report['title']=title.group(1).decode('utf-8','replace') if title else ''
            report['login_required']=b'x-luci-login-required: yes' in head.lower() and b'<form' in body and b'name="luci_password"' in body
        checks[fname.name]=report
    marker=log.find('==B16 RC_END==')
    return {'ports':json.loads(text(d,'ports.json') or '{}'),
            'kernel_ran_init':'Run /init as init process' in log,
            'procd_init':'procd: - init -' in log,
            'last_rc_marker':marker>=0,
            'procd_init_complete':'procd: - init complete -' in log,
            'guest_snapshots_s':re.findall(r'==B16 SNAP ([0-9.]+)==',log),
            'post_rc_snapshot':marker>=0 and '==B16 ENDSNAP==' in log[marker:],
            'guest_listeners':sorted(set((x[0],int(x[1]),x[2]) for x in re.findall(r'^(tcp\S*|udp\S*)\s+\d+\s+\d+\s+\S+:(\d+)\s+.*?\d+/([^\s]+)',net,re.M))),
            'legacy_daemon_in_final_ps':'/selfupgrade.lua' in ps,
            'upgrade2_in_final_ps':'/selfupgrade2.lua' in ps,
            'factory_read_error':"selfupgrade2.lua:144: bad argument" in log,
            'upgrade2_idle':bool(re.search(r'"state"\s*:\s*"IDLE"',info,re.I)),
            'synthetic_factory_present':'==B16 synthetic factory for this VM only==' in log,
            'curl':checks,'qemu_reaped':'QEMU exit ' in proc}
results={'index_sha256':dig, 'tool':json.loads(text(o,'boot.json') or '{}'), 'baseline':summarize(o)}
if (o/'fixture/console.log').is_file():
    results['fixture']=summarize(o/'fixture')
print(json.dumps(results,ensure_ascii=False,indent=2))
