#!/usr/bin/env python3
"""Collect the text evidence of the B16-18 report from the scratch runs (one-off helper, run on the analysis host).

usage: make_evidence.py <report_dir> <work dir>
  <work dir> must hold: libota_llvm.txt, l2_transcript.txt, zimg_*.txt, l1/run2 (HTTP uploads), l1/run3 (vendor CGI run),
  rootfs/ (unpacked firmware tree, for readelf and system_burning.sh).
Writes <report_dir>/poc/evidence/*.txt|*.lst and the shot.py specs (1, 2, 3, 4_emulation, 5_emulation)
into <report_dir>/poc/evidence/shot_specs/.  Re-run afterwards: tools/shot/shot.py <spec.json>.
"""
import json, re, subprocess, sys
from pathlib import Path

rep, work = Path(sys.argv[1]), Path(sys.argv[2])
ev = rep / 'poc' / 'evidence'; specs = ev / 'shot_specs'
ev.mkdir(parents=True, exist_ok=True); specs.mkdir(exist_ok=True)
img = rep / 'image'; img.mkdir(exist_ok=True)
libota = work / 'rootfs/lib/libota.so'
lst = work / 'libota_llvm.txt'

def rng(a, b):
    out = []
    for l in open(lst):
        m = re.match(r'^\s+([0-9a-f]+):\s+(.*)$', l)
        if not m or not (a <= int(m.group(1), 16) <= b): continue
        ins = re.sub(r' @ imm = #-?0x[0-9a-f]+', '', m.group(2))
        ins = re.sub(r'<[A-Za-z_0-9]+\+0x[0-9a-f]+>', '', ins).rstrip()
        out.append('%6s:  %s' % (m.group(1), ins.replace('\t', ' ')))
    return out

def wr(name, lines):
    (ev / name).write_text('\n'.join(lines) + '\n')
    return lines

def wrap(lines, width=112):
    """Wrap long lines at blanks (continuation indented; shell lines get a trailing backslash)."""
    out = []
    for l in lines:
        if len(l) <= width:
            out.append(l); continue
        if l.strip().startswith('#'):              # long comment / command line: break at ' -' option starts
            guard = 0
            while len(l) > width and guard < 200:
                guard += 1
                cut = l.rfind(' -', 8, width)
                if cut <= 8: cut = l.rfind(' ', 8, width)
                if cut <= 8: break
                out.append(l[:cut]); l = '#    ' + l[cut:]
            out.append(l); continue
        pre = l[:len(l) - len(l.lstrip())]
        if ':  ' in l[:14]:                      # disassembly / code line: never wrap
            out.append(l); continue
        pad = ' ' * 26 if l[:26].strip() and l[26:27] == ' ' else pre
        guard = 0
        while len(l) > width and guard < 200:
            guard += 1
            cut = l.rfind(' ', 0, width)
            if cut <= len(pad): break
            out.append(l[:cut]); l = pad + l[cut + 1:]
        out.append(l)
    return out

def spec(name, lines, lang, hl, title, start=1):
    # hl: line numbers or [first, last] ranges (absolute, 1-based)
    hl = [[h[0], h[1]] if isinstance(h, (list, tuple)) else h for h in hl]
    assert all(1 <= (h[0] if isinstance(h, list) else h) and (h[1] if isinstance(h, list) else h) <= len(lines) + start - 1 for h in hl), (name, len(lines), hl)
    (specs / (name + '.json')).write_text(json.dumps(dict(output=str(img / (name + '.png')), lang=lang, start_line=start, hl_lines=hl, title=title, code='\n'.join(lines) + '\n'), indent=1))

# ---- static evidence: symbol table ---------------------------------------------------------------
cmd1 = 'readelf -sW rootfs/lib/libota.so | awk \'$4=="FUNC" && $7!="UND" {print $2, $8}\' | sort'
sym = subprocess.run(['sh', '-c', cmd1], cwd=work, capture_output=True, text=True).stdout.strip().split('\n')
grep = "readelf -sW rootfs/lib/libota.so | awk '$4==\"FUNC\" && $7!=\"UND\" {print $8}'; strings -a rootfs/lib/libota.so"
cnt = subprocess.run(['sh', '-c', '(' + grep + ") | grep -icE 'rsa|ecdsa|dsa|sha[0-9-]*|sign|verify|pubkey|public|x509|pem|cert|aes|md5|hmac'"], cwd=work, capture_output=True, text=True).stdout.strip()
needed = subprocess.run(['sh', '-c', 'readelf -d rootfs/lib/libota.so | grep NEEDED'], cwd=work, capture_output=True, text=True).stdout.strip()
sha = subprocess.run(['sha256sum', str(libota)], capture_output=True, text=True).stdout.split()[0]
lines = ['$ sha256sum rootfs/lib/libota.so', sha + '  rootfs/lib/libota.so', '', '$ ' + cmd1] + sym + [
    '', "$ (readelf -sW rootfs/lib/libota.so | awk '$4==\"FUNC\" && $7!=\"UND\" {print $8}'; strings -a rootfs/lib/libota.so) \\",
    "    | grep -icE 'rsa|ecdsa|dsa|sha[0-9-]*|sign|verify|pubkey|public|x509|pem|cert|aes|md5|hmac'", cnt,
    '', '$ readelf -d rootfs/lib/libota.so | grep NEEDED', needed]
wr('libota_symbols.txt', lines)

# ---- static evidence: disassembly ---------------------------------------------------------------
a = wr('libota_isValidTypeHdr.lst', rng(0x26fc, 0x273a))
ix = lambda ls, addr: next(i + 1 for i, l in enumerate(ls) if re.search(r'\b%s:  ' % addr, l))
spec('1', a, 'text', [(ix(a, '2706'), ix(a, '2710')), (ix(a, '2714'), ix(a, '2720')), (ix(a, '2726'), ix(a, '2728')), ix(a, '2738')],
     'rootfs/lib/libota.so  ota_isValidTypeHdr (Thumb 0x2620) 0x26fc-0x273a: magic 0x7d9f8001 + ota_CrcTypeHdr + type==0 are the whole check')
b = wr('libota_ProgramBin.lst', rng(0x2d72, 0x2dae) + ['       ...'] + rng(0x2edc, 0x2edc) + ['       ...'] + rng(0x2f0a, 0x2f62))
spec('2', b, 'text', [(ix(b, '2d7c'), ix(b, '2d92')), ix(b, '2dac'), ix(b, '2edc'), (ix(b, '2f1a'), ix(b, '2f22')), ix(b, '2f5e')],
     'rootfs/lib/libota.so  ota_nf_ProgramBin_to_ram (Thumb 0x2d00): header CRC32 (0x2d72-0x2dae) and per-image CRC32 compare (0x2eac-0x2f62)')
sb = (work / 'rootfs/usr/script/system_burning.sh').read_text().split('\n')
sb = [l.replace('\t', '    ') for l in sb]
spec('3', sb[:31], 'bash', [(5, 5), (11, 12), (25, 30)], 'rootfs/usr/script/system_burning.sh:1-31 (root loop started by init): runs /tmp/partition_burning.sh without any re-verification', start=1)

# ---- package forging ---------------------------------------------------------------------------

def cp(src, dst): wr(dst, (work / src).read_text().rstrip('\n').split('\n'))
cp('zimg_info_vendor.txt', 'zimg_info_vendor.txt'); cp('zimg_make.txt', 'zimg_make.txt')
cp('zimg_info_t2.txt', 'zimg_info_t2_stale_crc.txt'); cp('zimg_info_t3.txt', 'zimg_info_t3_restamped.txt')
# ---- Level 2: qemu-user ---------------------------------------------------------------------------
l2 = (work / 'l2_transcript.txt').read_text().rstrip('\n').split('\n')
_l = []
for l in l2:
    l = l.replace('<rootfs>', '$ROOTFS').replace('<poc-images>', '$IMG').replace('<ota_check>', 'ota_check')
    if '   # in: bwrap' in l:
        l, how = l.split('   # in: ')
        _l += [l, '#    run inside: ' + how.replace('# in: ', '')]
    else:
        _l.append(l)
l2 = wrap(_l)
wr('l2_qemu_user_transcript.txt', l2)
keep = [i + 1 for i, l in enumerate(l2) if l.strip() and not l.startswith('# sha256')]
# drop the blank-line-only entries: build a compact view that keeps the real line numbers of the transcript
hl = [i + 1 for i, l in enumerate(l2) if re.search(r'REJECT|bad crc|return value|partition info is error|RESULT|every CRC32', l)]
spec('4_emulation', l2, 'text', hl, 'Level 2 (qemu-arm, vendor libota.so unmodified): poc/evidence/l2_qemu_user_transcript.txt - t1 vendor / t2 stale CRC / t3 attacker package')

# ---- Level 1: full system --------------------------------------------------------------------------
r2, r3 = work / 'l1/run2', work / 'l1/run3'
s2 = json.loads((r2 / 'summary.json').read_text()); s3 = json.loads((r3 / 'summary.json').read_text())
def title_value(tag):
    m = re.search(rb'titleValue" value="([^"]*)"', (r2 / ('05_upload_%s.response.bin' % tag)).read_bytes())
    return m.group(1).decode() if m else '-'
L = ['# Full system, QEMU %s' % subprocess.run(['qemu-system-arm', '--version'], capture_output=True, text=True).stdout.split('\n')[0],
     '# ' + re.sub(r'-initrd \S+', '-initrd <work>/l1/poc.cpio.gz', s2['qemu'].replace(str(Path.home()), '~')).replace(',host=', ', host=').replace(',hostfwd=', ', hostfwd=') + "   (typed with '\\' line continuations)",
     '# firmware userspace unmodified: vendor initramfs (/), SquashFS /customer and /app from the package, vendor /sbin/init; XGUI (process name "callManager") serves TCP 80',
     '# run %s: poc/emu/vm_poc.py --cgi   (web UI path)' % r2.name]
for st in s2['steps']:
    n = st['name']
    if n.startswith('02_get_nonce_v0'): continue
    if n.startswith('01'): L.append('%-26s %-52s %s  %d bytes  %s' % (n, 'GET / (no cookie)', st['status'], st['body_bytes'], 'login page' if st.get('login_page') else ''))
    elif n.startswith('02'): L.append('%-26s %-52s %s  nonce=%r  %s' % (n, 'GET /key==nonce?now=<ms> HTTP/1.1 (cookie auth=<id>)', st['status'], st.get('body_preview'), st.get('head', '')[:0]))
    elif n.startswith('03'): L.append('%-26s %-52s %s  %d bytes' % (n, 'POST / encoded=admin:md5(admin:admin:<nonce>)', st['status'], st['body_bytes']))
    elif n.startswith('04'): L.append('%-26s %-52s %s  %d bytes  FORM_SOFTWARE=%s' % (n, 'GET /upgrade.htm (cookie auth=<nonce>)', st['status'], st['body_bytes'], st.get('has_upgrade_form')))
    elif n.startswith('05'):
        tag = n.split('_')[-1]
        desc = 'POST /upgrade.htm multipart part "System" = %s' % dict(t1='t1_vendor.z (genuine, control)', t2='t2_tampered_stale_crc.z', t3='t3_tampered_restamped.z')[tag]
        body = 'page code %s = "Invalid File! Please try again!"' % title_value(tag) if st['body_bytes'] else 'connection closed after %d-byte prefix %r' % (len(st['status']), st['status'])
        L.append('%-26s %-64s %s  %d body bytes  %s  %.2f s' % (n, desc, st['status'] or '(no status line)', st['body_bytes'], body, st['seconds']))
L += ['', '# console lines XGUI printed while it handled the uploads (only ones mentioning the upload):']
for tag in ('t2', 't3'):
    d = (r2 / ('05_upload_%s.console.txt' % tag)).read_bytes().replace(b'\r', b'').decode('latin1')
    d = re.sub("(can't send spi message)+", '', d)
    ls = [l for l in d.split('\n') if re.search(r'RCW_UPLD|file type|tempName', l)]
    for l in ls: L.append('  [%s] %s' % (tag, l.strip()))
L += ['', '# /tmp in the guest after the three uploads (vendor console):']
g = (r2 / 'guest_after.txt').read_bytes().replace(b'\r', b'').decode('latin1')
g = re.sub(r'\x1b\[[0-9;]*m', '', g)
for l in g.split('\n'):
    if re.search(r'ota_download|partition_burning|No such file|XGUI|system_burning', l): L.append('  ' + l.strip())
L += ['', '# run %s: vendor recovery-mode CGI /webroot/cgi-bin/ota-upgrade-cgi run on the guest console (poc/emu/cgi_run.sh),' % Path(r3.name).name,
      '# same vendor libota.so; its own log lines on /dev/console for each package:']
for tag, name in (('t2', 't2_tampered_stale_crc.z'), ('t3', 't3_tampered_restamped.z'), ('t1', 't1_vendor.z (genuine, control)')):
    d = (r3 / ('cgi_%s.console.txt' % tag)).read_bytes().replace(b'\r', b'').decode('latin1')
    d = re.sub("(can't send spi message)+|sha256sum: applet not found\n|_GetCtrlData : ota_OpenFlashCtrl failed\n", '', d)
    ls = [l.strip() for l in d.split('\n') if re.search(r'OTA|rc=', l) and l.strip()]
    L.append('  [%s] %s' % (tag, name))
    for l in ls: L.append('      ' + l)
L = wrap(L)
wr('l1_fullsystem_summary.txt', L)
hl = [i + 1 for i, l in enumerate(L) if re.search(r'03_login|04_get|05_upload_t2|05_upload_t3|05_upload_t1|\[t[123]\] (OTA Error|t)|OTA started|OTA Error|RCW_UPLD|file type', l)]
spec('5_emulation', L, 'text', hl, 'Level 1 (full-system QEMU, XGUI web UI + vendor ota-upgrade-cgi): poc/evidence/l1_fullsystem_summary.txt')
print('\n'.join(L))
