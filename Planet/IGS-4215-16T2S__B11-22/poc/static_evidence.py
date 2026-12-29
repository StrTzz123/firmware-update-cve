#!/usr/bin/env python3
"""B11-22: render the annotated disassembly of the vendor update chain into poc/evidence/dis_*.txt
(needs capstone, iotverify env: ~/.conda/envs/iotverify/bin/python).

usage: python3 -I static_evidence.py <extracted sqfs dir> <evidence outdir>
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mipsdis  # noqa: E402

FUNCS = [  # (file inside sqfs/, start, end, title)
    ("lib/libfds.so.0.0", 0x5b20, 0x5b28, "the constant the firmware check compares against"),
    ("lib/libsal.so.0.0", 0x2aae4, 0x2aca8, "the only firmware image gate: magic + two CRC32 values"),
    ("lib/libsal.so.0.0", 0x2b304, 0x2b834, "flash writer: MEMGETINFO + MEMERASE + write(), no re-validation"),
    ("bin/handler", 0x407050, 0x407404, "the upgrade job polld spawns"),
    ("home/web/cgi-bin/httpupload.cgi", 0x4076fc, 0x407d50, "firmware upload CGI"),
]


def dis(sqfs, f, start, stop, title):
    _, name, _, lines = mipsdis.dis(os.path.join(sqfs, f), "0x%x" % start, 0x100000, stop)
    out = ["; %s :: %s @ %#x  -- %s" % (f, name, start, title),
           "; MIPS32 big-endian (capstone); 'GOT -> x' resolves the GOT slot, 'a0 = 0x...' the string reference;",
           "; nop, $gp reload and stack save/restore instructions are omitted for brevity", ""]
    n = len(lines)
    for idx, line in enumerate(lines):
        line = re.sub(r"\s+", " ", line).rstrip()
        prologue_epilogue = idx < 12 or idx >= n - 12          # register save/restore only at both ends of the function
        if line.endswith(" nop") or "lw $gp, " in line or "lw $gp, 0x10($sp)" in line \
                or (prologue_epilogue and re.search(r" (sw|lw) \$(s[0-7]|ra|fp), 0x[0-9a-f]+\(\$sp\)$", line)):
            continue
        out.append(line)
    return name, out


def main():
    sqfs, outdir = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    os.makedirs(outdir, exist_ok=True)
    for f, start, stop, title in FUNCS:
        name, lines = dis(sqfs, f, start, stop, title)
        path = os.path.join(outdir, "dis_%s.txt" % name)
        open(path, "w").write("\n".join(lines) + "\n")
        print("%-44s %4d lines" % (os.path.basename(path), len(lines)))


if __name__ == "__main__":
    main()
