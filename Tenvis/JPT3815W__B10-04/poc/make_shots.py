#!/usr/bin/env python3
"""Render the screenshots of the B10-04 report with tools/shot/shot.py (real listings / transcripts only).

    python3 make_shots.py <dir with the *.lst files from verify_static.py> <emulation_evidence/glm_run> <image dir>

image/1.png, image/2.png          annotated disassembly of bin/goahead (mdis.py / verify_static.py)
image/3_emulation.png             web upload PoC: auth enforcement, "/img/" bypass, CRC16 negative control
image/4_emulation.png             web upload PoC: forged pack accepted, flashed into Kernel/RootFS, reboot
image/5_emulation.png             LiveUpdate PoC (set_upgurl + live_upg without credentials)
Lines are only selected, re-ordered never, and wrapped at separators when longer than 118 characters.
"""
import json, re, subprocess, sys
from pathlib import Path

lst_dir, run_dir, img = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]).resolve()
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
img.mkdir(parents=True, exist_ok=True)
W = 118


def wrap(lines):
    out = []
    for l in lines:
        l = l.rstrip()
        while len(l) > W:
            cut = max(l.rfind(', ', 0, W), l.rfind(' =', 0, W), l.rfind('; ', 0, W))
            cut = cut + 1 if cut > W // 2 else W - 1
            out.append(l[:cut])
            l = '       ' + l[cut:].lstrip()
        out.append(l)
    return out


def shot(name, title, lines, hl_pat):
    lines = wrap([l for l in lines if l is not None])
    hl = [i + 1 for i, l in enumerate(lines) if any(re.search(p, l) for p in hl_pat)]
    assert hl, name
    spec = img / (name + '.spec.json')
    spec.write_text(json.dumps(dict(output=str(img / (name + '.png')), lang='text', start_line=1, hl_lines=hl,
                                    title=title, code='\n'.join(lines) + '\n'), indent=1))
    r = subprocess.run([sys.executable, str(SHOT), str(spec)], capture_output=True, text=True, timeout=300)
    print(name, 'lines=%d highlighted=%s rc=%d' % (len(lines), hl, r.returncode), r.stdout.strip()[-60:], r.stderr.strip()[-200:])
    spec.unlink()
    for side in (img / (name + '.png.html'), img / (name + '.html')):
        if side.exists():
            side.unlink()
    return len(lines)


def disasm(name, title, func, hl_pat, keep_pat=None):
    rows = []
    for l in (lst_dir / (func + '.lst')).read_text().split('\n')[1:]:
        if not l.strip() or l.strip().endswith('  nop') or 'lw       $gp, 0x' in l and l.rstrip().endswith('($sp)'):
            continue
        if keep_pat and not any(re.search(p, l) for p in keep_pat):
            continue
        m = re.match(r'([0-9a-f]{8})  (\w{8})  (.*)$', l)
        addr, raw, rest = m.group(1), m.group(2), m.group(3)
        txt, _, note = rest.partition('               ; ')
        txt = re.sub(r'\s+', ' ', txt.strip())
        txt = re.sub(r',\s+', ',', txt)
        txt = re.sub(r' \+', ' +', txt)
        rows.append('%s  %s  %-34s%s' % (addr[3:], raw, txt, ('; ' + re.sub(r'GOT\[0x[0-9a-f]+\]=', '', note)) if note else ''))
    return shot(name, title, rows, hl_pat)


def transcript(mode):
    return (run_dir / mode / 'transcript.txt').read_text(errors='replace').split('\n')


def sections(lines):
    """transcript -> [(title, [lines])] using the '### <title>' lines that poc_launch.py / http_poc.py wrote"""
    secs, cur = [], None
    for l in lines:
        m = re.search(r'(?:^|\] )### (.*)$', l)
        if m:
            cur = (m.group(1), [])
            secs.append(cur)
        elif cur is not None and l.strip():
            cur[1].append(l)
    return secs


def take(sec_lines, *pats, once=False):
    out = []
    for l in sec_lines:
        if any(re.search(x, l) for x in pats):
            if once and any(re.search(x, l) for o in out for x in pats):
                continue
            out.append(l)
    return out


def part(secs, prefix, *pats, title=True):
    s = [s for s in secs if s[0].startswith(prefix)]
    assert s, prefix
    return ([s[0][0]] if title else []) + take(s[0][1], *pats)


def hl_in(rows, *pats):
    return [i + 1 for i, l in enumerate(rows) if any(re.search(x, l) for x in pats)]


# 3: web upload - auth enforcement, bypass and the CRC16 negative control
up = sections(transcript('upload'))
rows3 = []
rows3 += part(up, 'vendor GoAhead is answering', r'NEVER')
rows3 += part(up, 'GET /  (no credentials)', r'\$ GET / HTTP', r'HTTP/1.1 401', r'WWW-Authenticate', r'requires a User ID')
rows3 += part(up, 'GET /upgrade_status.cgi  (no credentials: protected', r'\$ GET /upgrade_status.cgi HTTP', r'HTTP/1.1 401')
rows3 += part(up, 'GET /upgrade_status.cgi/img/  (no credentials: same CGI', r'\$ GET .*img/ HTTP', r'HTTP/1.1 200 OK', r'var upg_status=')
rows3 += part(up, 'POST /goform/mysys_upgrade_proc  <multipart', r'\$ POST /goform/mysys_upgrade_proc HTTP', r'HTTP/1.1 401')
rows3 += part(up, 'status after the protected POST', r'var upg_status=')
rows3 += part(up, 'POST /goform/mysys_upgrade_proc/img/  <multipart, forged_bad', r'\$ POST .*img/ HTTP', r'302 Redirect', r'Location:')
rows3 += part(up, 'status after the pack with the stale CRC16', r'var upg_status=', r"var upg_msg='Invalid")
rows3 += [l for l in transcript('upload') if re.search(r'Packfile CRC Error 0x0|File len \d+, Offset', l)]
shot('3_emulation', 'Emulation (full-system QEMU, unmodified vendor GoAhead) - web upload: login enforced, "/img/" bypass, '
     'stale-CRC16 pack rejected', rows3, [r'\] ### (GET /  |GET /upgrade_status\.cgi  )', r'HTTP/1\.1 401', r'\] ### GET .*img/', r'HTTP/1\.1 200 OK',
     r'\] ### POST .*img/', r'302 Redirect', r'upg_status=1', r'Invalid pack file type', r'Packfile CRC Error'])

# 4: web upload - forged pack accepted and written to the flash partitions
rows4 = []
rows4 += part(up, 'POST /goform/mysys_upgrade_proc/img/  <multipart, forged_ok', r'\$ POST .*img/ HTTP', r'302 Redirect', r'Location:')
rows4 += take(up[-1][1], r'NEVER') if False else []
for s in up:
    if s[0].startswith('GET /upgrade_status.cgi/img/  (upgrade status page)'):
        rows4 += take(s[1], r'var upg_status=5', r'var upg_pros_do=2650112', r'var upg_status=6')
rows4 += part(up, 'final upg_status=6', r'NEVER')
rows4 += part(up, 'guest-side observation', r'\[watch\] /dev/mtd/1 file-size', r'uImage name field', r'\[watch\] /dev/mtd/2 file-size',
              r'VERIFY ', r'MEMUNLOCK', r'MEMERASE calls', r'RB_AUTO_BOOT', title=False)
rows4 += [l for l in transcript('upload') if re.search(r'To Reboot|Requesting system reboot', l)]
shot('4_emulation', 'Emulation (full-system QEMU) - web upload: forged pack accepted (status 6), written to Kernel + RootFS, reboot',
     rows4, [r'forged_ok\.bin 3530762', r'302 Redirect', r'upg_status=6', r'MEMUNLOCK', r'MEMERASE calls', r'-> MATCH', r'PWNED-JPT3815W', r'REQUESTING|Requesting system reboot', r'RB_AUTO_BOOT'])

# 5: LiveUpdate - upgrade source reconfigured and triggered without credentials
lv = sections(transcript('live'))
rows5 = []
rows5 += part(lv, 'GET /upgrade_status.cgi?op=set_upgurl', r'\$ GET ', r'HTTP/1.1 401')
rows5 += part(lv, 'GET /upgrade_status.cgi/img/  (no credentials)', r'var upg_live=')
rows5 += part(lv, 'GET /upgrade_status.cgi/img/?op=set_upgurl', r'\$ GET ', r'HTTP/1.1 200 OK', r'\] ok\.')
rows5 += part(lv, 'status page again', r'var upg_live=')
rows5 += part(lv, 'GET /upgrade_status.cgi/img/?op=live_upg&pk=<attacker URL, forged_bad', r'\$ GET ', r'302 Redirect')
rows5 += part(lv, 'status after the pack with the stale CRC16', r'var upg_status=', r"var upg_msg=")
rows5 += part(lv, 'GET /upgrade_status.cgi/img/?op=live_upg&pk=<attacker URL, forged_ok', r'\$ GET ', r'302 Redirect')
for s in lv:
    if s[0].startswith('GET /upgrade_status.cgi/img/  (upgrade status page)'):
        rows5 += take(s[1], r'var upg_status=[3456]', once=True)
rows5 += part(lv, 'final upg_status', r'NEVER')
rows5 += part(lv, 'guest-side observation', r'attacker HTTP server: connection', r'attacker HTTP server: GET', r'\[watch\] /dev/mtd/[12] file-size',
              r'uImage name field', r'VERIFY ', r'MEMERASE calls', r'RB_AUTO_BOOT', title=False)
rows5 += [l for l in transcript('live') if re.search(r'To Reboot|Requesting system reboot|Packfile CRC Error', l)]
shot('5_emulation', 'Emulation (full-system QEMU) - LiveUpdate: unauthenticated set_upgurl + live_upg, pack fetched over plain HTTP',
     rows5, [r'op=set_upgurl', r'401 Unauthorized', r'\] ok\.', r'upg_live=1', r'op=live_upg&pk=<attacker URL, forged_ok', r'IPCamera ESN',
             r'upg_status=6', r'-> MATCH', r'PWNED-JPT3815W', r'RB_AUTO_BOOT'])

# 1 + 2: the two code locations (annotated capstone listing of the real bin/goahead)
def compact(func, keep_pat=None):
    """annotated listing -> compact rows (nops and gp reloads dropped); keep_pat matches the compact row"""
    rows = []
    for l in (lst_dir / (func + '.lst')).read_text().split('\n')[1:]:
        if not l.strip() or l.strip().endswith('  nop') or re.search(r'lw\s+\$gp, 0x\w+\(\$sp\)', l):
            continue
        m = re.match(r'([0-9a-f]{8})  (\w{8})  (.*)$', l)
        addr, raw, rest = m.group(1), m.group(2), m.group(3)
        txt, _, note = rest.partition('               ; ')
        txt = re.sub(r'\s+', ' ', txt.strip())
        txt = re.sub(r',\s+', ',', txt)
        txt = re.sub(r' \+', ' +', txt)
        note = re.sub(r'GOT\[0x[0-9a-f]+\]=', '', note)
        row = '%s  %s  %-32s%s' % (addr[3:], raw, txt, ('; ' + note) if note else '')
        if keep_pat and not any(re.search(x, row) for x in keep_pat):
            continue
        rows.append(row)
    return rows


shot('1', 'bin/goahead  esndt_AccessNOLimit @ 0x45e050  -  substring whitelist that skips the HTTP Basic auth check',
     compact('esndt_AccessNOLimit'), [r'"\.exe"', r'"img/"', r'"\.txt"', r'"checkddns\.cgi"', r'move \$v1,\$zero,1'])

rows2 = ['; ---- bin/goahead  CheckImagePackOK @ 0x45840c : the expected CRC16 is passed as 0 ----']
rows2 += [r for r in compact('CheckImagePackOK', [r'=lseek', r'move \$a1,\$zero', r'CheckPackCurrentCRC$', r'bltz \$v0,0x458540', r'=CheckFileHead', r'File len'])
        if not r.startswith('5843c')]          # 0x45843c loads O_RDONLY for open(), not the CRC argument
rows2 += ['', '; ---- bin/goahead  CheckPackCurrentCRC @ 0x45831c : the integrity check of a pack ----']
rows2 += compact('CheckPackCurrentCRC', [r'sltiu \$v0,\$a2,0x201', r'andi \$s3', r'addiu \$a2,\$zero,0x200', r'=read', r'move \$a0,\$s2', r'addiu \$a1,\$sp,0x18', r'subu \$s0', r'=crc_calc16', r'move \$a0,\$s1', r'move \$a2,\$v0', r'move \$s1,\$v0', r'bne \$s1,\$s3', r'Packfile CRC Error', r'move \$a1,\$s3', r'move \$a2,\$s1', r'addiu \$v0,\$zero,-1', r'bgtz \$a2', r'bgtz \$v0'])
shot('2', 'bin/goahead  CheckImagePackOK / CheckPackCurrentCRC  -  a pack passes when crc16(pack) == 0 (no key, no signature)',
     rows2, [r'move \$a1,\$zero', r'andi \$s3,\$a1,0xffff', r'=crc_calc16', r'bne \$s1,\$s3', r'Packfile CRC Error', r'=CheckFileHead'])
