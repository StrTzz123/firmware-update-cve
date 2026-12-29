"""Keep a verbatim copy of the long boot on the main path and index all measurements."""
import json,re,shutil,sys
from pathlib import Path
out=Path(sys.argv[1])
def read(d,n):
    p=d/n
    return p.read_bytes() if p.exists() else b''
def manifest(d):
    v=json.loads((d/'vm.json').read_text())
    syslog=read(d,'system.txt').replace(b'\r',b'')
    v['snapshots']=[]
    for part in syslog.split(b'=== SYSTEM ')[1:]:
        lines=part.splitlines()
        v['snapshots'].append({
            'label':lines[0].split()[0].decode(),'uptime_s':lines[1].split()[0].decode(),
            'obiapp_pid':[int(x) for x in re.findall(rb'^ *(\d+)\s+\w+\s+\d+\s+\S+\s+\./obiapp\b',part,re.M)],
            'netstat_rows':[x.decode('utf8','replace') for x in lines if re.match(rb'^(?:tcp|udp)',x)],
            'proc_inet_rows':len(re.findall(rb'^\s*\d+:\s+[0-9A-F]{8,32}:[0-9A-F]{4} ',part,re.M)),
            'netstat_error':b'netstat: invalid option' in part})
    for c in v['curl']:
        fn='curl-%d-%s'%(c['stage'],c['guest'])
        raw=(d/(fn+'.stdout')).read_bytes()
        assert len(raw)==c['response_bytes'] and (d/(fn+'.stderr')).exists()
        c['http_status_line']=raw.partition(b'\r\n')[0][:128].decode('latin-1') if raw.startswith(b'HTTP/') else None
    return v
modes=['baseline','application','extended','display','full']
s={'helper':json.loads((out/'boot.json').read_text()),'primary':'full','runs':{m:manifest(out/m) for m in modes}}
for name in ['console.log','netstat.txt','system.txt','devices.txt','unix.txt','dmesg.log','probes.txt','qemu.command','qemu.stderr','vm.json']:
    p=out/s['primary']/name
    if p.is_file():
        shutil.copyfile(p,out/name)
        assert (out/name).read_bytes()==p.read_bytes()
(out/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n')
for k,v in s['runs'].items():
    print(k,v['start'],v['end'],v['qemu_rc'],v['finished'],len(v['curl']),v['snapshots'])
