#!/usr/bin/env python3
"""Inspect the files from this run, independently of an active VM."""
import datetime, json, re, hashlib, subprocess
from pathlib import Path
D=Path(__file__).resolve().parent
base=D.parent
def check(ok,note):
    if not ok: raise RuntimeError(note)
    print('OK',note)
print(datetime.datetime.now(datetime.timezone.utc).isoformat())
check(hashlib.sha256((base/'sample.fw').read_bytes()).hexdigest()==(D/'sample.sha256').read_text().split()[0],'sample.fw SHA256 unchanged')
check(not (base/'_work').exists(),'_work removed')
check((D/'initramfs.sha256').read_bytes()==(D/'replay.Nbm3HMDR/initramfs.sha256').read_bytes(),'both original and both extended cpio hashes reproduced')
proc=subprocess.run(['pgrep','-a','qemu-system'],stdout=subprocess.PIPE)
check(proc.returncode in [0,1],'pgrep -a qemu-system completed')
(D/'pgrep.after.txt').write_bytes(proc.stdout)
check(b'B10-09-' not in proc.stdout and b'/lab_runs/B10-09/' not in proc.stdout,'no B10-09 QEMU process')
for s in ('console.log','netstat.txt','probes.txt','ss-host.txt'):
    check((D/s).read_bytes()==(D/'virt1'/s).read_bytes(),s+' primary copy identical')
for n in ['1','2']:
    name='boot' if n=='1' else 'boot2'
    b=(D/(name+'.json')).read_bytes()
    check(b==(D/(name+'.log')).read_bytes() and json.loads(b)['outcome']=='NoWebDaemon',name+' JSON equals stdout and outcome is NoWebDaemon')
    for stem in ('native','zimage'):
        p=D/(stem+n)
        check((p/'console.log').stat().st_size==0 and 'exit 0 elapsed_s' in (p/'run.txt').read_text(),p.name+' empty serial, runner reaped QEMU')
    p=D/('virt'+n)
    data=json.loads((p/'run.json').read_text())
    raw=(p/'console.log').read_bytes()
    check(data['final'] and data['exit']==0 and data['stopped_by_runner'] and b'=== DONE_B10_09 ===' in raw,p.name+' serial completed and runner stopped QEMU')
    check(b'Name:\tinit\r\n' in raw and b'Pid:\t1\r\n' in raw and b'/sbin/udevd' in raw and b'dvrdvs' in raw,p.name+' original init, udevd and console')
    check(b'/dev/hikded: No such file or directory' in raw and (b'Open hikded fail. errno[2]' if n=='1' else b'syntax error: unexpected "("') in raw,p.name+' startup error captured')
    net=(p/'netstat.txt').read_bytes()
    check(net==raw.split(b'=== BEGIN_NETSTAT ===',1)[1].split(b'=== END_NETSTAT ===',1)[0],p.name+' raw network excerpt preserved')
    check(b'netstat rc=0' in net and b'@/org/kernel/udev/udevd' in net and not re.search(rb'^(?:tcp|udp|\s*\d+:\s+\w+:)',net+raw.split(b'=== FINAL_SNAPSHOT ===')[-1],re.M),p.name+' no TCP/UDP entries, udev UNIX socket recorded')
    host='127.0.0.1:'+str(data['host_port'])
    ss=(p/'ss-host.txt').read_text()
    check(host in ss and ('pid='+str(data['pid'])+',') in ss and host+'-10.0.2.15:80' in data['cmd'],p.name+' host forward '+host+' owned by QEMU')
    curl=(p/'probes.txt').read_bytes()
    check(data['curl_exit']==56 and b'> GET / HTTP/1.1' in curl and b'Connection reset by peer' in curl and b'< HTTP/' not in curl,p.name+' GET / reset with no HTTP status')
    now=subprocess.run(['ss','-ltnp','sport','=',':'+str(data['host_port'])],check=True,capture_output=True).stdout
    check(('pid='+str(data['pid'])+',').encode() not in now,p.name+' forwarding process no longer listening')

