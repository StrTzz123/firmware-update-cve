"""Build the five screenshot specs from the real logs (no retyping of evidence).

usage: python -I make_shots.py <report_dir>
"""
import json
import re
import sys
from pathlib import Path

rd = Path(sys.argv[1])
vs = (rd / '_work/verify_static.log').read_text().splitlines()
eg = (rd / '_work/emu_gate.log').read_text().splitlines()
fs = [l for l in (rd / 'emulation_evidence/agent_replay_20261229T003628Z/fullsystem_transcript.txt').read_text().splitlines()
      if l.strip() != '...']
specs = rd / '_work/shot_specs'
specs.mkdir(exist_ok=True)


def between(start, stop):
    """Lines of verify_static.log from the section header starting with `start` up to `stop`."""
    i = next(n for n, l in enumerate(vs) if l.startswith(start))
    j = next(n for n, l in enumerate(vs) if n > i and (l.startswith(stop) if stop else False)) if stop else len(vs)
    return vs[i:j]


def addr_range(lines, lo, hi):
    out = []
    for l in lines:
        m = re.match(r'  ([0-9a-f]{4})  ', l)
        if m and lo <= int(m.group(1), 16) <= hi:
            out.append(l)
    return out


def find(lines, needle, nth=0):
    hits = [n for n, l in enumerate(lines) if needle in l]
    return hits[nth]


def write(name, title, lines, hl):
    (specs / (name + '.json')).write_text(json.dumps({
        'output': str(rd / 'image' / (name + '.png')), 'lang': 'text', 'start_line': 1,
        'hl_lines': sorted(set(hl)), 'title': title, 'code': '\n'.join(lines) + '\n'}))
    print(name, 'lines', len(lines), 'max', max(len(x) for x in lines), 'hl', sorted(set(hl)))


# ---------------------------------------------------------------- 1: the integrity routine
sec = between('  -- UNIFULL.SPB 0xae03-0xae23', '  -- UNIFULL.SPB 0x2708')
l1 = ['UNIFULL.SPB sha256 1c589f77d4a1f7b8ff1ca646517e8e02fef740d0a0409c809ef448f4c8b2fe6e (63488 bytes)',
      '16-bit real-mode x86, file offset == instruction pointer inside the module (capstone CS_MODE_16)'] + sec
same = next(l for l in vs if l.startswith('  bytes identical to UNIFULL.SPB 0xae03'))
l1 += ['  -- rupdate.rom 0x9952-0x9972 (updater module): the same routine, ' + same.strip().lower()]
l1 += [next(l for l in vs if l.startswith('  -- near calls to 0x9952')).replace('  near calls', '  rupdate.rom near calls')]
l1 += [next(l for l in vs if l.startswith('  ds:1366'))]
write('1', 'update_rescue/UNIFULL.SPB 0xAE03-0xAE23: the only integrity check = 16-bit additive sum over 16*word0 bytes',
      l1, list(range(3 + find(sec, 'ae0f'), 3 + find(sec, 'ae20') + 1)) + [len(l1) - 1])

# ---------------------------------------------------------------- 2: the gates
a = addr_range(between('  -- UNIFULL.SPB 0x2708-0x275b', '  -- UNIFULL.SPB 0x2917'), 0x2716, 0x2745)
b = addr_range(between('  -- UNIFULL.SPB 0x2917-0x2944', '  -- UNIFULL.SPB 0x281d'), 0x2917, 0x292f)
c = addr_range(between('  -- UNIFULL.SPB 0x6f14-0x6f40', '  -- UNIFULL.SPB 0xa80d'), 0x6f14, 0x6f30)
d = addr_range(between('  -- rupdate.rom 0x2d16-0x2d4e', '  -- rupdate.rom 0x90fa'), 0x2d1b, 0x2d33)
e = addr_range(between('  -- rupdate.rom 0x90fa-0x9115', None), 0x90fa, 0x9114)
l2 = ['[1] UNIFULL.SPB 0x2209..0x2944: HTTP POST handler of the bootloader update page (PORT 80, update.html)'] + a
l2 += ['[2] UNIFULL.SPB: same handler, end of the upload'] + b
l2 += ['[3] UNIFULL.SPB: TFTP receive completion'] + c
l2 += ['[4] rupdate.rom 0x2b58: in-app updater, end of the firmware write (flash program calls 0x2abf)'] + d
l2 += ['[5] rupdate.rom 0x90d7: in-app updater, flash page scan'] + e
hl = [n for n, l in enumerate(l2, 1) if re.search(r'call 0x(ffffae03|9952|6f54|4d9b)|mov byte ptr \[bp - 0x41\], [78]|mov al, 0$', l)]
write('2', 'Every update gate: call 0xAE03 (sum == 0) -> call 0x4D9B (flash routine); else error 7/8 or reset', l2, hl)

# ---------------------------------------------------------------- 3: entry points
s3 = between('== 3. strings (file offsets)', '== 4. crypto')
keep = ['-- UNIFULL.SPB', "b'<form enctype", "b'name=target'", "b'FW UPLOAD CHKSUM", "b'Wrong Firmwaretype'",
        "b'Authorization'", "b'HTTP/1.1 401'", "b'WWW-Authenticate'", '      0xb07e:', '      0xb0f7:',
        '      b\'<form', '      b\'<input %stype=text name=target', '      b\'<tr><td><font size=2>Resource',
        '-- stream.rom', 'stream.rom', '-- rupdate.rom', '0x9a1b:', '0x9c1b:', '0x9c44:', '0x9c62:', '0x9c73:',
        '0xa70a:', '0xa7e4:', '0xa90e:', '0xa956:', '0xaa1a:']
l3 = [l for l in s3 if any(k in l for k in keep) and 'name=file' not in l and 'CHKSUM Error' not in l]
l3 = [l if not l.startswith("b'") else '  UNIFULL.SPB ' + l for l in l3]
s5 = between('== 5. text evidence', None)
for key in ['_readme1st.txt:13:', '_readme1st.txt:14:', 'update.ini:11:', 'update.ini:12:', 'update.ini:20:',
            'update.ini:34:', 'uiupdate.html:8:', 'uihupdate.html:12:', 'uihupdate.html:13:', 'gen.bat:1:']:
    hit = next(l for l in s5 if key in l)
    l3.append(hit.replace(' stream.rom 0xc000 fs.bin 0xc100 sg.bin 0xc200 bclio.bin 0xc400 streamapp.cob 0xc500 rupdate.rom 0xce00',
                          ' stream.rom 0xc000 fs.bin 0xc100 sg.bin 0xc200 bclio.bin 0xc400'))
    if key == 'gen.bat:1:':
        l3.append('   update_rescue/gen.bat:1 (continued): ... streamapp.cob 0xc500 rupdate.rom 0xce00')
l3.insert(0, 'Offsets are file offsets inside the unpacked Update Kit (verify_static.log, sections 3 and 5)')
hl = [n for n, l in enumerate(l3, 1) if re.search(r'0xb07e:|name=target|Authorization|401|WWW-Authenticate|%shttp://|Downloading update meta|Erasing the running|already installed|update_url|always', l)]
write('3', 'Entry points: unauthenticated bootloader upload page, plain-HTTP updater client (strings and kit text)',
      l3, hl)

# ---------------------------------------------------------------- 4: full system
hl = [n for n, l in enumerate(fs, 1) if re.search(
    r'GET /uiupdate.html|^HTTP/1\.1 200 OK|V03\.22|V99\.28|Updater module|V01\.01|Downloading update meta|Cannot download|B09-13=0|exit 0|UnsupportedArch', l)]
write('4_emulation', 'Full-system QEMU replay 2026-12-29: vendor bootloader -> stream.rom serves HTTP; rupdate.rom starts its HTTP update',
      fs, hl)

# ---------------------------------------------------------------- 5: function level
cur = None
hl = []
for n, l in enumerate(eg, 1):
    m = re.match(r'   \[(.)\]', l)
    if m:
        cur = m.group(1)
    if cur in ('b', 'c') and re.search(r'AX=0x|error code|reached 0x4d9b|REJECTED|not reached|differ', l):
        hl.append(n)
    if n >= 51:
        hl.append(n)
write('5_emulation', 'poc/emu_gate.py (Unicorn, unmodified vendor code): forged stream.rom passes every gate once the sum is re-stored',
      eg, hl)
