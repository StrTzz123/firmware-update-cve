"""Render the five report screenshots from real firmware bytes / real emulation logs.
Run from the report dir:  python make_shots.py <report_dir>   (needs capstone; conda iotverify python)"""
import sys, json, re, subprocess, struct
from pathlib import Path
import capstone as c
ROOT = Path(sys.argv[1]).resolve(); FW = '/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_06/mennekes/AMTRON_HCC3_1_13_10141.bin'
SHOTS = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / '_work' / 'shot_specs'
SHOTS.mkdir(parents=True, exist_ok=True)
b = Path(FW).read_bytes(); BASE = 0x08010000
d = c.Cs(c.CS_ARCH_ARM, c.CS_MODE_THUMB | c.CS_MODE_MCLASS); d.detail = True
def listing(start, end):
    out = []
    for i in d.disasm(b[start - BASE:end - BASE], start):
        note = ''
        try:
            if '[pc' in i.op_str:
                a = ((i.address + 4) & ~3) + i.operands[-1].mem.disp
                v = struct.unpack_from('<I', b, a - BASE)[0]; note = '  ; [%08x]=%08x' % (a, v)
                if BASE <= v < BASE + len(b):
                    s = b[v - BASE:v - BASE + 56].split(b'\0')[0]
                    if len(s) > 2 and all(32 <= x < 127 or x in (10, 13) for x in s): note += ' %r' % s
            if i.mnemonic == 'adr':
                a = ((i.address + 4) & ~3) + i.operands[1].imm
                s = b[a - BASE:a - BASE + 56].split(b'\0')[0]
                note = '  ; %08x %r' % (a, s)
        except Exception: pass
        if i.mnemonic.startswith(('.defg', '.byte')): continue
        out.append(('%08x  %-8s %-30s%s' % (i.address, i.mnemonic, i.op_str, note)).rstrip())
    return out
def emit(name, title, lines, hl, lang='text'):
    lines = [l[:118] for l in lines]
    spec = {'output': str(ROOT / 'image' / name), 'lang': lang, 'start_line': 1, 'hl_lines': hl, 'title': title, 'code': '\n'.join(lines)}
    (SHOTS / (name.replace('.png', '.json'))).write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py', str(SHOTS / (name.replace('.png', '.json')))], capture_output=True, text=True)
    print(name, 'lines', len(lines), 'maxlen', max(len(l) for l in lines), '|', (r.stdout + r.stderr).strip().splitlines()[-1][:100])
# ---------- 1.png: the validation = CRC32 compare ----------
L = ['; AMTRON_HCC3_1_13_10141.bin  (Cortex-M Thumb-2, linked at 0x08010000; file offset = VA - 0x08010000)',
     '; crc32 @0x0801538C : table-driven loop, init 0xFFFFFFFF, result inverted - no key, no signature']
L += listing(0x0801538C, 0x080153AC)
L += ['', '; validate worker @0x08021A1E: E and S (CRC range) are read from the STAGED (uploaded) image itself']
L += listing(0x08021A1E, 0x08021A7E)
L += ['', '; 0x08021B0C validate / 0x08021AFC read back staged word 0 (CRC value uploaded by the client) / compare / flag']
L += listing(0x08021AFC, 0x08021B68)
hl = []
for n, l in enumerate(L, 1):
    if re.search(r'bl\s+#0x801538c|ldr\s+r0, \[r0\]$|cmp\s+r0, r1|beq\s+#0x8021b58|bl\s+#0x801dc94|ldr\s+r0, \[r5, #0x10\]|ldr\s+r1, \[r5, #0xc\]', l): hl.append(n)
hl += [[3, 8]]
emit('1.png', 'Firmware update "verification": AMTRON_HCC3_1_13_10141.bin @0x0801538C, 0x08021A1E-0x08021B62 (CRC32 vs. client-supplied word 0)', L, hl)
# ---------- 2.png: Finish handler ----------
L = ['; AMTRON_HCC3_1_13_10141.bin  MHCP handler GET /MHCP/1.0/FinishSWUpdate @0x08045F38 (file 0x35F38)',
     '; return codes: 0 = OK, 0x11 = failure, 0x13 = default. No signature / certificate code is called anywhere.']
L += listing(0x08045F38, 0x08045FC6)
hl = [n for n, l in enumerate(L, 1) if re.search(r'bl\s+#0x801cbb2|Successfully verified|movs\s+r0, #8|bl\s+#0x802b588|bl\s+#0x802c99c|bl\s+#0x802cbba|mov\.w\s+r0, #0x3e8', l)]
emit('2.png', 'FinishSWUpdate handler @0x08045F38: CRC re-check only, then "Successfully verified" -> set flag (8,4) -> restart', L, hl)
# ---------- 3.png: PIN gate + hard-coded default PINs ----------
L = ['; AMTRON_HCC3_1_13_10141.bin  hard-coded default values of v_*Config_SetDefaults (literal pool, file 0x1E65C-0x1E710)']
for a in (0x0802E65C, 0x0802E664, 0x0802E66C, 0x0802E678, 0x0802E6C4, 0x0802E6E8, 0x0802E6F8, 0x0802E704):
    s = b[a - BASE:a - BASE + 24].split(b'\0')[0]
    L.append('%08x  %-16r %s' % (a, s, '   <- PIN candidate (config 6C001140+0xA)' if a == 0x0802E6F8 else ('   <- PIN candidate (config 6C001100 struct +0x11)' if a == 0x0802E704 else '')))
L += ['', '; PIN gate @0x0804480C: Pin= query parameter ([req+0x21]) compared with three configured strings;',
      '; returns 3/2/1 on match, 0 -> every MHCP handler answers "HTTP/1.1 403 Forbidden"']
L += listing(0x0804480C, 0x080448D6)
hl = [n for n, l in enumerate(L, 1) if re.search(r"bl\s+#0x802f67c|bl\s+#0x802f902|bl\s+#0x802fafe|bl\s+#0x805e5b0|movs\s+r5, #[123]$|movs\s+r5, #0$", l)]
emit('3.png', 'Only gate: PIN query parameter @0x0804480C, compared with configured strings whose built-in defaults are "12345678", "999999", "1111"', L, hl)
# ---------- 4/5: emulation transcripts built from the real run files ----------
E = ROOT / 'emulation_evidence_glm'
def transcript(run):
    t = (E / run / 'poc' / 'transcript.txt').read_text('latin1')
    out = {}
    for blk in re.split(r'\n(?=--- )', t):
        m = re.match(r'--- (\S+)\s+(\S+) (\S+)\s+\(([\d.]+)s, (\d+) bytes', blk)
        if not m: continue
        tag, meth, path, dt, nb = m.groups()
        st = re.search(r'< (HTTP/1\.1 [^\n]*)', blk); body = re.search(r'< (\{[^\n]*)', blk)
        full = re.search(r'> (?:GET|POST|DELETE) (\S+) HTTP/1\.1', blk)
        qp = re.sub(r'&Date=\d+', '', full.group(1).split('?', 1)[1]) if full and '?' in full.group(1) else ''
        out[tag] = (meth, path + (('?' + qp) if qp else ''), st.group(1)[:40] if st else '?', (body.group(1)[:84] + (' ...' if body and len(body.group(1)) > 84 else '')) if body else '', dt, nb)
    return out
r6 = json.loads((E / 'poc6_full' / 'result.json').read_text()); p6 = r6['poc']
r7 = json.loads((E / 'poc7_badcrc' / 'result.json').read_text()); p7 = r7['poc']
t6 = transcript('poc6_full'); t7 = transcript('poc7_badcrc')
cmd6 = (E / 'poc6_full' / 'command.txt').read_text().strip()
c6 = re.sub(r'-serial file:\S+', '', cmd6)
ports = re.findall(r'hostfwd=tcp:127\.0\.0\.1:(\d+)-192\.168\.0\.100:(\d+)', c6)
assert ports == [('34171', '80'), ('50899', '25000')], ports
BS = chr(92)
parts = [
    'qemu-system-arm -M netduinoplus2 -cpu cortex-m4 -accel tcg -nic none -display none',
    '  -monitor none -qmp stdio -S -no-reboot -no-shutdown',
    '  -kernel _work/reset.bin -device loader,file=_work/bank1.bin,addr=0x08010000,force-raw=on',
    '  -plugin _work/board2.so,mode=final',
    '  -netdev user,id=lan0,restrict=on,ipv6=off,net=192.168.0.0/24,dhcpstart=192.168.0.100,',
    'hostfwd=tcp:127.0.0.1:%s-192.168.0.100:%s,hostfwd=tcp:127.0.0.1:%s-192.168.0.100:%s',
    '  -netdev hubport,id=n0,hubid=0,netdev=lan0 -netdev socket,id=cable,fd=4',
    '  -netdev hubport,id=n1,hubid=0,netdev=cable',
    '  -serial file:<run>/uart{1..8}.log -d cpu_reset,in_asm,int,guest_errors,unimp',
]
parts[5] = parts[5] % (ports[0][0], ports[0][1], ports[1][0], ports[1][1])
assert ports == [('34171', '80'), ('50899', '25000')], ports
shown = (' ' + BS + chr(10)).join(parts)
norm = lambda t: [x for x in re.sub(r'-serial file:\S+', ' ', t.replace(BS + chr(10), '').replace(',hostfwd=', ', hostfwd=')).split() if x != BS]
assert norm(shown) == norm(cmd6), 'command differs'
cl = shown.split(chr(10))
L = ['$ cd <report_dir> && B0613_WLAN_STATE=0x14 FINISH=1 python _work/emu_run.py poc6 poc_full',
     '$ ' + cl[0]]
L += [('  ' if not x.startswith('hostfwd') else '') + x for x in cl[1:]]
L += [
     '# (qemu pid %d, host port %d -> guest 192.168.0.100:25000; listeners up after %.1f s)' % (r6['qemu_pid'], r6['host_port'], r6['listeners_at_s']), '']
def line(tag, label):
    meth, path, st, body, dt, nb = t6[tag]
    if 'Pin=' not in path: path += '  (no Pin parameter)'
    return '%-11s %-4s %-38s %s%s' % (tag, meth, path[:38], st, ('  ' + body) if body else '')
for tag in ('a1', 'a2', 'a3_1111', 'a3_999999', 'a3_12345678', 'b1', 'b2', 'c_0000', 'c_3080', 'd1', 'e1'):
    L.append(line(tag, tag))
L += ['    SendSWBlock: %d of %d blocks, %d failed, %.1f s' % (p6['blocks_sent'], p6['blocks_total'], len(p6['bad_blocks']), p6['upload_seconds']),
      '    QMP pmemsave 0x60000000: staged NOR bank 0 == tampered image -> %s' % p6['staged_bank0_equal_tampered'], '',
      '# serial console (UART5) of the same VM, after InitSWUpdate:']
con = (E / 'poc6_full' / 'console.txt').read_text().split('\n')
for s in con:
    if s.startswith('Erasing Flash sector 60000000'): L.append('Erasing Flash sector 60000000 .. 601E0000 (16 x 128 KiB)')
    elif s.startswith('Successfully') or s.startswith('HC3MAIN: Shutdown') or s.startswith('PERFORMING'): L.append(s)
(ROOT / 'emulation_evidence_glm' / '4_emulation.txt').write_text('\n'.join(L) + '\n')
hl = [n for n, l in enumerate(L, 1) if re.search(r'403 Forbidden|"SWStatus":"OK"|staged NOR|Successfully verified|PERFORMING|QSInfo\?Pin=(1111|999999|12345678) ', l)]
emit('4_emulation.png', 'Full-system QEMU (Cortex-M4, vendor image unmodified): default PIN accepted, tampered image passes ValidateSWUpdate/FinishSWUpdate', L, hl)
L = ['# Same tampering, header word 0 left at the vendor CRC (negative control)',
     '$ FIXCRC=0 FINISH=0 python _work/emu_run.py poc7 poc_full        (fresh boot, same vendor image, same lab model)', '',
     'tampered byte : file offset %#x  ("N" of <title>MENNEKES AMTRON</title> at %#x -> <title>MENXEKES AMTRON</title>)' % (int(p6['tamper_offset_hex'], 16) + 8, int(p6['tamper_offset_hex'], 16)),
     'vendor image  : SHA-256 %s   word0 (CRC32) %s' % (p6['sha256_original'], p6['crc32_word0_original']), '']
for name, p, run in (('poc6  CRC re-computed by the attacker', p6, t6), ('poc7  CRC left stale (control)      ', p7, t7)):
    L += ['%s  SHA-256 %s' % (name, p['sha256_tampered']),
          '        header word0 = %s ; crc32(file[4:4+E-S]) of this image = %s' % (p['crc32_word0_tampered'], p['crc32_payload_tampered']),
          '        %d/%d SendSWBlock -> 200 OK' % (p['blocks_sent'], p['blocks_total'])]
    for tag in ('d1', 'e1'):
        if tag in run:
            meth, path, st, body, dt, nb = run[tag]
            L.append('        %-4s %-36s %s  %s' % (meth, path.split('?')[0], st, body))
    L.append('')
L += ['# Server side, this difference is the whole decision (0x08021B4E): ~crc32(staged[4..E]) must equal staged word 0.']
(ROOT / 'emulation_evidence_glm' / '5_emulation.txt').write_text('\n'.join(L) + '\n')
hl = [n for n, l in enumerate(L, 1) if '"SWStatus":"OK"' in l or 'Not validated' in l or 'CRC re-computed' in l or 'CRC left stale' in l]
emit('5_emulation.png', 'Tampered firmware: accepted when the client recomputes the CRC32, rejected only when the CRC word is stale', L, hl)
