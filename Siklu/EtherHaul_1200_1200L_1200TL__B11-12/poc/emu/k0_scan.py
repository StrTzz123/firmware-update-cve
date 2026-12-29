#!/usr/bin/env python3
"""Count instruction forms that touch GPR $26 ($k0) in executable sections of ELF64 BE files."""
import collections, os, struct, sys


def exec_sections(d):
    if len(d) < 64 or d[:4] != b"\x7fELF" or d[4] != 2 or d[5] != 2:
        return []
    e_shoff = struct.unpack(">Q", d[0x28:0x30])[0]
    es, n, _ = struct.unpack(">HHH", d[0x3A:0x40])
    out = []
    for i in range(n):
        s = struct.unpack(">IIQQQQIIQQ", d[e_shoff + i * es: e_shoff + (i + 1) * es])
        if s[1] == 1 and s[2] & 0x4 and s[5]:
            out.append((s[4], s[5]))
    return out


def classify(w):
    op = w >> 26; rs = (w >> 21) & 31; rt = (w >> 16) & 31; funct = w & 0x3f
    if 26 not in (rs, rt):
        return None
    if op == 0 and rs == 26 and rt == 0 and funct in (0x25, 0x21, 0x2d):
        return "sp[%s] rd,k0,zero (in-place replaceable)" % {0x25: "or", 0x21: "addu", 0x2d: "daddu"}[funct]
    if op == 0:
        return "SPECIAL funct=0x%02x rs=%d rt=%d" % (funct, rs, rt)
    if op in (9, 25) and rs == 26:
        return "%s rt,k0,imm" % ("addiu" if op == 9 else "daddiu")
    if rs == 26:
        return "mem op=0x%02x base=k0" % op
    return "other op=0x%02x rt=k0" % op


if __name__ == "__main__":
    root = sys.argv[1]
    forms = collections.Counter(); per = {}; nfiles = 0
    for dp, dn, fn in os.walk(root):
        for n in fn:
            fp = os.path.join(dp, n)
            if os.path.islink(fp) or not os.path.isfile(fp):
                continue
            with open(fp, "rb") as f:
                d = f.read()
            secs = exec_sections(d)
            if not secs:
                continue
            nfiles += 1
            c = collections.Counter()
            for off, size in secs:
                for i in range(off, off + size - 3, 4):
                    k = classify(struct.unpack(">I", d[i:i + 4])[0])
                    if k:
                        c[k] += 1; forms[k] += 1
            if c:
                per[fp.replace(root + "/", "")] = dict(c)
    print("ELF files:", nfiles, "| files touching $26:", len(per), "| total instrs:", sum(forms.values()))
    for k, v in sorted(forms.items(), key=lambda x: -x[1]):
        print("  %-44s %d" % (k, v))
    for k, v in sorted(per.items(), key=lambda x: -sum(x[1].values()))[:30]:
        print("  %-50s %s" % (k, v))
