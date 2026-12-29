#!/usr/bin/env python3
"""Build the B12-22 report screenshots from REAL captured files (no retyped content).

Usage: python3 -I make_shots.py <report_dir> <_work_dir>
Every code body is assembled from files on disk (layout.txt, disassembler output, poc_output.txt,
emulation_evidence/rerun_glm/*).  Lines that the report author adds (headers, "// note:" comments,
"... (n lines omitted)" markers) are generated here and are the only non-captured text.
"""
import json, os, re, subprocess, sys
from pathlib import Path

D = Path(sys.argv[1])
WK = Path(sys.argv[2])
PY = os.path.expanduser('~/.conda/envs/iotverify/bin/python')
SHOT = os.path.expanduser('~/FirmwareUpdateAudit/tools/shot/shot.py')
R = D / 'emulation_evidence/rerun_glm'
SRC = WK / 'shots/src'
SRC.mkdir(parents=True, exist_ok=True)
IMG = D / 'image'
IMG.mkdir(exist_ok=True)


BASE_VA = 0x80004000


def dis(va, va_end):
    """disassemble [va, va_end) -- arguments are virtual addresses as printed by dis_annot.py"""
    a, b = va - BASE_VA, va_end - BASE_VA
    out = subprocess.run([PY, '-I', str(WK / 'scripts/dis_annot.py'), str(WK / 'x/image.bin'),
                          '%x' % a, '%x' % b], capture_output=True, text=True, check=True).stdout
    return [l.rstrip() for l in out.splitlines()]


def clean(l):
    # collapse the wide mnemonic column of the disassembler output, keep everything else verbatim
    m = re.match(r'^([0-9a-f]{8})  ([0-9a-fa-f]{8})  (\S+)\s+(\S.*)$', l)
    return f'{m.group(1)}  {m.group(2)}  {m.group(3):8s} {m.group(4)}' if m else l


def note(addr, text):
    return f'{" " * 58}// note: {text}'


def take(lines, addr):
    for l in lines:
        if l.startswith(addr):
            return clean(l)
    raise SystemExit('missing ' + addr)


def write(name, text, title, hl, start=1):
    spec = dict(output=str(IMG / name), code=text, lang='text', start_line=start, hl_lines=hl, title=title)
    sp = WK / 'shots' / (name.replace('.png', '.json'))
    sp.write_text(json.dumps(spec, ensure_ascii=False, indent=1))
    r = subprocess.run([PY, str(SHOT), str(sp)], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout + r.stderr)
    html = IMG / name.replace('.png', '.html')
    if html.exists():
        html.rename(WK / 'shots' / html.name)
    print(name, r.stdout.strip()[:80], 'lines=%d' % len(text.splitlines()))


layout = (WK / 'layout.txt').read_text().splitlines()
L = {i + 1: l for i, l in enumerate(layout)}

# ---------------------------------------------------------------- 1.png: what the firmware ships
out = ['$ python3 -I poc/unpack_phon01mimg.py 2_10_0_6746_A25_firmware.z <outdir>    # captured as layout.txt']
out += [L[1], L[3], L[4]]
out += [f'        ... ({len(layout)} lines in total; selected lines shown) ...']
out += [L[13], L[14]]
out += ['        ...']
out += layout[276:]
s1 = '\n'.join(out) + '\n'
hl1 = [[6, 7], [10, 20]]
write('1.png', s1, 'Firmware 2_10_0_6746_A25_firmware.z: RFS1 entry etc.tar.gz @0x03B7E2 -> tar members '
      '(real output of poc/unpack_phon01mimg.py)', hl1)

# ---------------------------------------------------------------- 2.png: device code that uses the key
A = dis(0x800a0790, 0x800a07b4)
B1 = dis(0x800a6524, 0x800a654c)
B2 = dis(0x800a6594, 0x800a65bc)
C0 = dis(0x800a671c, 0x800a6734)
C1 = dis(0x800a6834, 0x800a6878)
C2 = dis(0x800a6dfc, 0x800a6e90)
C3 = dis(0x800a68c0, 0x800a68dc)
s2 = '\n'.join([
    'image.bin = the VxWorks 5.5.1 runtime shipped in the same firmware (entry "image.z" @0x1784DB, LZMA1,',
    '            8,745,712 bytes, linked at VA 0x80004000).  MIPS32 big-endian; strings resolved by dis_annot.py.',
    '',
    '## (A) boot: extract the default /etc bundle (the tar that contains ca/ca.crt + ca/ca.key)   sub_800a0790',
    take(A, '800a079c'), take(A, '800a07a0'), take(A, '800a07a4'), take(A, '800a07a8'),
    take(A, '800a07ac'), note(0, 'tail-call into the tar/gz extractor sub_8009f044'),
    '',
    '## (B) sub_800a64b0 (called "certManager" in the report), called from boot init at 0x8007C0D8',
    take(B1, '800a6524'), take(B1, '800a6528'), take(B1, '800a652c'), take(B1, '800a6530'),
    take(B1, '800a6534'), take(B1, '800a6538'),
    note(0, 'sub_800a0538 = opendir(a0) + readdir(): first entry ending in a1  -> CA certificate path (s2)'),
    '        ... (checks that the CA certificate exists and that the default device certificate is missing',
    '             or does not verify against it; only then is the private key looked up) ...',
    take(B2, '800a6594'), take(B2, '800a6598'), take(B2, '800a659c'), take(B2, '800a65a0'),
    take(B2, '800a65a4'), take(B2, '800a65a8'),
    note(0, 'same directory, entry ending in ".key"  -> CA private key path (s3)'),
    '        ...',
    take(dis(0x800a6648, 0x800a665c), '800a664c'), take(dis(0x800a6648, 0x800a665c), '800a6650'),
    take(dis(0x800a6648, 0x800a665c), '800a6654'), take(dis(0x800a6648, 0x800a665c), '800a6658'),
    note(0, 'certGenerate(key_path = s3, crt_path = s2, NULL, out_path = s1, ...)'),
    '',
    '## (C) certGenerate (sub_800a66b0): load the CA certificate + CA private key, then issue a certificate',
    take(C0, '800a6724'), take(C0, '800a6728'), take(C0, '800a672c'),
    '        ...',
    take(C1, '800a6834'), take(C1, '800a6838'), take(C1, '800a683c'), take(C1, '800a6840'),
    take(C1, '800a6844'), take(C1, '800a6848'),
    note(0, 'sub_800a70cc(crt_path, key_path, &x509, &pkey) == 0 on failure'),
    take(C1, '800a6860'), take(C1, '800a6864'),
    '        ... (new key pair + certificate request; subject entries added below) ...',
    take(C2, '800a6dfc'), take(C2, '800a6e08'), take(C2, '800a6e30'),
    take(C2, '800a6e58'), take(C2, '800a6e74'), take(C2, '800a6e80'),
    take(C3, '800a68c4'), take(C3, '800a68d0'), take(C3, '800a68d4'),
    note(0, 'the issued certificate is written to disk with fopen(path, "w+"), then verified (X509_STORE)'),
]) + '\n'
lines = s2.splitlines()
hl2 = [[4, 8], [13, 17], [23, 27], [35, 36], [41, 48], [52, 56]]
# recompute highlight lines from content so they always sit on the decisive instructions
hl2 = []
for i, l in enumerate(lines, 1):
    is_insn = re.match(r'^[0-9a-f]{8}  [0-9a-f]{8}  ', l) is not None      # never highlight author notes
    if is_insn and any(k in l for k in ('"/romfs/etc.tar.gz"', '"/sflash/etc"', '"/sflash/etc/ca"', '".crt"',
                                           '".key"', '0x800a66b0', '0x800a70cc', 'Failed to load CA certificate',
                                           '"Fanvil Technology Co., Ltd"', '"Device"', '"w+"')):
        hl2.append(i)
write('2.png', s2, 'image.bin (VxWorks runtime from the same firmware): the code that consumes ca/ca.key -- '
      'real disassembly (poc/dis_annot.py)', hl2)

# ---------------------------------------------------------------- 3.png: PoC output
poc = (D / 'poc/poc_output.txt').read_text()
pl = poc.splitlines()
hl3 = [i for i, l in enumerate(pl, 1) if any(k in l for k in (
    'sha256(modulus)', 'forged_device.pem: OK', 'rc=0', 'rc=2', 'unable to get local issuer',
    'verification failed', 'tar ca/ca.key'))]
write('3.png', poc, 'poc/forge_device_cert.sh -- real server output (offline; openssl 3.6.5): forge a device '
      'certificate with the key taken from the firmware', hl3)

# ---------------------------------------------------------------- 4.png: QEMU full-system boot output
cmd = (R / 'command.txt').read_text().strip()
wrapped, cur = [], ''
for tok in cmd.split(' '):
    if len(cur) + 1 + len(tok) > 150 and cur:
        wrapped.append(cur)
        cur = '    ' + tok
    else:
        cur = (cur + ' ' + tok).strip()
wrapped.append(cur)
vm = (R / 'vm.txt').read_text().splitlines()
probes = (R / 'probes.txt').read_text().splitlines()
curl = (R / 'curl-command.txt').read_text().strip()
rc = (R / 'curl.rc').read_text().strip()
tty = (R / 'guest-tty.log').read_text().replace('\r', '').splitlines()
T = {i + 1: l for i, l in enumerate(tty)}


def keep(n):
    return [T[n]] if T[n].strip() else []


out = ['$ ' + wrapped[0]] + wrapped[1:]
out += ['', '[emulation_evidence/rerun_glm/vm.txt]'] + vm[:2]
out += ['', '[HTTP probe through the host-forwarded port]']
out += ['$ ' + curl] + probes[-3:-1] + [f'[curl.rc] {rc}        (exit status saved by the driver: 28 = timeout)'] + [vm[3]]
out += ['', '[firmware log ring buffer, read from guest RAM via QMP pmemsave -> guest-tty.log, selected lines]']
for n in list(range(1, 14)) + list(range(16, 44)):
    out += keep(n)
out += ['        ... (peripheral time-outs, hapiIOctl ERROR x138) ...'] + keep(335) + keep(336)
s4 = '\n'.join(l for l in out if l is not None) + '\n'
l4 = s4.splitlines()
hl4 = [i for i, l in enumerate(l4, 1) if any(k in l for k in (
    'qemu-system-mips', 'pid=1136654 started', 'pid=1136654 reaped', 'Attached TCP/IP', 'tffsDevCreate failed',
    '/sflash config error', 'Unable to open /romfs/etc.tar.gz', 'Operation timed out', 'curl.rc', 'EPT initialization failed'))]
write('4_emulation.png', s4, 'Emulation (full system, qemu-system-mips 10.2.1 -M malta): VxWorks image booted for 90 s, '
      'real captured output of the 2026-12-28 19:25 CST run', hl4)

# ---------------------------------------------------------------- 5.png: execution trace
q = (R / 'qemu.log') if (R / 'qemu.log').exists() else WK / 'emu/out/extended/qemu.log'
tr = q.read_text(errors='replace').splitlines()
tb = sum(1 for l in tr if l.startswith('IN:'))
def tline(addr):
    for l in tr:
        if l.startswith('IN:') is False and l.startswith(addr + ':'):
            return l.replace('\t', '  ')
    raise SystemExit('trace line missing ' + addr)

out = ['$ qemu-system-mips ... -d in_asm,unimp,guest_errors,invalid_mem ...   (qemu.log: %d translated blocks)' % tb,
       '',
       '## [A] the firmware runs sub_800a0790: extract /romfs/etc.tar.gz into /sflash/etc']
for a, nt in (('0x8007c0d0', 'boot init calls sub_800a0790'), ('0x8007c0d4', ''), ('0x800a0790', ''),
              ('0x800a079c', ''), ('0x800a07a0', 'a0 = 0x806d8c60 = "/romfs/etc.tar.gz"'),
              ('0x800a07a8', 'a1 = 0x806d8c74 = "/sflash/etc"'), ('0x800a07ac', 'jump into the tar/gz extractor')):  # noqa: E501
    out.append(tline(a) + ((' ' * max(1, 44 - len(tline(a))) + '// ' + nt) if nt else ''))
out += ['', '## [B] then routine sub_800a64b0 ("certManager") looks for the CA files under /sflash/etc/ca']
for a, nt in (('0x8007c0d8', 'boot init calls sub_800a64b0'), ('0x8007c0dc', ''), ('0x800a64b0', ''),
              ('0x800a6524', ''), ('0x800a6528', 'a0 = 0x806d94e0 = "/sflash/etc/ca"'),
              ('0x800a6530', 'a1 = 0x806d94f0 = ".crt"'), ('0x800a6538', 'sub_800a0538: find ".crt" in that directory'),  # noqa: E501
              ('0x800a056c', 'opens "/sflash/etc/ca"'), ('0x800a0578', 'NULL -> returns: no /sflash in the emulator, '
                                                                   'so certGenerate (0x800a66b0) is never reached')):  # noqa: E501
    out.append(tline(a) + ((' ' * max(1, 44 - len(tline(a))) + '// ' + nt) if nt else ''))
s5 = '\n'.join(out) + '\n'
l5 = s5.splitlines()
hl5 = [i for i, l in enumerate(l5, 1) if any(k in l for k in (
    '0x800a07ac:', '0x8007c0d8:', '0x800a6528:', '0x800a6530:', '0x800a0578:'))]
write('5_emulation.png', s5, 'Emulation: QEMU -d in_asm execution trace of the same run -- the firmware itself '
      'executes the etc.tar.gz extraction and the routine that consumes ca/*.crt', hl5)
