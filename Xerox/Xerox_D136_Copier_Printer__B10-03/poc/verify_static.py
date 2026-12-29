#!/usr/bin/env python3
"""B10-03 static evidence: offsets of the update-chain strings in the three code images.

usage: python3 -I verify_static.py <outdir produced by unpack.py>     (output == poc/evidence_static_strings.txt)
"""
import hashlib
import re
import sys
from pathlib import Path

x = Path(sys.argv[1])
a = (x / 'D136CP_XC_350221_171006.bin').read_bytes()
small = (x / 'vx-small.raw').read_bytes()
main = (x / 'vx-main.raw').read_bytes()
rom = (x / 'rom-fff00000.bin').read_bytes()
print('zip->bin sha256', hashlib.sha256(a).hexdigest())
print('downLoad.bin (vx-small) %d bytes sha256 %s' % (len(small), hashlib.sha256(small).hexdigest()))
print('main image (vx-main.raw) %d bytes sha256 %s' % (len(main), hashlib.sha256(main).hexdigest()))
print('MiniOS ROM fff00000 %d bytes sha256 %s' % (len(rom), hashlib.sha256(rom).hexdigest()))
pats = [
    b'downLdr:<SumCheckForOuter>check sum is OK. sum(0x%x - 0x%x)',
    b'downLdr:<SumCheckForOuter>check sum(0x%x - 0x%x) is ERROR',
    b'downLdr:downLdrSumCheckForOuter failed.(%d)',
    b'downLdr:<ReadPart>VersionCheck Disabled',
    b'downLdr:<DataCheck>productId no check mode',
    b'downLdr:<DataCheck>product id miss match',
    b'downLdr:force download mode',
    b'downFunc:ess flash do not write & verify mode',
    b'USBMC0/:0/dwld/', b'/ide0p/dwld/remote.bin', b'downLdr:getting download file from parallel port',
    b'downLdr:getting download file from usb memory', b'downLdr:<ReadPart>open bin file[%s]',
    b'downFunc:<EssWrite>now rom image1 update', b'downFunc:ess flash verify now', b'downFunc:sdcard write now',
    b'downFunc:csum = %08X', b'@PJL USTATUS DEVICE', b'download mode check skip', b'Prohibition flag',
    b'CCI_HASH_SHA256_native', b'CCI_PUBLICKEY_RSA_native', b'ccip_rsa_verify', b'cciPKIVerifyMessage',
    b'signature', b'Signature', b'SIGNATURE', b'rsa_verify', b'RSA_verify', b'SHA256', b'sha256',
    b'Manual Upgrade', b'Install Software', b'machine_check', b'WIND version 2.9', b'VxWorks 6.3', b'PPC440',
    b'downLdr:', b'downFunc:',
]
for p in pats:
    row = []
    for name, blob in (('small', small), ('main', main), ('rom', rom)):
        offs = [m.start() for m in re.finditer(re.escape(p), blob)]
        row.append('%s:%d@%s' % (name, len(offs), ','.join('%#x' % o for o in offs[:3])))
    print('%-64s %s' % (p.decode()[:64], '  '.join(row)))
# signature-ish strings that sit near downLdr/downFunc strings inside small/main (same string pool)
for name, blob in (('small', small), ('main', main)):
    dl = sorted((m.start(), m.group()) for m in re.finditer(rb'down(?:Ldr|Func)[:\x00][\x20-\x7e]{0,80}', blob))
    print(name, 'downLdr/downFunc strings:', len(dl), 'span %#x..%#x' % (dl[0][0], dl[-1][0]) if dl else '')
    sig = [m.group() for m in re.finditer(rb'[\x20-\x7e]{0,60}(?:[Ss]ignature|SIGNATURE|rsa_verify|RSA_verify|PKIVerify)[\x20-\x7e]{0,60}', blob)]
    print(name, 'crypto-ish strings:', len(sig))
    for s_ in sig[:14]:
        print('   ', s_[:120])
    print(name, 'downLdr/downFunc strings mentioning sign/sha/rsa/key:',
          [s_ for _, s_ in dl if re.search(rb'(?i)sign|sha|rsa|key|pki|cert|digest|hmac|md5', s_)])
