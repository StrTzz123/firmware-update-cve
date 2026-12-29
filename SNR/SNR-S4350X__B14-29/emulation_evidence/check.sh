#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B14-29"
export PYTHONDONTWRITEBYTECODE=1
for s in out/*.sh; do bash -n "$s"; done
"$HOME/.conda/envs/iotverify/bin/python" - <<'PY'
from pathlib import Path
import ast,json,re
o=Path('out')
for p in o.glob('*.py'): ast.parse(p.read_text())
def raw(f): return (o/f).read_bytes()
assert json.loads(raw('boot.json'))['outcome']=='UnsupportedArch' and raw('boot.log')==raw('boot.json')
assert raw('layout.txt').count(b'Machine:                           AArch64')==4
assert raw('console.log').count(b'special device /dev/mtdblock3 does not exist.')==5
assert raw('netstat.txt').count(b'=== netstat -lntup ===')==8
assert {int(s.split()[3].split(b':')[-1]) for s in raw('netstat.txt').splitlines() if s.startswith((b'tcp ',b'udp '))}=={53,5355}
assert raw('probes.txt').count(b'wget exit=1')==8
assert raw('full.request').startswith(b'GET / HTTP/1.1\r\n') and len(raw('full.request'))==94
assert not raw('full.curl.stdout') and b'curl: (52)' in raw('full.curl.stderr')
assert b'Id=multi-user.target\nActiveState=active' in raw('guest-full.log')
assert b'ConnectionRefusedError [Errno 111]' in raw('guest-full.log')
assert b'comm="nos" exe="/nos" sig=11' in raw('full.log')
assert b'reboot: Power down' in raw('full.log')
for tag,rc in zip(['console','observe','storage','full'],[0,0,124,0]):
 assert f'exit={rc}\n'.encode() in raw(tag+'.run')
print('Original run: shell and Python syntax, boot JSON, ELF records, 4 VM logs, 8 socket snapshots, curl and shutdown evidence OK')
PY
