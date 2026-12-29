"""Validate evidence and check that recorded children have been reaped."""
import json,subprocess,re
from pathlib import Path
out=Path('out'); base=Path.cwd()
rows=json.loads((out/'summary.json').read_text())
assert rows
p=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
assert p.returncode in (0,1)
lines=p.stdout.splitlines()
(out/'qemu_after.txt').write_text(''.join(' '.join(line.split()[:2])+'\n' for line in lines))
print('pgrep -a qemu-system | awk \'{print $1,$2}\'')
print((out/'qemu_after.txt').read_text(),end='')
assert not any(str(base/'_work') in line or str(base/'out') in line for line in lines)
print('Processes with this run path: 0')
for entry in rows:
    d=out/entry['run']
    assert entry['reaped'] and entry['observation_complete'] and entry['snapshots'],entry['run']
    assert not any(line.startswith(str(entry['pid'])+' ') for line in lines)
    for name in ['console.log','dmesg.log','netstat.txt','ss_host.txt','observation.log','probes.stderr','qemu.cmd']:
        assert (d/name).stat().st_size>0,(d,name)
    assert f"pid={entry['pid']}," in (d/'ss_host.txt').read_text()
    print(f"{d.name}: pid={entry['pid']} reaped, {len(entry['snapshots'])} guest snapshots, host forward verified")
for a,b in zip(rows,rows[1:]): assert a['end_utc']<=b['start_utc']
print('Overlapping guest runs: 0')
print('Sample check:',subprocess.check_output(['sha256sum','-c','out/sample.sha256'],text=True).strip())
