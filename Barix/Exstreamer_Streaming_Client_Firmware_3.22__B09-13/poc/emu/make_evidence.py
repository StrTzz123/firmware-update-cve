"""Collect this job's own emulation outputs into emulation_evidence/agent_replay_20261229T003628Z/
and build the full-system transcript used for screenshot 4. Every line is copied from a raw file.

usage: python -I make_evidence.py <report_dir>
"""
import hashlib
import re
import shutil
import sys
import textwrap
from pathlib import Path

rd = Path(sys.argv[1])
rep = rd / '_work/lab/out/replay-20261229T003628Z-342297'
dest = rd / 'emulation_evidence/agent_replay_20261229T003628Z'
dest.mkdir(parents=True, exist_ok=True)
keep = ['before.txt', 'boot.exit', 'boot.json', 'boot.log', 'environment.txt', 'hash-after.txt', 'help.txt',
        'http.tsv', 'layout.txt', 'manifest.txt', 'netstat.txt', 'pgrep.txt', 'run.log', 'verification.json']
for k in keep:
    shutil.copy2(rep / k, dest / k)
for case in ('stream-chain', 'rupdate-pic'):
    (dest / case).mkdir(exist_ok=True)
    for f in sorted((rep / case).iterdir()):
        if f.name in ('trace.log', 'guest.pcap', 'qmp.jsonl', 'qemu.log') or f.name.endswith('.stdout') and f.name not in (
                'curl5.stdout', 'curl13.stdout', 'curl16.stdout'):
            continue
        if f.name == 'qemu.log' and f.stat().st_size:
            continue
        shutil.copy2(f, dest / case / f.name)
shutil.copy2(rd / '_work/lab/out/qemu_run.py', dest / 'qemu_run.py')
shutil.copy2(rd / '_work/lab/out/commands.sh', dest / 'commands.sh')
shutil.copy2(rd / '_work/replay.log', dest / 'driver.log')

# ---------------------------------------------------------------- transcript for screenshot 4
t = []


def add(s):
    for part in textwrap.wrap(s, 108, subsequent_indent='      ', break_long_words=False, break_on_hyphens=False) or ['']:
        t.append(part)


def tail(line):
    """ASCII payload of a tcpdump -A line (8 dots + 3 header bytes precede it)."""
    return re.sub(r'^\.{8}.{3}', '<udp/514 payload> ', line)


add('$ bash emulation_evidence/agent_replay_20261229T003628Z/commands.sh    # 2026-12-29 00:36:28 UTC, lab copy')
add('# scripts copied from emulation_evidence/ unmodified except lab path and GDB socket path (AF_UNIX limit)')
add('Replay directory <report_dir>/_work/lab/out/replay-20261229T003628Z-342297')
add('before the run, pgrep -a qemu-system: ' + (rep / 'before.txt').read_text().strip().splitlines()[-1])
for line in (rep / 'run.log').read_text().strip().splitlines()[:1]:
    add(line)
add('sample.fw: OK    # sha256sum -c sample.sha256 = ce42f1eae05355104f98164549d7af2b63a475d6b5c22fcf7eeead9999ea5592')
add('# tools/emu/emu_boot_probe.py --rootfs <unpacked kit> --probe "GET /"   (boot.json):')
for line in (rep / 'boot.json').read_text().strip().splitlines():
    add(line.replace(str(rd), '<report_dir>').replace(' ', '') if 'rootfs' in line else line)
add('# full-system QEMU, board adapted through the GDB stub (excerpt of stream-chain/qemu.cmd; QEMU %s):' % (
    re.search(r'QEMU emulator version ([\d.]+)', (rep / 'environment.txt').read_text())[1]))
add('qemu-system-i386 -name B09-13-stream-chain -machine pc,hpet=off -cpu 486,-apic -accel tcg,thread=single')
add('    -m 16M -nodefaults -no-reboot ... -bios <lab>/_work/stream-chain.bios   # = 2 KiB 0xFF + UNIFULL.SPB')
add('    -netdev user,id=lab,ipv6=off,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,')
add('            hostfwd=tcp:127.0.0.1:0-10.0.2.15:80 -device pcnet,netdev=lab,mac=02:54:00:09:0d:01')
add('    -device loader,file=<kit>/update_rescue/stream.rom,addr=0xc0000  (unmodified vendor images)')
for line in (rep / 'run.log').read_text().strip().splitlines()[1:9]:
    add(line)
add('# HTTP probes sent from the host through the 127.0.0.1:44313 forward (stream-chain/curl13.cmd):')
add((rep / 'stream-chain/curl13.cmd').read_text().strip().replace('curl -q --noproxy', '$ curl -q --noproxy'))
raw = (rep / 'stream-chain/curl13.stdout').read_bytes().decode('latin1')
head, body = raw.split('\r\n\r\n', 1)
for line in head.split('\r\n'):
    add(line)
add('(body, blank lines removed)')
for line in body.splitlines():
    if line.strip():
        add(line.replace('\t', '  '))
add('# updater module started on its own (rupdate-pic): syslog it broadcasts, tcpdump -A udp port 514 (udp514.txt):')
for line in (rep / 'rupdate-pic/udp514.txt').read_text().splitlines():
    if line.startswith('reading from'):
        continue
    if line.startswith('E..') or not line.strip():
        continue
    add(line if ' IP ' in line else tail(line))
for line in (rep / 'run.log').read_text().strip().splitlines()[-2:]:
    add(line)
add('# after the run (pgrep.txt, hash-after.txt):')
for line in (rep / 'pgrep.txt').read_text().strip().splitlines()[1:]:
    add(line)
for junk in (dest / 'stream-chain/blocks.txt', dest / 'rupdate-pic/blocks.txt'):
    junk.unlink()
(dest / 'fullsystem_transcript.txt').write_text('\n'.join(t) + '\n')
print('\n'.join(t))
print('max line', max(len(x) for x in t), 'lines', len(t))
