"""Read-only re-verification of the B09-13 static claims against the unpacked Update Kit.

usage: python -I verify_static.py <kit_dir> <log_path>
Every line of the log is produced from the files in <kit_dir>; nothing is hard-coded except the
offsets that are being checked.
"""
import hashlib
import re
import struct
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_16

kit = Path(sys.argv[1])
log = open(sys.argv[2], 'w')
md = Cs(CS_ARCH_X86, CS_MODE_16)


def out(*a):
    s = ' '.join(str(x) for x in a)
    print(s)
    log.write(s + '\n')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def find_all(buf, needle):
    offs, i = [], buf.find(needle)
    while i != -1:
        offs.append(i)
        i = buf.find(needle, i + 1)
    return offs


def cstr(buf, off, n=100):
    e = buf.find(b'\0', off)
    return buf[off:min(e if e != -1 else off + n, off + n)]


def vendor_sum(b):
    """Byte-for-byte model of UNIFULL.SPB 0xae03: cx = 4*word0 iterations, 2 words (4 bytes) each."""
    w0 = struct.unpack_from('<H', b, 0)[0]
    ax = bx = 0
    for _ in range(4 * w0):
        ax = (ax + struct.unpack_from('<H', b, bx)[0]) & 0xffff
        ax = (ax + struct.unpack_from('<H', b, bx + 2)[0]) & 0xffff
        bx += 4
    return ax, 16 * w0


def dis(buf, start, end, title):
    out('  -- %s' % title)
    for ins in md.disasm(buf[start:end], start):
        out('  %04x  %-18s %s %s' % (ins.address, ins.bytes.hex(' '), ins.mnemonic, ins.op_str))


# ------------------------------------------------------------ 1. module headers
out('== 1. module images: header = word0@0, version(BCD minor,major)@2, type@4..5, entry IP@6, length@8 (LE32), magic@12, checksum@14')
imgs = ['update_rescue/stream.rom', 'update_rescue/rupdate.rom', 'update_rescue/fs.bin',
        'update_rescue/sg.bin', 'update_rescue/bclio.bin', 'update_rescue/xt05.bin', 'update_rescue/UNIFULL.SPB']
for name in imgs:
    b = (kit / name).read_bytes()
    off = 0x100 if name.endswith('SPB') else 0      # SPB = 0x100-byte FC-1 transport header + module
    m = b[off:]
    w0, ver, typ, ip, ln, mg, cs = (struct.unpack_from('<H', m, 0)[0], m[2:4], m[4:6], struct.unpack_from('<H', m, 6)[0],
                                    struct.unpack_from('<I', m, 8)[0], struct.unpack_from('<H', m, 12)[0],
                                    struct.unpack_from('<H', m, 14)[0])
    padded = m + b'\xff' * max(0, 16 * w0 - len(m))
    s, rng = vendor_sum(padded)
    z = bytearray(padded[:rng]); z[14:16] = b'\0\0'
    resum = (-sum(struct.unpack_from('<%dH' % (rng // 2), z, 0))) & 0xffff
    out('  %-26s file=%-6d sha256=%s' % (name, len(b), sha(kit / name)))
    out('      header %s' % m[:16].hex(' '))
    out('      V%02x.%02x type=%r entry=0x%02x length=%d magic=0x%04x stored=0x%04x | word0=%d range=16*word0=%d vendor AX=0x%04x recomputed=0x%04x %s' % (
        ver[1], ver[0], typ.decode('latin1'), ip, ln, mg, cs, w0, rng, s, resum,
        'VALID' if s == 0 else 'INVALID'))

u = (kit / 'update_rescue/UNIFULL.SPB').read_bytes()
r = (kit / 'update_rescue/rupdate.rom').read_bytes()

out()
out('== 1b. compound.bin: RST1 records (ASCII) followed by the module images named by gen.bat')
cb = (kit / 'update_rescue/compound.bin').read_bytes()
names = {0xc000: 'stream.rom', 0xc100: 'fs.bin', 0xc200: 'sg.bin', 0xc400: 'bclio.bin', 0xc500: 'streamapp.cob', 0xce00: 'rupdate.rom'}
pos = 0
while pos < len(cb):
    m = re.match(rb'RST1 Seg:([0-9A-F]{4}) Off:([0-9A-F]{4}) Len:([0-9A-F]{8})\x00', cb[pos:pos + 36])
    if not m:
        out('  %06x: not an RST1 record' % pos)
        break
    seg, off, n = [int(x, 16) for x in m.groups()]
    out('  %06x: %s' % (pos, m.group()[:-1].decode()), )
    pos += 36
    payload = cb[pos:pos + n]
    pos += n
    if n == 0:
        continue
    raw = (kit / 'update_rescue' / names[seg]).read_bytes()
    out('          payload = update_rescue/%s: %s (%d bytes)' % (names[seg], 'IDENTICAL' if payload == raw + b'\0' * (len(raw) & 1) else 'DIFFERENT', n))

# ------------------------------------------------------------ 2. code
out()
out('== 2. UNIFULL.SPB code (file offsets == instruction pointers inside the 64 KiB module)')
dis(u, 0xae03, 0xae24, 'UNIFULL.SPB 0xae03-0xae23: the only integrity routine (same code again at 0x6f54)')
def callers(buf, target):
    return ', '.join('%04xh' % i for i in range(0x110, 0xab86) if buf[i] == 0xe8 and ((i + 3 + struct.unpack_from('<h', buf, i + 1)[0]) & 0xffff) == target)
out('  near calls to 0xae03: %s' % callers(u, 0xae03))
out('  near calls to 0x6f54 (identical copy): %s' % callers(u, 0x6f54))
dis(u, 0x2708, 0x275c, 'UNIFULL.SPB 0x2708-0x275b: HTTP POST upload handler 0x2209..0x2944 (WEB_lStorePostFile), header test after the first block was staged in RAM')
dis(u, 0x2917, 0x2945, 'UNIFULL.SPB 0x2917-0x2944: same handler, end of upload: final checksum before call 0x4d9b')
dis(u, 0x281d, 0x2838, 'UNIFULL.SPB 0x281d-0x2837: bootloader-page guard of the handler (error 9 for segment >= fe00h)')
dis(u, 0x6f14, 0x6f41, 'UNIFULL.SPB 0x6f14-0x6f40: TFTP receive completion: checksum (copy at 0x6f54) before call 0x4d9b')
dis(u, 0xa80d, 0xa886, 'UNIFULL.SPB 0xa80d-0xa885: Intel-HEX loader 0xa7b6..0xa885: type test and checksum before call 0x4d9b')
out('  -- string constants referenced above (data segment base = file offset 0xab86, see notes)')
for ref, off in ((0x1306, 0xbe8c), (0x1319, 0xbe9f), (0x132b, 0xbeb1), (0x1366, 0xbeec)):
    out('  ds:%04x -> file 0x%04x: %r' % (ref, off, cstr(u, off)))

out()
out('== 2b. rupdate.rom code (in-app updater module, V01.01)')
dis(r, 0x9952, 0x9973, 'rupdate.rom 0x9952-0x9972: the same integrity routine')
out('  bytes identical to UNIFULL.SPB 0xae03..0xae23: %s' % (r[0x9952:0x9973] == u[0xae03:0xae24]))
dis(r, 0x2d16, 0x2d4f, 'rupdate.rom 0x2d16-0x2d4e: end of the firmware writer 0x2b58 (flash program calls 0x2abf): checksum of the written page')
dis(r, 0x90fa, 0x9116, 'rupdate.rom 0x90fa-0x9115: flash page scan: type, magic 0xa762, checksum')
out('  -- near calls to 0x9952: %s' % ', '.join('0x%04x' % i for i in range(0x10, 0x9950)
                                           if r[i] == 0xe8 and ((i + 3 + struct.unpack_from('<h', r, i + 1)[0]) & 0xffff) == 0x9952))

# ------------------------------------------------------------ 3. strings
out()
out('== 3. strings (file offsets)')
out('  -- UNIFULL.SPB %d bytes sha256 %s' % (len(u), sha(kit / 'update_rescue/UNIFULL.SPB')))
for needle in (b'update.html', b'rc.cgi', b'<form enctype=multipart/form-data', b'name=target', b'name=file',
               b'Advanced', b'CHKSUM Error', b'File to long!', b'FW UPLOAD CHKSUM FAILURE!', b'Wrong Filetype!',
               b'Wrong Firmwaretype', b'CHECKSUM ERROR', b'Wrong destination file', b'Wrong Sourcefile', b'octet',
               b'Authorization', b'HTTP/1.1 401', b'WWW-Authenticate', b'http://', b'Password'):
    hits = find_all(u, needle)
    out('  %-40r -> %s' % (needle, ', '.join('0x%x' % h for h in hits[:6]) or 'NONE'))
    if hits and needle in (b'<form enctype=multipart/form-data', b'name=target', b'CHKSUM Error', b'FW UPLOAD CHKSUM FAILURE!',
                           b'Wrong Firmwaretype', b'Password'):
        out('      0x%x: %r' % (hits[0], cstr(u, hits[0], 110)))
out('  -- update page text around the form (UNIFULL.SPB 0xb060..):')
seg = u[0xb060:0xb1c0].split(b'\0')
for piece in seg:
    if len(piece) > 12:
        out('      %r' % piece[:150])
st = (kit / 'update_rescue/stream.rom').read_bytes()
out('  -- stream.rom (main application) for comparison')
for needle in (b'HTTP/1.1 401', b'WWW-Authenticate', b'Authorization'):
    out('  %-40r -> %s' % (needle, ', '.join('0x%x' % h for h in find_all(st, needle)[:4]) or 'NONE'))
out('  -- rupdate.rom %d bytes sha256 %s' % (len(r), sha(kit / 'update_rescue/rupdate.rom')))
for off in (0x9a1b, 0x9c1b, 0x9c44, 0x9c62, 0x9c73, 0x9a72, 0xa33f, 0xa6e4, 0xa6ec, 0xa70a, 0xa728, 0xa7a4, 0xa7c0,
            0xa7e4, 0xa853, 0xa8ee, 0xa90e, 0xa956, 0xaa1a):
    out('  0x%04x: %r' % (off, cstr(r, off, 80)))

# ------------------------------------------------------------ 4. crypto scan
out()
out('== 4. crypto / TLS keyword scan over the device components')
pat = re.compile(rb'(?i)(rsa|sha-?\d|sha1|md5|sign|cert|crypt|digest|verif|aes|hash|https|ssl|tls|hmac|x509|private key)')
for name in ['update_rescue/UNIFULL.SPB', 'gold_unit/FBOOT', 'update_rescue/rupdate.rom', 'update_rescue/stream.rom',
             'update_rescue/fs.bin', 'update_rescue/sg.bin', 'update_rescue/bclio.bin', 'update_rescue/blserial.bin',
             'update_rescue/streamapp.cob', 'update_rescue/config.bin']:
    b = (kit / name).read_bytes()
    out('  %-30s %7d bytes  hits=%d' % (name, len(b), len(pat.findall(b))))
for name, b in (('UNIFULL.SPB', u), ('rupdate.rom', r), ('stream.rom', st)):
    out('  %-16s additive-sum loop "26 03 07 43 43": %d   CRC32 polynomial constants: %d   magic a762 immediate: %d' % (
        name, len(find_all(b, bytes.fromhex('2603074343'))), len(find_all(b, bytes.fromhex('2077b8ed'))) + len(find_all(b, bytes.fromhex('b71dc104'))),
        len(find_all(b, bytes.fromhex('62a7')))))

# ------------------------------------------------------------ 5. text evidence
out()
out('== 5. text evidence (file:line)')


def grep(rel, pattern, maxn=12):
    lines = (kit / rel).read_bytes().decode('latin1').splitlines()
    n = 0
    for i, l in enumerate(lines, 1):
        if re.search(pattern, l):
            out('   %s:%d: %s' % (rel, i, l.strip()[:140]))
            n += 1
            if n >= maxn:
                break


grep('_readme1st.txt', r'(?i)bootloader|update mod|web browser|Bootloader', 8)
grep('update_rescue/gen.bat', r'.')
grep('webuidevkit/streamapp/update.ini', r'update_url|barimon_url|remote_update_period|^\s*password|disable_remote_update')
grep('webuidevkit/streamapp/uiupdate.html', r'LSetup\(3,"%s",97|update\.html')
grep('webuidevkit/streamapp/uihupdate.html', r'(?i)always|special mode')
grep('webuidevkit/streamapp/uiadvanced.html', r'update_url')
grep('webuidevkit/streamapp/uiadvanced.html', r'Set Password')
grep('webuidevkit/streamapp/uirupdate.html', r'rc\.cgi|&L\(')
grep('webuidevkit/streamapp/cmd.js', r'rc\.cgi')
grep('versionhistory/rupdate_version.txt', r'(?i)VERSION of the metafile|http|signature|check', 8)
grep('versionhistory/unifull_version.txt', r'(?i)checksum|bPrgFlash|bTestHeader|bootloader$|tftp|wrong target|lStorePostFile', 10)
grep('update_rescue/linux_mac/main.c', r'^(int|void|static|unsigned)\s[^;=]*\(|RST1 Seg', 14)
log.close()
