#!/usr/bin/env python3
"""Re-run the static verification of B09-25 against the real files and write one evidence file.

usage: static_checks.py --work <_work> --out poc/emu/evidence/static_checks.txt
      (<_work>/R1/{nos,rootfs} and <_work>/fw/<release dir>/*.img come from unpack_fw.py)
"""
import argparse, hashlib, os, re, struct, subprocess, sys, zipfile, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable


def sh(args, cwd):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    return (r.stdout + r.stderr).rstrip('\n')


def nostool(work, *args):
    return sh([PY, '-I', str(HERE / 'nostool.py'), str(work / 'R1' / 'nos')] + list(args), cwd=str(work))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    work = Path(a.work).resolve()
    out = []

    def p(s=''):
        out.append(s)

    img, = (work / 'fw').glob('*/SNR-S2990X-24FQ_R1.0_*.img')
    b = img.read_bytes()
    zpath = Path('/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_09/snr/SNR-S2990X-24FQ_7.5.3.2(R0010.0185).zip')
    p('B09-25 static verification, re-run on the real files (stdlib Python, pyelftools, capstone)')
    p('=' * 100)
    p('zip sha256 %s' % hashlib.sha256(zpath.read_bytes()).hexdigest())
    with zipfile.ZipFile(zpath) as z:
        for i in z.infolist():
            if i.file_size:
                p('  %-52s %10d' % (i.filename.rsplit('/', 1)[1], i.file_size))
    p('%s %d bytes sha256 %s' % (img.name, len(b), hashlib.sha256(b).hexdigest()))
    nos = (work / 'R1' / 'nos').read_bytes()
    p('nos (nos.lzma decompressed) %d bytes sha256 %s' % (len(nos), hashlib.sha256(nos).hexdigest()))
    p('root.cpio %d bytes sha256 %s' % ((work / 'R1' / 'root.cpio').stat().st_size,
                                        hashlib.sha256((work / 'R1' / 'root.cpio').read_bytes()).hexdigest()))
    p()
    p('[1] image header and FIT')
    p('header: [0:8]=%r [8:12]=%s [12:16]=%s (= file size - 16) [16:20]=%s (unknown)' % (b[:8], b[8:12].hex(), b[12:16].hex(), b[16:20].hex()))
    p('        [0x60:0x6a]=%r (project marker) [0x80:0x84]=%s (offset where the FIT ends)' % (b[0x60:0x6a], b[0x80:0x84].hex()))
    p('        [0x84:0x88]=%s [0x88:0xa8]=%s [0xa8:0xac]=%s (unknown; never read by the gate)' % (b[0x84:0x88].hex(), b[0x88:0xa8].hex(), b[0xa8:0xac].hex()))
    fit, total = 0x100, struct.unpack_from('>I', b, 0x104)[0]
    off = fit + struct.unpack_from('>I', b, fit + 8)[0]
    strings = fit + struct.unpack_from('>I', b, fit + 12)[0]
    stack, props = [], []
    while True:
        tok = struct.unpack_from('>I', b, off)[0]
        off += 4
        if tok == 1:
            end = b.index(b'\0', off)
            stack.append(b[off:end].decode())
            off = (end + 1 + 3) & ~3
        elif tok == 2:
            stack.pop()
        elif tok == 3:
            ln, no = struct.unpack_from('>II', b, off)
            off += 8
            name = b[strings + no:b.index(b'\0', strings + no)].decode()
            props.append(('/'.join(stack), name, b[off:off + ln]))
            off = (off + ln + 3) & ~3
        elif tok == 4:
            continue
        elif tok == 9:
            break
    for path, name, val in props:
        if name in ('algo', 'value', 'data', 'compression'):
            s = ('len %d @%#x' % (len(val), b.find(val[:64], fit))) if name == 'data' else val.rstrip(b'\0').decode('latin1')
            if name == 'value':
                s = '0x%s' % val.hex()
                data = next(v for q, n, v in props if q == path.rsplit('/', 1)[0] and n == 'data')
                s += '   (zlib.crc32 of the data as shipped = 0x%08x: %s)' % (zlib.crc32(data), 'matches' if zlib.crc32(data) == int(val.hex(), 16) else 'DIFFERS')
            p('  %-28s %-12s %s' % (path, name, s))
    p('  signature/key/rsa nodes in the FIT: %d' % len([1 for q, n, v in props if re.search(r'sign|key|rsa', q + n)]))
    tail = b[fit + total:]
    p('  after the FIT: %d bytes at 0x%x, bitmap-like data (runs of 0xff/0xd1), no strings' % (len(tail), fit + total))
    p()
    p('[2] symbols in nos (address, size)')
    p(nostool(work, 'sym', '^fsImplWrite$', '^fsImplSeekWrite$', '^fsFileValidCheck$', '^isImgPkg$', '^fsImgPkgCheck$',
              '^fsSinglePkgCheck$', '^fsRomPkgCheck$', '^fsFileOptGet$', '^fsFuncWrite$', '^writeLocalFile$',
              '^loadWriteFiletoFlash$', '^loadCheckCrc$', '^sysCrc32Get$', '^imi_set_img_file$', '^sysBootImgSet$',
              '^_RawBootImgSet$', '^drvOsInit$'))
    p()
    p('[3] file-format table (fsFileOptGet returns rec+0x134 of the matching record)')
    p(sh([PY, '-I', str(HERE / 'fmt_table.py'), str(work / 'R1' / 'nos')], cwd=str(work)))
    p()
    p('[4] BL callers (byte scan of .text)')
    p(nostool(work, 'callers', 'fsImplWrite', 'fsImplSeekWrite', 'fs_write_file', 'fsFileValidCheck', 'loadCheckCrc'))
    p('-- signature primitives')
    p(nostool(work, 'callers', 'RSA_verify', 'RSA_public_decrypt', 'ECDSA_verify', 'ECDSA_do_verify'))
    md5 = nostool(work, 'callers', 'MD5_Init')
    p('-- MD5_Init callers: %d call sites in %d functions; functions whose name does not belong to password/RADIUS/'
      '802.1X/NTP/SNMP/HTTP-digest code: %s'
      % (len(md5.splitlines()), len({l.split(' in ')[1].split('+')[0] for l in md5.splitlines()}),
         sorted({l.split(' in ')[1].split('+')[0].strip('_') for l in md5.splitlines()
                 if not re.search(r'md5|MD5|radius|dot1x|addr2refid|hmac|create_md5', l)})))
    p('-- SHA256_Init / SHA1_Init / HMAC callers inside the update chain: %s'
      % [l for l in nostool(work, 'callers', 'SHA256_Init', 'SHA1_Init', 'HMAC').splitlines()
         if re.search(r'fsImpl|writeLocalFile|tftp|ftp|httpUpdate|loadWrite|loadRead|loadCheck|fsFileValid|fsImg', l)])
    p()
    p('[5] writeLocalFile: the write flags handed to fs_write_file (r3)')
    p(nostool(work, 'dis', '0x00a7b4cc', '0x00a7b4ec'))
    p('...')
    p(nostool(work, 'dis', '0x00a7b564', '0x00a7b58c'))
    p()
    p('[6] drvOsInit: which project marker the *.img check expects')
    p(nostool(work, 'dis', 'drvOsInit', '0x00e934ec'))
    p()
    p('[7] vendor initramfs scripts (real lines)')
    for n in ('etc/server.sh', 'etc/slave.sh', 'etc/inittab'):
        for i, l in enumerate((work / 'R1' / 'rootfs' / n).read_text().split('\n'), 1):
            if l.strip():
                p('  %-16s %2d  %s' % (n + ':', i, l))
    refs = []
    for f in sorted((work / 'R1' / 'rootfs').rglob('*')):
        if f.is_file() and not f.is_symlink() and f.name not in ('server.sh', 'slave.sh'):
            data = f.read_bytes()
            if re.search(rb'server\.sh|slave\.sh', data):
                refs.append(str(f.relative_to(work / 'R1' / 'rootfs')))
    refs += [n for n in ('R1/nos',) if re.search(rb'server\.sh|slave\.sh', (work / n).read_bytes())]
    p()
    p('[8] references to "server.sh" / "slave.sh" in any other file of the R1.0 rootfs (nos included): %s' % (refs or 'none'))
    p('    /bin/unmakepkg (used by etc/unmakepkg.sh) exists: %s' % (work / 'R1' / 'rootfs' / 'bin' / 'unmakepkg').exists())
    Path(a.out).write_text('\n'.join(out) + '\n')
    print('wrote %s (%d lines)' % (a.out, len(out)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
