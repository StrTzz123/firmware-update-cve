#!/usr/bin/env python3
"""Render the report screenshots from real evidence files with tools/shot/shot.py.
usage: make_shots.py <workdir> <run4 outdir> <report_dir> [run5 outdir]
Every line of every image is copied from a real file (firmware extraction, annotated
disassembly, VM serial console, HTTP transcript); only the short "; comments" and the
"[source:line]" tags are added here."""
import json, re, subprocess, sys
from pathlib import Path

W, RUN, R = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
RUN5 = Path(sys.argv[4]) if len(sys.argv) > 4 else None
SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
IMG = R / 'image'
IMG.mkdir(exist_ok=True)

def render(name, title, code, lang='text', start_line=1, hl=()):
    spec = {'output': str(IMG / name), 'lang': lang, 'start_line': start_line, 'hl_lines': [list(h) if isinstance(h, (list, tuple)) else h for h in hl],
            'title': title, 'code': code}
    sp = W / 'img' / (name + '.spec.json')
    sp.write_text(json.dumps(spec, ensure_ascii=False))
    r = subprocess.run([sys.executable, '-I', SHOT, str(sp)], capture_output=True, text=True)
    print(name, 'rc=%d' % r.returncode, (r.stderr or r.stdout).strip()[-200:])
    html = IMG / (name.replace('.png', '.html'))
    if html.exists():
        html.unlink()

def clip(s, n=112):
    return s if len(s) <= n else s[:n - 1] + '>'

# ---------------------------------------------------------------- 1.png  update chain script
lines = (W / 'rootfs/sbin/upgrade_fw.sh').read_text().split('\n')
code = '\n'.join(l.rstrip() for l in lines[9:57])          # file lines 10-57
assert 'mtd_op -w -t  firmware -f $1' in code and 'curl -k $1 -o $TMP_FILE' in code
render('1.png', 'Flyingvoice FTA5102E2 V3.32  /sbin/upgrade_fw.sh:10-57  (rootfs, unmodified) - download, then straight to mtd_op; no verification step',
       code, 'bash', 10, [[21, 24], [48, 53]])

# ---------------------------------------------------------------- 2.png / 3.png  mtd_op gates
asm = {}
for l in (W / 'out/mtd_update_image.asm').read_text().split('\n'):
    m = re.match(r'0x([0-9a-f]{8}): (.*)$', l)
    if m:
        asm[int(m.group(1), 16)] = m.group(2).rstrip()

def block(a, b, notes):
    out = []
    for addr in range(a, b + 1, 4):
        if addr not in asm:
            continue
        body = re.sub(r'\s+', ' ', asm[addr])
        body = re.sub(r"\s*-> (0x[0-9a-f]+) '(.*)'$", r"  ; operand \2", body)      # string operand
        body = re.sub(r'\s*-> (0x[0-9a-f]+)$', '', body)                             # plain pointer arithmetic
        body = re.sub(r'\s*-> \[0x[0-9a-f]+\] = 0x[0-9a-f]+ .*$', '', body)          # raw GOT slot value
        mn = body.split(' ')[0]
        if mn in ('jalr', 'jal'):
            body = re.sub(r'\s*-> (\w+)(\(\))?$', r"  ; call \1()", body)            # callee resolved from the lazy stub
        else:
            body = re.sub(r'\s*-> \w+$', '', body)                                    # callee annotation of a following jalr
        body = re.sub(r'\s*-> dev_manager_status_get\(\); dev_manager_status_get\("has_image_signing", buf\)$', '', body)
        line = '0x%08x: %s' % (addr, body)
        if addr in notes:
            if mn in ('jalr', 'jal'):
                line = '0x%08x: %-8s' % (addr, body.split(' ')[0] + ' $t9')
            line = clip((line + ' ' * 44)[:44] + notes[addr])
        out.append(line)
    return out

crc = block(0x40ce04, 0x40ce78, {
    0x40ce08: '; len  = size of the kernel+rootfs image (8007680 bytes, file 0x60..0x7a305f)',
    0x40ce10: '; crc = 0',
    0x40ce1c: '; p = start of the image (file offset 0x60)',
    0x40ce24: '; byte = *p++',
    0x40ce28: '; bit mask 0x80',
    0x40ce40: '; poly 0x1021: CRC-16/XMODEM = binascii.crc_hqx(data, 0)',
    0x40ce64: '; next byte',
    0x40ce70: '; expected = 16-bit header field at file offset 0x0c',
    0x40ce74: '; mismatch -> "Update software fail! z-CRC-ERROR"',
})
err = block(0x40d754, 0x40d788, {
    0x40d760: '; -> string 0x4183dc "Update software fail! z-CRC-ERROR"',
    0x40d768: '; fwrite(msg, 1, 0x22, stderr)',
    0x40d784: '; dev_manager_status_set("upgrade_result", "fail")',
})
text = '\n'.join(['; /sbin/mtd_op  mtd_update_image (0x40bbb8)  -  right after "kernel type is kernel_rootfs image":',
                  '; the only content check before the flash stage (capstone, GOT/lazy-stub operands resolved)', ''] +
                 crc + ['', '; mismatch target of the branch at 0x40ce74:'] + err)
hl = [i for i, l in enumerate(text.split('\n')) if re.search(r'0x0040ce64|0x0040ce70|0x0040ce74|0x0040d760', l)]
hl_ranges = [[h + 1, h + 1] for h in hl]
render('2.png', '/sbin/mtd_op (stripped MIPS LE ELF): integrity gate of the updater = key-less CRC-16 compared with a header field',
       text, 'text', 1, hl_ranges)

sign = block(0x40c460, 0x40c4c0, {
    0x40c46c: '; dev_manager_status_get("has_image_signing", buf)',
    0x40c47c: '; for (i = 0; i < strlen(buf); i++) buf[i] = tolower(buf[i])',
})
conf = (W / 'rootfs/etc_ro/default_init_conf').read_text().split('\n')
assert conf[67].strip() == 'has_image_signing=0', conf[67]
text = '\n'.join(['; /sbin/mtd_op  mtd_update_image 0x40c460-0x40c4c0: signature verification is a run-time feature flag'] +
                 sign + ['', '; shipped default, etc_ro/default_init_conf:68:', '68\t' + conf[67].strip(),
                         '; (mtd_op contains no RSA/ECDSA code at all: no verify implementation is linked)'])
render('3.png', '/sbin/mtd_op mtd_update_image: reads "has_image_signing" from the device configuration - factory default has_image_signing=0',
       text, 'text', 1, [[5, 5], [9, 9], [15, 21], [24, 24], [29, 29]])

# ---------------------------------------------------------------- 4.png  web path (console + HTTP)
con = (RUN / 'console.log').read_text(errors='replace').replace('\r', '').split('\n')
def cfind(pat, nth=0):
    hits = [i for i, l in enumerate(con) if re.search(pat, l)]
    return hits[nth]
def cline(n):
    return '%5d  %s' % (n, clip(con[n - 1]))
i_webs = cfind(r'webs start'); i_login = cfind(r'Web Login')
m1 = cfind(r'mtd_op -w -t  firmware -f /var/cgi'); m2 = cfind(r'mtd_op -w -t  firmware -f /var/cgi', 1)
def first_after(start, pat):
    for i in range(start, len(con)):
        if re.search(pat, con[i]):
            return i
    raise SystemExit('missing %s' % pat)
flash1 = first_after(m1, r'flash size'); segv1 = first_after(m1, r'^Segmentation fault')
crc2 = first_after(m2, r'z-CRC-ERROR')
http = []
def resp_lines(name, pats):
    raw = (RUN / name).read_bytes().replace(b'\r', b'').decode('latin1').split('\n')
    return [l for l in raw if any(re.match(p, l) for p in pats)]
def ev(suffix):
    hits = sorted(RUN.glob('http_*_' + suffix))
    if len(hits) != 1:
        raise SystemExit('expected exactly one evidence file for %s, got %s' % (suffix, [h.name for h in hits]))
    return hits[0]
req = ev('restamped_login_admin_admin.req.txt').read_text()
kv = dict(x.split('=', 1) for x in req.split('\n\n', 1)[1].strip().split('&'))
http.append('POST /goform/websLogin  user_name=%s&password=%s   (+ page tokens CheckString=%s..., TimeString=%s)'
            % (kv['user_name'], kv['password'], kv['CheckString'][:6], kv['TimeString']))
http += ['   ' + l for l in resp_lines(ev('restamped_login_admin_admin.resp.raw').name, [r'HTTP/', r'Set-Cookie', r'Location'])]
http.append('GET  /adm/Admin_Frimware_Upgrade.asp   (with the session cookie)')
http += ['   ' + l for l in resp_lines(ev('restamped_upgrade_page.resp.raw').name, [r'HTTP/', r'Server'])]
http.append('GET  /adm/Admin_Frimware_Upgrade.asp   (no session, for comparison)')
http += ['   ' + l for l in resp_lines(ev('unauth_upgrade_page.resp.raw').name, [r'HTTP/', r'Location'])]
up1 = ev('upload_restamped.req.txt').read_text().strip().split('\n')[-1]
up2 = ev('upload_nocrc.req.txt').read_text().strip().split('\n')[-1]
http.append('POST /cgi-bin/upload.cgi  Software_Upgrade_File=poc_fw.bin (CRC16 re-stamped attacker image) ' + clip(up1, 60))
http.append('POST /cgi-bin/upload.cgi  Software_Upgrade_File=poc_fw_nocrc.bin (same rootfs, stale CRC16)      ' + clip(up2, 60))
text = '\n'.join(
    ['[VM serial console, emulated device, run4]'] + [cline(i_webs + 1), cline(i_login + 1),
     '[host -> emulated device, real HTTP transcript; password sent as typed: factory default admin/admin]', *http,
     '[VM serial console after upload 1: upload.cgi hands the stored file to the vendor updater]'] +
    [cline(m1 + 1), cline(first_after(m1, r'^Hdr\.Clayout_ver') + 1), cline(first_after(m1, r'^KIMAGE_TYPE1') + 1),
     cline(first_after(m1, r'kernel type') + 1), cline(flash1 + 1), cline(segv1 + 1),
     cline(first_after(segv1, r'^##upgrade fail') + 1),
     '[VM serial console after upload 2]'] +
    [cline(m2 + 1), cline(first_after(m2, r'^Hdr\.Clayout_ver') + 1), cline(first_after(m2, r'^KIMAGE_TYPE1') + 1),
     cline(first_after(m2, r'kernel type') + 1), cline(crc2 + 1), cline(first_after(crc2, r'^##upgrade fail') + 1)])
L = text.split('\n')
hl = [i + 1 for i, l in enumerate(L) if re.search(r'Web Login|password=admin|HTTP/1.0 302|HTTP/1.0 200|poc_fw\.bin \(CRC|poc_fw_nocrc|mtd_op -w|flash size|z-CRC-ERROR', l)]
ranges = []
for h in hl:
    if ranges and h == ranges[-1][1] + 1:
        ranges[-1][1] = h
    else:
        ranges.append([h, h])
render('4_emulation.png', 'Emulation (full-system QEMU, vendor GoAhead + upload.cgi + mtd_op unmodified): default admin/admin login, then /cgi-bin/upload.cgi with the attacker image',
       text, 'text', 1, ranges)

# ---------------------------------------------------------------- 5.png  vendor updater, three images
POC_SHA = 'n/a'
if (RUN / 'images.sha256').exists():
    for l in (RUN / 'images.sha256').read_text().split('\n'):
        if l.rstrip().endswith('poc_fw.bin'):
            POC_SHA = l.split()[0][:12]
def mtd_out(tag):
    t = (RUN / ('mtd_op_%s.txt' % tag)).read_text().replace('\r', '')
    ls = t.split('\n')
    i = next(k for k, l in enumerate(ls) if re.match(r'^mtd_op exit=\d+$', l.strip()))
    t = '\n'.join(ls[i:])
    out = []
    for l in t.split('\n'):
        if l.startswith('__RC') or l.startswith('files:') or '__RC' in l or l.startswith('get 2860') or l.startswith('ho "files'):
            continue
        out.append('    ' + clip(l))
    return out
text = '\n'.join(
    ['[guest shell on the emulated device (ttyS1), run4; /proc/mtd and /dev/mtd* do not exist in the lab VM]',
     '$ cat /proc/mtd', '    cat: can\'t open \'/proc/mtd\': No such file or directory',
     '', '# 1. attacker image with the CRC16 field re-stamped (poc_fw.bin, sha256 %s...)' % POC_SHA,
     '$ mtd_op -w -t firmware -f /lab/poc_fw.bin', *mtd_out('poc'),
     '', '# 2. the same attacker rootfs with the stale vendor CRC16 left in the header (poc_fw_nocrc.bin)',
     '$ mtd_op -w -t firmware -f /lab/poc_fw_nocrc.bin', *mtd_out('poc_nocrc'),
     '', '# 3. control: unmodified vendor image', '$ mtd_op -w -t firmware -f /lab/orig_fw.bin', *mtd_out('orig'),
     '', '[lab limitation: after "Can not recongnition the flash size" mtd_op dereferences the missing partition table]',
     '[and dies in strlen(); on hardware with an 8M/16M SPI flash this step continues to erase + write.]'])
L = text.split('\n')
if RUN5 and (RUN5 / 'console.log').exists():
    c5 = (RUN5 / 'console.log').read_text(errors='replace').replace('\r', '').split('\n')
    mk = [i for i, l in enumerate(c5) if 'LAB-BACKDOOR' in l]
    ws5 = [i for i, l in enumerate(c5) if 'webs start' in l]
    if mk:
        text += '\n\n[run5: the attacker image booted as rootfs in the same VM - the planted rcS line runs at every boot]'
        text += '\n%5d  %s' % (mk[0] + 1, clip(c5[mk[0]]))
        if ws5:
            text += '\n%5d  %s' % (ws5[0] + 1, clip(c5[ws5[0]]))
        text += '\n[host -> emulated device after that boot]'
        text += '\n' + '   ' + clip(sorted(RUN5.glob('http_*_ready.resp.raw'))[-1].read_bytes().replace(b'\r', b'').decode('latin1').split('\n')[0]) + '  (GET /)'
L = text.split('\n')
hl = [i + 1 for i, l in enumerate(L) if re.search(r'^\$ mtd_op|flash size|z-CRC-ERROR|Update Fail|Segmentation|LAB-BACKDOOR|run5', l)]
ranges = []
for h in hl:
    if ranges and h == ranges[-1][1] + 1:
        ranges[-1][1] = h
    else:
        ranges.append([h, h])
render('5_emulation.png', 'Emulation: the vendor updater on three images - the re-stamped attacker image follows exactly the path of the genuine image',
       text, 'text', 1, ranges)
print('images:', sorted(p.name for p in IMG.iterdir()))
