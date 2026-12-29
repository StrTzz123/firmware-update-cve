#!/usr/bin/env python3
"""Render the five report screenshots with tools/shot/shot.py from REAL evidence files only.

Every screenshot is a verbatim slice of a file in poc/evidence/ or emulation_evidence/report_run/
(the numbers printed on the left are the line numbers of that source file, or of the generated
excerpt file for images 3-5; an excerpt only copies contiguous line ranges and records where each
range came from).  Nothing is typed by hand.

Usage (from anywhere):  python3 poc/make_shots.py
"""
import json
import pathlib
import subprocess
import sys
import tempfile

RD = pathlib.Path(__file__).resolve().parents[1]
EV = RD / 'poc' / 'evidence'
RUN = RD / 'emulation_evidence' / 'report_run'
IMG = RD / 'image'
SHOT = pathlib.Path.home() / 'FirmwareUpdateAudit' / 'tools' / 'shot' / 'shot.py'


def lines_of(path):
    return path.read_text(encoding='utf-8', errors='replace').split('\n')


def find_line(path, needle, nth=1, start=1):
    """1-based number of the nth line (at or after <start>) containing <needle>."""
    hits = [i + 1 for i, l in enumerate(lines_of(path)) if needle in l and i + 1 >= start]
    assert len(hits) >= nth, 'not found in %s: %r' % (path.name, needle)
    return hits[nth - 1]


def slice_lines(path, first, last):
    """1-based inclusive slice, right-stripped. Returns (text, start_line, {source line -> shown line})."""
    text = '\n'.join(l.rstrip() for l in lines_of(path)[first - 1:last])
    return text, first, {first + k: first + k for k in range(last - first + 1)}


def write_excerpt(name, blocks):
    """blocks: list of (source path, first line, last line). Writes poc/evidence/<name>.

    Returns (path, to_excerpt) where to_excerpt(src, line) is the line number inside the excerpt.
    """
    out, mapping, cursor = [], {}, 0
    for src, first, last in blocks:
        text = [l.rstrip() for l in lines_of(src)[first - 1:last]]
        out.append('# ---- %s : lines %d-%d (verbatim) ----' % (src.relative_to(RD).as_posix(), first, last))
        out.extend(text)
        out.append('')
        for k in range(len(text)):
            mapping[(src.name, first + k)] = cursor + 2 + k
        cursor += len(text) + 2                                      # 1 header line + text (blank line not counted twice)
    assert cursor == len(out), (cursor, len(out))
    path = EV / name
    path.write_text('\n'.join(out).rstrip('\n') + '\n', encoding='utf-8')
    return path, (lambda src, line: mapping[(src.name, line)])


def render(name, code, start_line, hl_lines, title, lang='text'):
    IMG.mkdir(exist_ok=True)
    out = IMG / name
    with tempfile.TemporaryDirectory(prefix='b02-23-shot-') as tmp:
        spec = pathlib.Path(tmp) / (name + '.json')
        spec.write_text(json.dumps({'output': str(out), 'lang': lang, 'start_line': start_line,
                                    'hl_lines': hl_lines, 'title': title, 'code': code}), encoding='utf-8')
        subprocess.run([sys.executable, str(SHOT), str(spec)], check=True)
    html = out.with_suffix('.html')                                   # side file written by shot.py, not part of the report
    if html.exists():
        html.unlink()
    assert out.exists(), out


def main():
    upd = EV / 'ix3000_SS_NETMAIN_UpdateFile_0x3addc.asm'
    pfx = EV / 'ix3000_SS_NETMAIN_Update_PathFileEx_0x3aad0.asm'

    # 1) the complete .udx validation of SS_NETMAIN_UpdateFile (type 0x10): VA 0x3af90 .. 0x3b0c4
    a, b = find_line(upd, '0003af90 '), find_line(upd, '0003b0c4 ')
    code, start, _ = slice_lines(upd, a, b)
    hl = [[find_line(upd, '0003b028 '), find_line(upd, '0003b090 ')],     # trailer/header magic, flag bits, length
          [find_line(upd, '0003b0a4 '), find_line(upd, '0003b0bc ')]]     # "Ready SS_NETMAIN_Update_PathFileEx" + dispatch
    render('1.png', code, start, hl,
           'ix3000!SS_NETMAIN_UpdateFile VA 0x3af90-0x3b0c4  (poc/evidence/%s lines %d-%d): every check a .udx has to pass'
           % (upd.name, a, b))

    # 2) record dispatch: 'run_once.sh' -> write + system(); any other path -> file overwrite
    a, b = find_line(pfx, '0003ac9c '), find_line(pfx, '0003ad0c ')
    code, start, _ = slice_lines(pfx, a, b)
    hl = [[find_line(pfx, '0003aca0 '), find_line(pfx, '0003acf0 ')],     # strcmp "run_once.sh" ... system()
          [find_line(pfx, '0003acf8 '), find_line(pfx, '0003ad08 ')]]     # SS_NETMAIN_WriteFileToFlash(path, data, size)
    render('2.png', code, start, hl,
           'ix3000!SS_NETMAIN_Update_PathFileEx VA 0x3ac9c-0x3ad0c  (poc/evidence/%s lines %d-%d): what a record becomes'
           % (pfx.name, a, b))

    # 3) real server command output: vendor .udx header + import table of ix3000
    hdr, imp = EV / 'udx_vendor_headers.txt', EV / 'ix3000_imports.txt'
    hdr_last = find_line(hdr, '== _work/unpacked/zip/') + 1
    a = find_line(imp, '$ readelf --dyn-syms -W ix3000 | grep -c FUNC')
    b = len(lines_of(imp))
    while not lines_of(imp)[b - 1].strip():
        b -= 1
    path, to = write_excerpt('excerpt_static_checks.txt', [(hdr, 1, hdr_last), (imp, a, b)])
    zeros = [to(imp, k) for k in range(a, b + 1) if lines_of(imp)[k - 1].strip() == '0']
    render('3.png', path.read_text(encoding='utf-8').rstrip('\n'), 1,
           [[to(hdr, 1), to(hdr, 5)]] + zeros,                   # 64-byte vendor header: magic, version, flags, model, count, length
           'server output: vendor .udx header (od) + readelf import table of ix3000  (poc/evidence/%s)' % path.name)

    # 4) live HTTP transcript of the emulated camera (driver bookkeeping lines "--- step ..." omitted)
    probes = RUN / 'probes.txt'
    pl = lines_of(probes)
    a1 = find_line(probes, '### unauthenticated upload')
    b1 = find_line(probes, 'Content-Type: text/html', start=a1)
    a2 = find_line(probes, '### credential oracle')
    a3 = find_line(probes, '### credential oracle', nth=2)
    b3 = find_line(probes, 'Request failed: Invalid request!')
    a4 = find_line(probes, '### negative control')
    b4 = find_line(probes, 'Request failed: The upgrade file is not correct!')
    a5 = find_line(probes, '### PoC: forged .udx')
    b5 = find_line(probes, '--- step upload_poc') - 1                 # last line = "Size = 1378 bytes"
    blocks = [(probes, a1, b1), (probes, a2, a3 - 2), (probes, a3, b3), (probes, a4, b4), (probes, a5, b5)]
    path, to = write_excerpt('excerpt_emulation_http.txt', blocks)
    r401a = find_line(probes, 'HTTP/1.1 401 Unauthorized', start=a1)
    r401b = find_line(probes, 'HTTP/1.1 401 Unauthorized', start=a2)
    r200a = find_line(probes, 'HTTP/1.0 200 OK', start=a3)
    r200b = find_line(probes, 'HTTP/1.0 200 OK', start=a4)
    r200c = find_line(probes, 'HTTP/1.0 200 OK', start=a5)
    size = find_line(probes, 'Size = 1378 bytes')
    render('4_emulation.png', path.read_text(encoding='utf-8').rstrip('\n'), 1,
           [[to(probes, r401a), to(probes, r401a) + 1],      # no credentials            -> 401 Unauthorized
            [to(probes, r401b), to(probes, r401b) + 1],      # admin + empty password    -> 401 Unauthorized
            to(probes, r200a),                               # admin / admin (factory default) -> 200
            [to(probes, b4 - 3), to(probes, b4)],             # wrong declared length     -> rejected
            [to(probes, r200c), to(probes, size)]],          # forged .udx               -> accepted
           'full-system QEMU: HTTP exchange with the live vendor ix3000  (poc/evidence/%s, copied from probes.txt)' % path.name)

    # 5) device-side result: files in the guest + the daemon's own log
    g1 = find_line(probes, '### guest command: ls -l')
    g2 = find_line(probes, 'cb3cf360ecdcbf19b8247d960a707f7f')
    l1 = next(k + 1 for k, l in enumerate(pl) if l.startswith('application.log:') and 'name:/poc.udx, len:1378' in l)
    l2 = len(pl)
    while not pl[l2 - 1].strip():
        l2 -= 1
    path, to = write_excerpt('excerpt_emulation_device.txt', [(probes, g1, g2), (probes, l1, l2)])
    keep = ('/tmp/b02_23_written_by_udx', '/tmp/run_once.sh', 'Uid:', 'written by an attacker-controlled',
            'd64913be6988ef7a24b79701b6a863a3', 'Ready SS_NETMAIN_Update_PathFileEx', 'UPDATE PathFileEx DONE!')
    hl = []
    for first, last in ((g1, g2), (l1, l2)):
        hl += [to(probes, k) for k in range(first, last + 1) if any(w in pl[k - 1] for w in keep)]
    render('5_emulation.png', path.read_text(encoding='utf-8').rstrip('\n'), 1, hl,
           'full-system QEMU: guest file system after the upload + ix3000 stdout  (poc/evidence/%s, copied from probes.txt)' % path.name)
    for f in sorted(IMG.iterdir()):
        print(f.relative_to(RD))


if __name__ == '__main__':
    main()
