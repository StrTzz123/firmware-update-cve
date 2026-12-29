"""Read-only checks on the server's saved B10-25 run and its verification replay."""
from pathlib import Path
import json, re, subprocess
out=Path('out')
def check(root):
    assert (root/'boot.exit').read_text().strip()=='1'
    assert (root/'boot.log').read_bytes()==(root/'boot.json').read_bytes()
    assert json.loads((root/'boot.json').read_bytes())['outcome']=='UnsupportedArch'
    assert len((root/'blocks.tsv').read_text().splitlines())==511
    assert '1b9a7356c72bc61c295cb6642c40b5b3236b3f6465962a0aa1f076f8deee0e23' in (root/'layout.txt').read_text()
    assert b'Error: Cannot find a boot image file.' in (root/'rom_sys/console.log').read_bytes()
    for dst,src in [('console.log','console.log'),('netstat.txt','ss.raw'),('probes.txt','curl.stderr'),('response.raw','curl.stdout')]:
        assert (root/dst).read_bytes()==(root/'full'/src).read_bytes()
    log=(root/'console.log').read_bytes()
    for marker in (b'System startup OK',b'File olt.blob open error',b'801c5038',b'Task root suspend'):
        assert marker in log, marker
    monitor=(root/'full/monitor.log').read_text()
    assert monitor.count('pc=0x802ca318')>=2 and 'TCP[SYN_SENT]' in monitor
    assert (root/'full/curl.exit').read_text().strip()=='28'
    assert (root/'response.raw').stat().st_size==0
    port=re.search(r'127\.0\.0\.1:(\d+)',(root/'full/forward.txt').read_text())[1]
    assert '127.0.0.1:'+port in (root/'netstat.txt').read_text()
    print(root,'verified 510 blocks, SYS hash, early exit, ROM error, root suspension, curl timeout on',port)
    count=0
    for mon in sorted(root.glob('*/monitor.log')):
        d=mon.parent
        assert re.search(r'pid \d+ exit -?\d+\s*$',mon.read_text()), d
        size=(d/'trace.log').stat().st_size
        assert (d/'trace.size').read_text().strip()==f'total={size} saved={size}', d
        count+=1
    print(root,count,'VM exit records with complete captured QEMU trace streams')
check(out)
record=(out/'replay.log').read_text()
replay=Path(re.search('Results in (.+)',record)[1])
assert replay.parent.resolve()==out.resolve()
check(replay)
assert not Path('_work').exists()
ps=subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True)
assert ps.returncode in (0,1)
assert not any('B10-25-' in x for x in ps.stdout.splitlines())
print('Work directory absent. No B10-25 VM remains.')
