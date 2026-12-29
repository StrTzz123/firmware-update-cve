"""Summarize the actual VM results separately from the failed original Python probe."""
from pathlib import Path
import json, shutil, sys
o=Path('out')
selected=sys.argv[1]
d=o/selected
vm=json.loads((d/'vm.json').read_text())
def val(f):
    p=d/f
    return p.read_text(errors='replace') if p.exists() else ''
def status(f):
    return next((pr['status'] for pr in vm['probes'] if pr['file']==f),'')
ev={'init_complete': 'procd: - init complete -' in val('logread.txt'),
    'rc_end': 'rc.d reached S99zz_lab' in val('console.log'),
    'procd_pid1': '1 procd' in val('processes.txt').splitlines(),
    'uhttpd_listens': ':80 ' in val('netstat.txt') and '/uhttpd' in val('netstat.txt'),
    'root_http_200': ' 200 ' in status('root.http'),
    'repeat_http_200': ' 200 ' in status('root-repeat.http')}
for f in ['console.log','netstat.txt','dmesg.txt','logread.txt','ip.txt']:
    if (d/f).is_file(): shutil.copyfile(d/f,o/f)
with (o/'probes.txt').open('wb') as fp:
    for pr in vm['probes']:
        fp.write((f"\n===== {pr['time']} | exit={pr['exit']} =====\n$ {pr['command']}\n----- stderr -----\n").encode())
        fp.write((d/pr['file']).with_suffix('.trace').read_bytes())
        fp.write(b'----- stdout -----\n')
        result=(d/pr['file']).read_bytes()
        assert len(result)==pr['bytes']
        fp.write(result)
        fp.write(b'\n')
summary={'source':'summarize.py, QEMU full-system fallback, not output of emu_boot_probe.py',
         'selected':selected,'arch':'mipseb','web_daemon':'uhttpd',
         'stock_probe':{'exit':int((o/'boot.exit').read_text()),'log':'boot.log',
          'json_by_probe':(o/'probe-original.json').exists(),
          'last_line':(o/'boot.log').read_text(errors='replace').strip().splitlines()[-1:]},
         'kernel':'4.19.0-21-4kc-malta','rootfs':'sample.fw SquashFS @ 0x160000',
         'outcome':'InitCompleteHTTP200' if all(ev.values()) else 'CheckLogs',
         'evidence':ev,'host_port':vm['host_port'],'guest':vm['guest'],'guest_port':vm['guest_port'],
         'port_forwards':{'80':vm['host_port']},'probes':vm['probes'],'vm_log':selected+'/vm.json',
         'recorded_runs':{x.parent.name:json.loads(x.read_text())['outcome'] for x in sorted(o.glob('0*-*/vm.json'))}}
for pr in summary['probes']:
    pr['file']=selected+'/'+pr['file']
(o/'boot.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
print(summary['outcome'],ev)
if not all(ev.values()): sys.exit(2)
