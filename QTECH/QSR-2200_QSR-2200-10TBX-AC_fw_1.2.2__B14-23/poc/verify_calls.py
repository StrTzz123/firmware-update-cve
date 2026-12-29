#!/usr/bin/env python3
"""Static cross-check for B14-23: what does the updater code of `qdman` actually call?

`/qtech/qdman` is a stripped Go (aarch64) binary, but it still carries `.gopclntab`, i.e. the
address/size/name of every function. This script
  1. rebuilds the function table from .gopclntab (entry offsets are relative to runtime.text;
     in this PIE the header's textStart field is 0, so the base is found by checking where
     direct BL/B targets land),
  2. disassembles every function of the firmware-update package `qdman/components/fs` with capstone,
  3. follows direct BL / tail-call B edges through *qdman-internal* code (transitive closure) and
  4. lists the external (Go standard library / 3rd party) functions that closure calls,
     with a focus on cryptographic primitives.
Limitation: indirect calls (interface methods, goroutine entry functions) are not followed.

usage: ~/.conda/envs/iotverify/bin/python -I verify_calls.py <qdman>
"""
import bisect
import struct
import sys
from pathlib import Path

import capstone
from capstone import CS_ARCH_ARM64, CS_MODE_ARM

INTERESTING = ('VerifyPKCS1v15', 'VerifyPSS', 'ecdsa.Verify', 'ed25519.Verify', 'VerifyASN1',
               'Certificate).Verify', 'CheckSignature', 'hmac.', 'sha256.', 'sha1.', 'sha512.',
               'md5.', 'crc32.', 'rsa.', 'ecdsa.', 'ed25519.', 'x509.', 'os/exec.', 'unarr',
               'archive/', 'crypto/', 'encoding/pem', 'encoding/asn1')
PUBLIC_KEY_VERIFY = ('crypto/rsa.VerifyPKCS1v15', 'crypto/rsa.VerifyPSS', 'crypto/ecdsa.VerifyASN1',
                     'crypto/ecdsa.Verify(', 'crypto/ed25519.Verify', 'crypto/x509.(*Certificate).Verify',
                     'crypto/x509.(*Certificate).CheckSignature')
UPDATER_PREFIX = 'qdman/components/fs'
INTERNAL_PREFIX = 'qdman/'


def load(path):
    b = Path(path).read_bytes()
    assert b[:4] == b'\x7fELF' and b[4] == 2 and b[5] == 1
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', b, 0x3A)
    secs = []
    for i in range(shnum):
        o = shoff + i * shentsize
        name, typ, flags, addr, off, size = struct.unpack_from('<IIQQQQ', b, o)
        secs.append((name, typ, flags, addr, off, size))
    stro = secs[shstrndx][4]

    def cstr(off):
        return b[off:b.index(b'\0', off)].decode()
    named = {cstr(stro + s[0]): s for s in secs}
    return b, named


def functions(b, named):
    _, _, _, addr, off, size = named['.gopclntab']
    tab = b[off:off + size]
    magic = struct.unpack_from('<I', tab, 0)[0]
    assert magic in (0xFFFFFFF1, 0xFFFFFFF0), hex(magic)
    nfunc, nfiles, text_start, funcname_off, cu_off, filetab_off, pctab_off, pcln_off = struct.unpack_from(
        '<8Q', tab, 8)
    entries = []
    for i in range(nfunc + 1):
        entry_off, func_off = struct.unpack_from('<II', tab, pcln_off + i * 8)
        entries.append((entry_off, func_off))
    names = []
    for i in range(nfunc):
        name_off = struct.unpack_from('<i', tab, pcln_off + entries[i][1] + 4)[0]
        p = funcname_off + name_off
        names.append(tab[p:tab.index(b'\0', p)].decode())
    return [(entries[i][0], entries[i + 1][0], names[i]) for i in range(nfunc)], text_start


def find_base(b, named, md, funcs):
    """Return (runtime.text vaddr - .text vaddr)."""
    _, _, _, addr, off, size = named['.text']
    starts = set(f[0] for f in funcs)
    sample = [f for f in funcs if f[2].startswith(UPDATER_PREFIX + '.')][10:30]
    best = (0, None)
    for k in range(0, 129):
        delta = 16 * k
        hit = tot = 0
        for f in sample:
            code = b[off + delta + f[0]:off + delta + f[1]]
            for i, ins in enumerate(md.disasm(code, addr + delta + f[0])):
                if i > 1500:
                    break
                if ins.mnemonic in ('bl', 'b') and ins.op_str.startswith('#0x'):
                    tot += 1
                    if int(ins.op_str[1:], 16) - addr - delta in starts:
                        hit += 1
        if tot and hit > best[0]:
            best = (hit, delta)
    assert best[1] is not None
    return best[1]


def direct_callees(b, named, md, f, delta):
    _, _, _, addr, off, size = named['.text']
    base = addr + delta
    start, end = base + f[0], base + f[1]
    code = b[off + delta + f[0]:off + delta + f[1]]
    out = set()
    for ins in md.disasm(code, start):
        if ins.mnemonic in ('bl', 'b') and ins.op_str.startswith('#0x'):
            tgt = int(ins.op_str[1:], 16)
            if not (start <= tgt < end):
                out.add(tgt)
    return out


def main():
    path = sys.argv[1]
    b, named = load(path)
    funcs, text_start = functions(b, named)
    md = capstone.Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.skipdata = True
    delta = find_base(b, named, md, funcs)
    base = named['.text'][3] + delta
    print('qdman: %d functions in .gopclntab (pclntab textStart field = 0x%x, runtime.text = 0x%x)'
          % (len(funcs), text_start, base))
    vas = [base + f[0] for f in funcs]
    index = {f[2]: f for f in funcs}

    def owner(va):
        i = bisect.bisect_right(vas, va) - 1
        return funcs[i][2] if i >= 0 else None

    fs = [f for f in funcs if f[2].startswith(UPDATER_PREFIX + '.')]
    print('%d functions in package %s' % (len(fs), UPDATER_PREFIX))
    for key in ('splitImage', 'parseMeta', 'checkImage', 'checkBinary', 'checkFileCorruptions',
                'packImage', 'saveBinary', 'prepareImage', 'flashBootloaderIfPresent', 'runSpiflash',
                'flashCopyTargetHandler', 'handleCopy'):
        for f in fs:
            if f[2] == UPDATER_PREFIX + '.' + key:
                print('  0x%x  size %5d  %s' % (base + f[0], f[1] - f[0], f[2]))

    edges = {}
    closure = set(f[2] for f in fs)
    queue = list(closure)
    while queue:
        name = queue.pop()
        resolved = set()
        for t in direct_callees(b, named, md, index[name], delta):
            o = owner(t)
            if o is not None:
                resolved.add(o)
        edges[name] = resolved
        for o in resolved:
            if o.startswith(INTERNAL_PREFIX) and o not in closure:
                closure.add(o)
                queue.append(o)
    internal = sorted(n for n in closure if n.startswith(INTERNAL_PREFIX))
    external = sorted({o for n in closure for o in edges[n] if not o.startswith(INTERNAL_PREFIX)})
    print('\n--- direct callees of the key updater functions (runtime.* helpers omitted)')
    for key in ('splitImage', 'checkBinary', 'parseMeta', 'checkImage', 'checkFileCorruptions',
                'saveBinary', 'packImage', 'prepareImage', 'flashBootloaderIfPresent', 'runSpiflash'):
        callees = sorted(o for o in edges[UPDATER_PREFIX + '.' + key] if not o.startswith('runtime.'))
        print('  %s' % key)
        for c in callees:
            print('      -> %s' % c)
    print('\ntransitive closure over direct calls through qdman-internal code: %d qdman functions '
          '(all in fs: %s)' % (len(internal), all(n.startswith(UPDATER_PREFIX) for n in internal)))
    print('\nexternal functions directly called by the closure: %d' % len(external))
    for e in external:
        print('  ' + e)
    print('\n--- selection: crypto / archive / verification related callees of the closure')
    sel = [e for e in external if any(m in e for m in INTERESTING)]
    print('%d of %d' % (len(sel), len(external)))
    for e in sel:
        print('  ' + e)
    print('\n--- direct callers of MD5 / CRC-32 / hex / equal helpers inside the closure')
    for n in sorted(closure):
        hits = sorted(o for o in edges[n] if o in (
            'crypto/md5.Sum', 'crypto/md5.New', 'crypto/md5.block', 'hash/crc32.ChecksumIEEE',
            'hash/crc32.Update', 'hash/crc32.Checksum', 'hash/crc32.digest.Sum32',
            'encoding/hex.EncodeToString', 'runtime.memequal', 'strings.EqualFold',
            'strings.ToLower', 'bytes.Equal', 'crypto/md5.(*digest).Sum', 'hash.Hash.Sum',
            'encoding/json.Unmarshal', 'encoding/json.(*Decoder).Decode'))
        if hits:
            print('  %-62s -> %s' % (n, ', '.join(hits)))
    verifiers = [f[2] for f in funcs if any(m in f[2] for m in PUBLIC_KEY_VERIFY)]
    print('\npublic-key verification functions present in the binary (TLS/SSH/HTTPS client code): %d'
          % len(verifiers))
    for v in verifiers:
        print('  ' + v)
    hit = sorted(n for n in closure for o in edges[n] if o in verifiers)
    print('closure functions calling one of them directly: %d %s' % (len(hit), hit))
    pkg_crypto = sorted({o.split('.')[0].split('(')[0] for o in external if o.split('.')[0].startswith(
        ('crypto', 'hash', 'encoding', 'archive', 'compress', 'os/exec', 'path'))})
    print('\npackages (external, selected) reached by the closure: %s' % ', '.join(pkg_crypto))


if __name__ == '__main__':
    main()
