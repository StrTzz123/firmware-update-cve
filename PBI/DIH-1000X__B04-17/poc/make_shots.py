#!/usr/bin/env python3
"""Render the report screenshots from real evidence with tools/shot/shot.py.

usage: python3 make_shots.py --dis <dir with jdis.py *.txt listings> --run <run dir of poc/emu/run_poc.py>
                             --image <report_dir>/image --ev <report_dir>/poc/evidence

Nothing is retyped: code images are byte ranges cut from the jdis.py listings of the
vendor class files, emulation images are lines selected from the PoC transcript and
from the guest's serial-console evidence dump. The selected text is also written to
poc/evidence/ so that it can be diffed against the originals.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

SHOT = str(Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py')
ap = argparse.ArgumentParser()
ap.add_argument('--dis', required=True)
ap.add_argument('--run', required=True)
ap.add_argument('--image', required=True)
ap.add_argument('--ev', required=True)
a = ap.parse_args()
dis, run, image, ev = Path(a.dis).resolve(), Path(a.run).resolve(), Path(a.image).resolve(), Path(a.ev).resolve()  # shot.py needs absolute paths
ev.mkdir(parents=True, exist_ok=True)
image.mkdir(parents=True, exist_ok=True)


def method_block(cls, method):
    lines = (dis / (cls + '.txt')).read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith('// method ') and (' ' + method) in l)
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('// method ')), len(lines))
    return lines[start], lines[start:end]


def excerpt(cls, method, ranges, hl_pcs):
    """ranges: list of (pc_from, pc_to) inclusive; returns (text, hl_line_numbers)."""
    header, block = method_block(cls, method)
    by_pc = {}
    for l in block:
        m = re.match(r'\s*(\d+): ', l)
        if m:
            by_pc[int(m.group(1))] = l
    out = ['// --- %s' % header[3:]]
    hl = []
    for lo, hi in ranges:
        for pc in sorted(p for p in by_pc if lo <= p <= hi):
            out.append(by_pc[pc])
            if any(x <= pc <= y for x, y in hl_pcs):
                hl.append(len(out))
    return '\n'.join(out) + '\n', hl


def join(parts):
    text, hl, n = [], [], 0
    for t, h in parts:
        ls = t if isinstance(t, list) else t.rstrip('\n').split('\n')
        text += ls
        hl += [x + n for x in h]
        n += len(ls)
    return '\n'.join(text) + '\n', hl


def shot(name, title, code, lang, hl, start_line=1):
    spec = image / (name + '.json')
    import json
    spec.write_text(json.dumps({'output': str(image / (name + '.png')), 'lang': lang, 'start_line': start_line,
                                'hl_lines': hl, 'title': title, 'code': code}))
    r = subprocess.run([sys.executable, SHOT, str(spec)], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    spec.unlink()
    html = image / (name + '.html')
    if html.exists():
        html.unlink()   # shot.py leaves a .html next to the png
    for ln in code.split('\n'):
        if len(ln) > 150:
            print('  long line (%d): %s' % (len(ln), ln[:80]))


# ---------------------------------------------------------------- 1: the self-referential check
t, h = excerpt('SystemServiceImpl', 'uploadFile', [(462, 637)],
               [(500, 505), (553, 556), (602, 607), (613, 634)])
(ev / '1_uploadFile_462-637.txt').write_text(t)
shot('1', '6000V/WEB-INF/classes/com/pbi/system/service/impl/SystemServiceImpl.class - uploadFile(): bytecode offsets 462-637 (only integrity check + chmod sink)', t, 'text', h)

# ---------------------------------------------------------------- 2: unsanitised filename -> path, and the "MD5"
t1, h1 = excerpt('UpgradeFileDecodeUtils', 'decodeFiles', [(10, 69)],
                 [(11, 16), (17, 28), (33, 33), (45, 45), (51, 51), (66, 66), (112, 112)])
t2, h2 = excerpt('UpgradeFileDecodeUtils', 'generateMD5File', [(16, 27), (48, 77), (192, 210)],
                 [(53, 58), (66, 74), (201, 207)])
t, h = join([(t1, h1), ([''], []), (t2, h2)])
(ev / '2_decodeFiles_generateMD5File.txt').write_text(t)
shot('2', '6000V/WEB-INF/classes/com/pbi/system/util/UpgradeFileDecodeUtils.class - decodeFiles() 10-69 and generateMD5File() 16-27,48-77,192-210', t, 'text', h)

# ---------------------------------------------------------------- 3: the sinks
t1, h1 = excerpt('ShellUtils', 'execShellCmd(Ljava/lang/String;Z)V', [(0, 36)], [(6, 6), (11, 11), (26, 26), (33, 33)])
t2, h2 = excerpt('SystemServiceImpl', 'upgrade', [(175, 253)], [(187, 187), (205, 205), (232, 232), (250, 250)])
t3, h3 = excerpt('SystemServiceImpl', 'deleteUpgradeFiles', [(30, 48)], [(34, 34), (48, 48)])
t, h = join([(t1, h1), ([''], []), (t2, h2), ([''], []), (t3, h3)])
(ev / '3_shell_sinks.txt').write_text(t)
shot('3', 'ShellUtils.execShellCmd(String,boolean) 0-36  +  SystemServiceImpl.upgrade() 175-253  +  deleteUpgradeFiles() 30-48', t, 'text', h)

# ---------------------------------------------------------------- 4: transcript
tr = run / 'transcript.txt'
L = tr.read_text(errors='replace').splitlines()
pat = re.compile(r'^(B04-17 PoC transcript|factory-default|### login|=== STEP (1|2|3a|3b|4|5|6|7a|7b|7c|7d):|>>> multipart|>>> body|<<< HTTP|<<< (Location|Content-Length)|<<< \{"resultType)')


# the package size is already listed in poc/crafted.log; keep the lines short
sel = [re.sub(r' \(\d+ bytes of package data\)', '', l) for l in L if pat.search(l)]
raw = (run / 'unauth_upgrade.raw').read_text(errors='replace').replace('\r\n', '\n').split('\n')
raw = [l for l in raw if l.startswith('HTTP/') or l.startswith('Content-Length')]
text = ['[host] curl -sS -i -X POST --data path=/usr/local/upgrades/bootpoc http://127.0.0.1:<port>/upgrade.do   (anonymous, raw response)'] + raw + [''] + sel
# final listing (step 8): the one-line JSON is shown one field per line; fields that do not
# matter for the PoC are dropped (see the bracketed note line)
js = next(l for l in L if l.startswith('<<< {"deviceName"')).split('<<< ', 1)[1]
pretty = re.sub(r',("(\w+)":)', r',\n\1', js.replace('"upgradeInfos":[{', '"upgradeInfos":[\n{').replace('},{', '},\n{'))
jlines = ['<<< ' + x for x in pretty.split('\n')]
drop = re.compile(r'"(deviceSerialnumber|productName|liscenseStatus|lastModified|size|baseEmpowerInfo|timeZoneID|systemTime)"')
text += [next(l for l in L if l.startswith('=== STEP 8'))] + ['[step 8 JSON shown one field per line; fields deviceSerialnumber, productName, liscenseStatus, lastModified, size,',
         ' timeZoneID, systemTime and baseEmpowerInfo omitted]'] + [l for l in jlines if not drop.search(l)]
hl = [i + 1 for i, l in enumerate(text) if re.search(r'filename="x;id|Upload_Success|MD5 checkout|Upgrade_Success|main.jsp|Content-Length: 0|"name":"(bootpoc|evil_)', l)]
(ev / '4_transcript_selected.txt').write_text('\n'.join(text) + '\n')
shot('4_emulation', 'Full-system QEMU (x86-64 KVM guest, vendor Tomcat 7.0.107/6000V unmodified) - PoC HTTP transcript (poc/poc.py), verbatim', '\n'.join(text) + '\n', 'text', hl)

# ---------------------------------------------------------------- 5: guest evidence
E = (run / 'evidence.txt').read_text(errors='replace').splitlines()
want = re.compile(r'^(--- tomcat \(java\) pid|Name:\tjava|--- cat |uid=0|euid:|script:|parent uid:|PBI-POC|md5 entry|md5sum|[0-9a-f]{32}  /usr|cat: can.t open|--- md5sum)')
logw = re.compile(r'(Start Upgrade|PBI-POC|MD5 checkout|login success)')
sel = []
for l in E:
    if want.search(l) or logw.search(l):
        sel.append(l if len(l) <= 150 else l[:150])
text = ['[guest] serial console evidence dump of the lab VM (poc/emu/guest.sh), verbatim, log lines cut at 150 chars', ''] + sel
hl = [i + 1 for i, l in enumerate(text) if re.search(r'^(uid=0|euid: 0|parent uid: 0|PBI-POC)|:780~~PBI-POC|82e661ad', l)]
(ev / '5_guest_evidence_selected.txt').write_text('\n'.join(text) + '\n')
shot('5_emulation', 'Same guest - marker files written by the injected commands / by upgrade.sh, and vendor application log (/usr/log/*.log)', '\n'.join(text) + '\n', 'text', hl)
