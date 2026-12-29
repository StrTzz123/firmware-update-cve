import json, os, pathlib, shutil, subprocess
out=pathlib.Path(os.environ['OUT'])
runs=[]
for name in ('attempt1','attempt2','attempt3'):
    p=out/name
    r=json.loads((p/'run.json').read_text())
    print(name,r['pid'],r['start'],r['stop'],r['end_reason'])
    log=(p/'console.log').read_bytes()
    assert b'INIT: Entering runlevel: 3' in log
    assert b'===ENDNET sysv===' in log
    if b'===DONE===' not in log:
        assert b'INIT: Switching to runlevel: 0' in log
        print('  guest shutdown interrupted observation after sysv')
    for probe in r['probes']:
        raw=(p/('curl-'+probe['stage']+'.raw')).read_bytes()
        assert len(raw)==probe['bytes']
        print(' ',probe['stage'],probe['exit'],len(raw),probe['status'])
    runs.append(r)
assert all(a['stop']<=b['start'] for a,b in zip(runs,runs[1:]))
for f in ('console.log','netstat.txt','probes.txt'):
    shutil.copyfile(out/'attempt1'/f,out/f)
print('pgrep -a qemu-system (unrelated command lines omitted)')
q=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
assert q.returncode in (0,1)
for line in q.stdout.splitlines():
    pid,cmd=line.split(' ',1)
    if 'B09-02-compat' in cmd and str(out/'attempt') in cmd:
        print('Unexpected running VM',pid)
        raise RuntimeError('VM still running')
    print(pid,cmd.split()[0],'unrelated')
for r in runs:
    assert not any(line.startswith(str(r['pid'])+' ') for line in q.stdout.splitlines())
    print("QEMU pid",r['pid'],"absent")
    listeners=subprocess.check_output(['ss','-lntH','sport = :'+str(r['host_port'])])
    print('port',r['host_port'],'no listener' if not listeners else 'now in use')
