#!/usr/bin/env python3
"""Static re-verification of the B08-04 evidence inside the extracted rootfs (read-only).

Usage: python3 -I static_evidence.py <rootfs_dir>

Prints, with real virtual addresses:
  * the upgrade-related shell command strings embedded in bin/Mercury.snos (.rodata)
  * the addresses of the upgrade/restore handler symbols in .dynsym
  * the option dispatch of bin/CreateImage main() (jump table) and the call made by
    the '-d' handler (check_file_crc32 at 0x401504 unless '-s' was given)
  * the lines of the vendor scripts that are quoted in the report
"""
import os
import re
import struct
import sys


def load_segments(path):
    b = open(path, 'rb').read()
    phoff = struct.unpack('>I', b[28:32])[0]
    phentsize, phnum = struct.unpack('>HH', b[42:46])
    segs = []
    for i in range(phnum):
        p = b[phoff + i * phentsize: phoff + (i + 1) * phentsize]
        p_type, p_offset, p_vaddr, _, p_filesz = struct.unpack('>IIIII', p[:20])
        if p_type == 1:
            segs.append((p_vaddr, p_offset, p_filesz))
    return b, segs


def v2o(segs, va):
    for v, o, sz in segs:
        if v <= va < v + sz:
            return va - v + o
    raise ValueError('va 0x%x not mapped' % va)


def cstr(b, off, maxlen=400):
    end = b.find(b'\0', off, off + maxlen)
    return b[off:end if end >= 0 else off + maxlen].decode('latin1')


def main():
    rf = sys.argv[1]
    b, segs = load_segments(os.path.join(rf, 'bin', 'Mercury.snos'))

    print('== bin/Mercury.snos: upgrade command strings (.rodata, virtual addresses) ==')
    for va in (0x026297fc, 0x026299d8, 0x02629f2c, 0x02629f80, 0x02629fec, 0x0262a034):
        off = v2o(segs, va)
        s = cstr(b, off)
        # locate the start of the surrounding NUL-terminated string
        start = b.rfind(b'\0', 0, off) + 1
        full = cstr(b, start)
        base = segs[0][0]
        print('0x%08x: %r' % (va, s))
        print('           string start 0x%08x: %r' % (start + base, full))

    print()
    print('== bin/Mercury.snos: byte search for key fragments (all occurrences) ==')
    for frag in (b'CreateImage', b'iss_imagecheck.sh', b'passwd_j', b'BKS-RTL93xx',
                 b'restore success', b'/tmp/upgrade'):
        hits, i = [], 0
        while True:
            i = b.find(frag, i)
            if i < 0 or len(hits) >= 40:
                break
            hits.append(i)
            i += 1
        base = segs[0][0]
        print('%-18s %d hits (first 12, as vaddr): %s' % (
            frag.decode(), len(hits), ' '.join('0x%x' % (h + base) for h in hits[:12])))

    # .dynsym / .dynstr from section headers
    shoff = struct.unpack('>I', b[32:36])[0]
    shentsize, shnum, shstrndx = struct.unpack('>HHH', b[46:52])
    secs = []
    for i in range(shnum):
        s = b[shoff + i * shentsize: shoff + (i + 1) * shentsize]
        name, typ, flags, addr, off, size = struct.unpack('>IIIIII', s[:24])
        secs.append((name, typ, flags, addr, off, size))
    strtab_off = secs[shstrndx][4]
    byname = {}
    for s in secs:
        nm = cstr(b, strtab_off + s[0], 64)
        byname[nm] = s
    dsym, dstr = byname['.dynsym'], byname['.dynstr']
    syms = []
    for k in range(dsym[5] // 16):
        st_name, st_value, st_size, st_info = struct.unpack('>IIIB', b[dsym[4] + 16 * k: dsym[4] + 16 * k + 13])
        if st_name and (st_info & 0xf) == 2:  # STT_FUNC
            syms.append((st_value, st_size, cstr(b, dstr[4] + st_name, 128)))
    syms.sort()
    print()
    print('== bin/Mercury.snos: .dynsym FUNC symbols of interest (address size name) ==')
    want = ('HttpHandleUpgradeFromMSR', 'SN_RESTful_System_Firmware_Post', 'SN_RESTful_FW_Uprade_Process',
            'SN_RESTful_System_Config_Restore_Post', 'SN_RESTful_FW_Upgrade_TaskMain',
            'SNUpgradeFileCheck', 'SNUpgradeFile', 'SNUpgradeFileCheckInBackground',
            'SNUpgradeFileInBackground', 'SN_Upgrade_IMAGE_TO_FLASH', 'IssFirmwareUpgrade',
            'CliIssCopyToStartupFile', 'snfacDebugFWMode', 'sn_cli_fac_fw_cmd', 'SnMagicNumberStrGet',
            'execmd_return')
    for v, sz, nm in syms:
        if nm in want:
            print('0x%08x %6d %s' % (v, sz, nm))

    # CreateImage
    cb = open(os.path.join(rf, 'bin', 'CreateImage'), 'rb').read()
    print()
    print('== bin/CreateImage: main() getopt jump table (0x40445c, index = option char - 0x3f) ==')
    tbl = 0x40445c - 0x400000
    for ch in 'abcdefghimnortuv':
        t = struct.unpack('>I', cb[tbl + 4 * (ord(ch) - 0x3f): tbl + 4 * (ord(ch) - 0x3f) + 4])[0]
        print("  -%s -> handler 0x%06x" % (ch, t))
    # .symtab of CreateImage for handler names
    csymtab, cstrtab = byname.get('.symtab'), None
    shoff2 = struct.unpack('>I', cb[32:36])[0]
    shentsize2, shnum2, shstrndx2 = struct.unpack('>HHH', cb[46:52])
    secs2 = []
    for i in range(shnum2):
        s = cb[shoff2 + i * shentsize2: shoff2 + (i + 1) * shentsize2]
        name, typ, flags, addr, off, size = struct.unpack('>IIIIII', s[:24])
        secs2.append((name, typ, flags, addr, off, size))
    st2 = secs2[shstrndx2][4]
    nm2 = {}
    for s in secs2:
        nm2[cstr(cb, st2 + s[0], 64)] = s
    funcs = []
    for k in range(nm2['.symtab'][5] // 16):
        st_name, st_value, st_size, st_info = struct.unpack(
            '>IIIB', cb[nm2['.symtab'][4] + 16 * k: nm2['.symtab'][4] + 16 * k + 13])
        if st_value and (st_info & 0xf) == 2:
            st_size = struct.unpack('>I', cb[nm2['.symtab'][4] + 16 * k + 8: nm2['.symtab'][4] + 16 * k + 12])[0]
            funcs.append((st_value, st_size, cstr(cb, nm2['.strtab'][4] + st_name, 64)))
    funcs.sort()

    def fsym(a):
        for v, sz, n in funcs:
            if v == a:
                return n, sz
        return None, 0

    # scan the -d handler (0x4014c8 .. 0x401570) for jal targets
    print()
    print("== bin/CreateImage: 'jal' targets inside main()'s -d handler (0x4014c8-0x401570) ==")
    for va in range(0x4014c8, 0x401570, 4):
        w = struct.unpack('>I', cb[va - 0x400000: va - 0x400000 + 4])[0]
        if (w >> 26) == 3:
            tgt = ((va + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
            print('  0x%06x: jal 0x%06x %s' % (va, tgt, fsym(tgt)[0] or '(PLT/libc)'))
    print()
    print("== bin/CreateImage: is decapsulate/exportinfo/main's -d handler calling check_file_crc32? ==")
    for fn in ('decapsulate', 'exportinfo', 'check_magic_number', 'check_file_crc32',
               'check_file_crc32_uboot', 'update_file_crc32'):
        v = [a for a, sz, n in funcs if n == fn][0]
        size = fsym(v)[1]
        calls = []
        for va in range(v, v + size, 4):
            w = struct.unpack('>I', cb[va - 0x400000: va - 0x400000 + 4])[0]
            if (w >> 26) == 3:
                tgt = ((va + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)
                nm = fsym(tgt)[0]
                if nm:
                    calls.append('%s@0x%x' % (nm, va))
        print('  %-24s 0x%06x size %4d  internal calls: %s' % (fn, v, size, ', '.join(calls) or '-'))
    # who calls check_file_crc32 / check_magic_number at all?
    print()
    print("== bin/CreateImage: every 'jal' to check_file_crc32 / check_magic_number in the whole .text ==")
    for tgt_name in ('check_file_crc32', 'check_magic_number'):
        t = [a for a, sz, n in funcs if n == tgt_name][0]
        for va in range(0x400ba0, 0x404110, 4):
            w = struct.unpack('>I', cb[va - 0x400000: va - 0x400000 + 4])[0]
            if (w >> 26) == 3 and (((va + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)) == t:
                own = [n for a, sz, n in funcs if a <= va < a + sz and sz]
                print('  0x%06x in %-26s -> %s' % (va, own[0] if own else '?', tgt_name))

    print()
    print('== bin/Mercury.snos: shell command strings around the upgrade code (0x2629700-0x262a700) ==')
    base = segs[0][0]
    lo, hi = v2o(segs, 0x2629700), v2o(segs, 0x262a700)
    for m in re.finditer(rb'[\x20-\x7e]{6,}', b[lo:hi]):
        print('0x%08x  %s' % (lo + m.start() + base, m.group().decode('latin1')))

    print()
    print('== vendor files quoted in the report ==')
    for rel, lo, hi in (('etc/inittab', 1, 5), ('etc/passwd', 1, 3),
                        ('etc/rc', 201, 240), ('etc/fw_env.config', 1, 40)):
        p = os.path.join(rf, rel)
        lines = open(p, 'rb').read().decode('latin1').replace('\r', '').split('\n')
        print('-- %s (%d lines)' % (rel, len(lines)))
        for n in range(lo, min(hi, len(lines)) + 1):
            if lines[n - 1].strip():
                print('%4d  %s' % (n, lines[n - 1].replace('\t', '    ')))


if __name__ == '__main__':
    main()
