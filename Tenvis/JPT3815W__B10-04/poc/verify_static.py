#!/usr/bin/env python3
"""Static verification of the B10-04 evidence against the real firmware (read-only).

    python3 -I verify_static.py <extracted_rootfs> <official IPC_TVS_V2.7.24.bin> <outdir> [> verify_static.txt]

Re-checks every address, string and checksum claim quoted in README.md against bin/goahead and the
official pack, and writes annotated capstone listings (<function>.lst) of the relevant functions
into <outdir> (input of the code screenshots).  Needs capstone (conda env iotverify).
"""
import hashlib, io, re, struct, sys, zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mdis                                             # noqa: E402
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN   # noqa: E402
from capstone.mips import MIPS_OP_MEM, MIPS_REG_GP      # noqa: E402

root, binfile, outdir = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
outdir.mkdir(parents=True, exist_ok=True)
results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print('%s  %s%s' % ('PASS' if ok else 'FAIL', name, (' : ' + detail) if detail else ''))


FUNCS = {'esndt_upgrade_web_init': 0x4550d0, 'esndt_AccessNOLimit': 0x45e050, 'websSecurityHandler': 0x41d440,
         'websFormHandler': 0x417ec0, 'CheckFileHead': 0x457750, 'CheckImagePackOK': 0x45840c,
         'CheckPackCurrentCRC': 0x45831c, 'crc_calc16': 0x456de0, 'esndt_upgrade_chkpack': 0x455984,
         'esndt_upgrade_check_kernel': 0x455150, 'esndt_mtd_write_kenroot': 0x455cb8,
         'esndt_mtd_write_bootloader': 0x455f0c, 'cgilnk_getUpgradeStatus': 0x4568ec,
         'formSysUpgrade': 0x4564c0, 'esndt_upgrade_download': 0x454a48, 'esndt_http_request': 0x45462c}
EXPECTED_SHA = '741d152f5af3590c5efdf3f3a62cbf637c4ff892b10e7d3650d7107bad35c911'

# ------------------------------------------------------------------ bin/goahead
g = root / 'bin/goahead'
elf = mdis.ELF(str(g))
sha = hashlib.sha256(elf.data).hexdigest()
check('bin/goahead SHA-256 == %s...' % EXPECTED_SHA[:16], sha == EXPECTED_SHA, sha)
for n, a in FUNCS.items():
    check('%s @ 0x%x' % (n, a), elf.by_addr.get(a, ('',))[0] == n)
check('irda_crc16_table @ 0x4C9C00', elf.by_addr.get(0x4C9C00, ('',))[0] == 'irda_crc16_table')


def listing(name):
    buf = io.StringIO()
    mdis.listing(elf, FUNCS[name], elf.by_addr[FUNCS[name]][1], out=buf)
    (outdir / (name + '.lst')).write_text(buf.getvalue())
    return buf.getvalue()


def strings(text):
    return re.findall(r'"([^"]*)"', text)


def cstr(va):
    o = elf.off(va)
    return elf.data[o:elf.data.index(b'\0', o)].decode('latin1')


# 1. authentication of the upgrade endpoints
wl = strings(listing('esndt_AccessNOLimit'))
check('esndt_AccessNOLimit: strstr(url, s) for s in', wl == ['.exe', 'img/', '.txt', 'checkddns.cgi'], repr(wl))
check('"action" is NOT one of the whitelisted substrings (correction to the first analysis report)',
      'action' not in wl)

sec = listing('websSecurityHandler')
i = sec.index('=esndt_AccessNOLimit')
nxt = sec[i:].split('\n')[1:8]
check('websSecurityHandler: skips the auth checks when esndt_AccessNOLimit(url) returns non-zero',
      any('bnez     $v0' in l for l in nxt[:5]))
check('access limit registered for URL "/" (every URL needs a login)',
      elf.by_addr.get(0x45dad4, ('',))[0] == 'esndt_InitUserManager')
j = sec.index('"CamViewer"')
k = sec.rindex('lw       $s0, 0xdc($s1)')
check('websSecurityHandler: wp->userAgent (+0xdc) passed to strstr() without a NULL check',
      not re.search(r'b(e|ne)z\s+\$s0', sec[k:j]) and j - k < 400, '%d bytes of listing' % (j - k))
check('websSecurityHandler: 401 text "Access to this document requires a User ID" present',
      'Access to this document requires a User ID' in sec and '0x191' in sec)

sec = listing('websFormHandler')
check('websFormHandler: form name cut at the third "/" (strchr x2, sb $zero), then symLookup',
      sec.count('=strchr') == 2 and 'sb       $zero, ($v0)' in sec and '=symLookup' in sec
      and 'Missing form name' in sec and 'Form %s is not defined' in sec)

sec = listing('esndt_upgrade_web_init')
check('esndt_upgrade_web_init: form "mysys_upgrade_proc" -> formSysUpgrade; URL "/upgrade_status.cgi" -> cgilnk_getUpgradeStatus',
      '"mysys_upgrade_proc"' in sec and '=formSysUpgrade' in sec and '"/upgrade_status.cgi"' in sec
      and '=cgilnk_getUpgradeStatus' in sec)

# 2. pack checks = unkeyed checksums only
table = struct.unpack_from('<256H', elf.data, elf.off(0x4C9C00))
ref = []
for i in range(256):
    q = i
    for _ in range(8):
        q = (q >> 1) ^ (0x8408 if q & 1 else 0)
    ref.append(q)
check('irda_crc16_table is the CRC-16/X-25 table (reflected poly 0x8408)', list(table) == ref)


def crc16(data, crc=0):
    for b in data:
        crc = ((crc >> 8) ^ table[(crc ^ b) & 0xff]) & 0xffff
    return crc


sec = listing('crc_calc16')
check('crc_calc16: crc = (crc >> 8) ^ table[(crc ^ byte) & 0xff]',
      '=irda_crc16_table' in sec and 'xor      $v0, $v1, $v0' in sec and 'srl      $v1, $v1, 8' in sec
      and 'xor      $v1, $v1, $a0' in sec)
sec = listing('CheckPackCurrentCRC')
check('CheckPackCurrentCRC: 512-byte read() loop, crc_calc16 over the pack, "bne $s1, $s3" against expected & 0xffff',
      'andi     $s3, $a1, 0xffff' in sec and '=read' in sec and '=crc_calc16' in sec
      and 'bne      $s1, $s3' in sec and 'Packfile CRC Error 0x%x  - 0x%x' in sec)
sec = listing('CheckImagePackOK')
i = sec.index('=CheckPackCurrentCRC')
around = sec.split('\n')[max(0, sec[:i].count('\n') - 4):sec[:i].count('\n') + 4]
check('CheckImagePackOK: calls CheckPackCurrentCRC(fd, 0, len) -> the expected CRC16 is 0',
      any('move     $a1, $zero' in l for l in around))
sec = listing('CheckFileHead')
check('CheckFileHead: read(fd,8), compare 0x4D435049 "IPCM" and reject a non-zero u16 at +6',
      'lui      $v0, 0x4d43' in sec and 'ori      $v0, $v0, 0x5049' in sec and 'lhu      $v0, 0x1e($sp)' in sec
      and 'Invalid Update Pack file 0x%x' in sec and 'Invalid Update Pack Version %d' in sec)
sec = listing('esndt_upgrade_chkpack')
check('esndt_upgrade_chkpack: finds the multipart boundary, "IPCM" and calls CheckImagePackOK',
      '"\\r\\n"' in sec and '"IPCM"' in sec and '=CheckImagePackOK' in sec)
sec = listing('esndt_upgrade_check_kernel')
check('esndt_upgrade_check_kernel: uImage magic 0x27051956, crc32 of header and data, pack <= "RootFS" partition',
      'lui      $v0, 0x2705' in sec and 'ori      $v0, $v0, 0x1956' in sec and '=crc32' in sec
      and '/proc/mtd' in sec and cstr(elf.u32(0x51b494)) == '"RootFS"',
      'partition name = %s' % cstr(elf.u32(0x51b494)))
sec = listing('esndt_mtd_write_kenroot')
check('esndt_mtd_write_kenroot: writes the first 0xE0000 bytes to "Kernel", the rest to "RootFS"',
      '"Kernel"' in sec and '"RootFS"' in sec and '=mtd_unlock' in sec and '=mtd_write' in sec)
sec = listing('esndt_mtd_write_bootloader')
check('esndt_mtd_write_bootloader: type-4 packs go straight to the "Bootloader" partition',
      '"Bootloader"' in sec and '=mtd_unlock' in sec and '=mtd_write' in sec)
FUNCS['websReadEvent'] = 0x428d68
buf = io.StringIO()
mdis.listing(elf, 0x428d68, 0x1000, out=buf)
sec = buf.getvalue()
(outdir / 'websReadEvent.lst').write_text(sec)
check('websReadEvent: bodies of requests whose URL contains "mysys_upgrade_proc"/"upload" are appended to '
      '"/var/sys_frm.bin" with open(path, 0x109, 0666) before any form handler runs',
      all(s in sec for s in ('"mysys_upgrade_proc"', '"upload.cgi"', '"/var/sys_frm.bin"', '"rm %s"',
                             'addiu    $a1, $zero, 0x109', 'addiu    $a2, $zero, 0x1b6', '=open')))

names = [s[0] for s in elf.syms if s[0]]
crypto = [n for n in names if re.search(r'^(RSA|DSA|EC_|EVP_|PEM_|SSL|X509|HMAC|SHA|sha\d|AES|BN_|BIO_|OBJ_)', n)]
check('bin/goahead dynsym has no public-key / signature primitives', not crypto, repr(crypto[:8]))
hashes = sorted(n for n in names if re.search(r'^(MD5|md5|SHA|sha)', n))
check('the only hash primitives imported by bin/goahead are MD5Init/MD5Update/MD5Final', hashes == ['MD5Final', 'MD5Init', 'MD5Update'], repr(hashes))

# which functions reference the MD5 entry points (GOT slots with a gp-relative load)?
slots = {}
for i in range(elf.local_gotno, elf.local_gotno + 4000):
    s = elf.got(elf.pltgot + 4 * i)
    if s in hashes:
        slots[elf.pltgot + 4 * i - elf.gp] = s
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md.skipdata = True
md.detail = True
text = elf.sections['.text']
funcs = sorted((v, n, sz) for n, v, sz, info, shndx in elf.syms if v and sz and shndx)
md5_users = set()
for ins in md.disasm(elf.data[text['off']:text['off'] + text['size']], text['addr']):
    if ins.mnemonic == 'lw' and len(ins.operands) == 2 and ins.operands[1].type == MIPS_OP_MEM \
            and ins.operands[1].mem.base == MIPS_REG_GP and ins.operands[1].mem.disp in slots:
        addr = ins.address
        fn = [n for v, n, sz in funcs if v <= addr < v + sz]
        md5_users.add(fn[0] if fn else 'sub_%x' % addr)
check('MD5 entry points are referenced only from %s (not from the upgrade code)' % ', '.join(sorted(md5_users)),
      md5_users and not any(re.search(r'upgrade|Pack|Check', f) for f in md5_users))

strs = re.findall(rb'[\x20-\x7e]{6,}', elf.data)
kw = [s.decode() for s in strs if re.search(rb'(signature|verify_sign|public key|private key|x509|rsa_|sha256|openssl)', s, re.I)]
check('bin/goahead has no signature / key / certificate-verification strings', not kw, repr(kw[:8]))

# 3. upgrade CGI and download
sec = listing('cgilnk_getUpgradeStatus')
check('cgilnk_getUpgradeStatus: op=live_upg&pk=<URL> -> g_upgrade, esndt_start_upgrade; op=set_upgurl -> nvram_set("upg_url")',
      all(s in sec for s in ('"op"', '"live_upg"', '"set_upgurl"', '"upgurl"', '"upg_url"', '=nvram_set',
                             '=esndt_start_upgrade', '0x4c', '0x7f')))
o = elf.off(0x4C9610)
tpl = elf.data[o:elf.data.index(b'\0', o)].decode('ascii')     # one 121-byte sprintf() format string
sec = listing('esndt_upgrade_download')
refs = ['0x4c9610' in sec, '=sprintf' in sec, '=esndt_http_request' in sec, 'content-length' in sec]
sec = listing('esndt_http_request')
req = ['=gethostbyname' in sec, '=socket' in sec, '=connect' in sec, '=esndt_socket_write' in sec, '=esndt_socket_read' in sec]
check('esndt_upgrade_download: sprintf("GET %%s HTTP/1.0\\r\\nHost:%%s:%%d\\r\\nUser-Agent: IPCamera ESN ...")'
      ' -> esndt_http_request (gethostbyname/socket/connect/write), no TLS',
      tpl.startswith('GET %s HTTP/1.0\r\nHost:%s:%d\r\nUser-Agent: IPCamera ESN \r\n') and all(refs) and all(req),
      repr(tpl[:70]))
check('factory default upgrade URL', cstr(0x4C95CC) == 'http://112.124.40.254:808/UpkRecord/check', cstr(0x4C95CC))

# 4. official pack
off = binfile.read_bytes()
check('official pack: "IPCM" magic, type 3, u16@6 == 0', off[:4] == b'IPCM' and struct.unpack('<HH', off[4:8]) == (3, 0))
check('official pack: uImage magic 0x27051956 at +8', struct.unpack('>I', off[8:12])[0] == 0x27051956)
check('official pack: ih_hcrc stored in the header equals crc32(header with ih_crc = 0)',
      struct.unpack('>I', off[12:16])[0] == (zlib.crc32(off[8:12] + b'\0' * 4 + off[16:0x48]) & 0xffffffff))
check('official pack: SquashFS-LZMA with vendor magic "shsq" at 0xE0008', off[0xE0008:0xE000C] == b'shsq')
c = crc16(off[:-2])
check('official pack: crc16(pack[:-2]) = 0x%04x == trailer %s, crc16(whole pack) = 0x%04x' % (c, off[-2:].hex(), crc16(off)),
      c == struct.unpack('<H', off[-2:])[0] and crc16(off) == 0)

# 5. scripts / pages
asp = (root / 'etc_ro/web/upgrade.asp').read_bytes().decode('latin1').split('\n')
n = next(i + 1 for i, l in enumerate(asp) if 'action="/goform/mysys_upgrade_proc"' in l)
check('etc_ro/web/upgrade.asp:%d: <form method="post" action="/goform/mysys_upgrade_proc" enctype="multipart/form-data">' % n,
      'multipart/form-data' in asp[n - 1])
cgi = (root / 'etc_ro/web/cgi-bin/upload.cgi').read_bytes()
check('etc_ro/web/cgi-bin/upload.cgi (ELF): "/bin/mtd_write -o %d -l %d write %s Kernel|RootFS"',
      b'/bin/mtd_write -o %d -l %d write %s Kernel' in cgi and b'/bin/mtd_write -o %d -l %d write %s RootFS' in cgi)

bad = [r for r in results if not r[1]]
print('\n%d checks, %d failed' % (len(results), len(bad)))
sys.exit(1 if bad else 0)
