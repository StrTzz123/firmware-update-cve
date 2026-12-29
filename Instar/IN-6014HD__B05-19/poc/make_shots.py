#!/usr/bin/env python3
"""Render image/*.png of the B05-19 report from the real IN-6014HD binaries and the archived run logs.

usage: <iotverify python> -I make_shots.py <report_dir> <ipc_server ELF> <upgrade ELF> <shot.py> [<listing.out>]
  ipc_server = inner ELF of update.pkg (mnt/mtd/ipc/ipc_server -> zip -> ipc_server)
  upgrade    = mnt/mtd/ipc/upgrade (installer)
Every listing is disassembled (capstone) from the binaries or read from emulation_evidence/agent_poc/*.log.
The `; ...` comments after an instruction are annotations (literal-pool values, PLT names from readelf).
"""
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

import capstone

rep, ipc_path, upg_path, shot_py = [Path(x) for x in sys.argv[1:5]]
img, specs = rep / "image", rep / "_work" / "shot_specs"
img.mkdir(exist_ok=True)
specs.mkdir(parents=True, exist_ok=True)
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)


class Elf:
    def __init__(self, path):
        self.d = open(path, "rb").read()
        d = self.d
        phoff = struct.unpack_from("<I", d, 0x1c)[0]
        n = struct.unpack_from("<H", d, 0x2c)[0]
        self.loads = []
        for i in range(n):
            typ, off, va, pa, fsz = struct.unpack_from("<IIIII", d, phoff + i * 32)
            if typ == 1:
                self.loads.append((va, off, fsz))
        self.plt = {}
        for line in subprocess.run(["readelf", "--dyn-syms", str(path)], capture_output=True, text=True).stdout.splitlines():
            f = line.split()
            if len(f) >= 8 and f[6] == "UND" and f[1] != "00000000":
                self.plt[int(f[1], 16)] = f[7].split("@")[0]
        self.ins = {}
        for va, off, fsz in self.loads:                   # decode every word on its own (no stop at data)
            if va < 0x10000:
                for o in range(0, fsz - 3, 4):
                    for x in md.disasm(d[off + o:off + o + 4], va + o):
                        self.ins[x.address] = x
        self.anno = {}

    def v2o(self, v):
        for va, off, fsz in self.loads:
            if va <= v < va + fsz:
                return off + (v - va)

    def u32(self, v):
        return struct.unpack_from("<I", self.d, self.v2o(v))[0]

    def cstr(self, v):
        o = self.v2o(v)
        if o is None:
            return None
        s = self.d[o:o + 100].split(b"\0")[0]
        return s.decode("latin-1") if s and all(9 <= b < 127 for b in s) else None

    def lit(self, a):
        """literal-pool address of `ldr rX, [pc, #imm]` at address a"""
        x = self.ins[a]
        return ((a + 8) & ~3) + int(x.op_str.split("[pc, #")[1].rstrip("]"), 0)

    def line(self, a, note=""):
        x = self.ins.get(a)
        if x is None:
            return None
        ex = ""
        if x.mnemonic == "ldr" and "[pc, #" in x.op_str:
            t = self.lit(a)
            w = self.u32(t)
            s = self.cstr(w)
            ex = "  ; [%x] = %s" % (t, '"%s"' % s.replace("\n", "\\n") if s else "0x%x" % w)
        if x.mnemonic == "bl":
            t = int(x.op_str[1:], 16)
            if t in self.plt:
                ex += "  ; %s@plt" % self.plt[t]
        if ex == "" and self.anno.get(a):
            ex = "  ; %s" % self.anno[a]
        if note:
            ex += "  ; " + note
        return "%08x  %-8s %-7s %s%s" % (a, x.bytes.hex(), x.mnemonic, x.op_str, ex)

    def range(self, lo, hi, notes=None):
        return [self.line(a, (notes or {}).get(a, "")) for a in range(lo, hi, 4) if a in self.ins]

    def got_anno(self):
        """installer `upgrade`: strings are addressed as GOT + offset (`ldr rX,[pc,..]` ; `add rY, r4, rX`)"""
        ins = sorted(self.ins)
        got = None
        for a in ins:
            x = self.ins[a]
            if x.mnemonic == "add" and x.op_str.endswith(", pc, r4"):
                for b in range(a - 4, a - 0x20, -4):
                    y = self.ins.get(b)
                    if y is not None and y.mnemonic == "ldr" and y.op_str.startswith("r4, [pc, #"):
                        got = (a + 8) + self.u32(self.lit(b))
                        break
                break
        if got is None:
            return
        self.got = got
        for a in ins:
            x = self.ins[a]
            m = re.match(r"^(\w+), r4, (\w+)$", x.op_str) if x.mnemonic == "add" else None
            if not m:
                continue
            src = m.group(2)
            for b in range(a - 4, a - 0x24, -4):
                y = self.ins.get(b)
                if y is None:
                    break
                dst = y.op_str.split(",")[0]
                if y.mnemonic == "ldr" and y.op_str.startswith(src + ", [pc, #"):
                    w = self.u32(self.lit(b))
                    v = (got + struct.unpack("<i", struct.pack("<I", w))[0]) & 0xffffffff
                    s = self.cstr(v)
                    self.anno[a] = '= 0x%x "%s"' % (v, s.replace("\n", "\\n")) if s else "= 0x%x" % v
                    break
                if dst == src:
                    break

    def xref_str(self, s):
        """addresses of instructions that load the address of string s (literal pool, pc-relative or GOT-relative)"""
        off = self.d.find(s.encode())
        assert off >= 0, s
        va = [base + off - o for base, o, fsz in self.loads if o <= off < o + fsz][0]
        hits = []
        for base, o, fsz in self.loads:
            for p in range(o, o + fsz - 3, 4):
                if struct.unpack_from("<I", self.d, p)[0] == va:
                    lit = base + p - o
                    for a, x in self.ins.items():
                        if x.mnemonic == "ldr" and "[pc, #" in x.op_str and self.lit(a) == lit:
                            hits.append(a)
        for a, t in self.anno.items():
            if ('"%s"' % s) in t:
                hits.append(a)
        return sorted(set(hits))


def render(name, title, lines, pats=None, boxed=None):
    """lines: listing; pats: regexes - every line matching one is boxed in red (or `boxed`: bool per line)"""
    lines = [l.rstrip() for l in lines]
    assert max(len(l) for l in lines) <= 140, max(lines, key=len)
    hl = [i for i, b in enumerate(boxed, 1) if b] if boxed is not None else \
        [i for i, l in enumerate(lines, 1) if any(re.search(p, l) for p in pats)]
    assert hl, name
    spec = specs / (name.replace(".png", ".json"))
    out = img / name
    spec.write_text(json.dumps({"output": str(out.resolve()), "lang": "text", "start_line": 1, "hl_lines": hl,
                                "title": title, "code": "\n".join(lines) + "\n"}, indent=1))
    r = subprocess.run([sys.executable, str(shot_py), str(spec)], capture_output=True, text=True)
    m = re.search(r"WROTE.*", r.stdout + r.stderr)
    print("%-16s %3d lines, %2d boxed  %s" % (name, len(lines), len(hl), m.group(0) if m else (r.stdout + r.stderr)[-300:]))
    if out.with_suffix(".html").exists():
        out.with_suffix(".html").unlink()


ipc, upg = Elf(ipc_path), Elf(upg_path)
upg.got_anno()
if len(sys.argv) > 5:                                   # plain listing for manual review
    Path(sys.argv[5]).write_text("\n".join(upg.range(0x86a0, 0x8890)) + "\n")
sha_ipc = subprocess.run(["sha256sum", str(ipc_path)], capture_output=True, text=True).stdout.split()[0]
sha_upg = subprocess.run(["sha256sum", str(upg_path)], capture_output=True, text=True).stdout.split()[0]

# ---- 1. the token check --------------------------------------------------------------------------
L = ["; ---- /mnt/mtd/ipc/tmpfs/ipc_server (ELF32 LSB ARM EABI5, FA626TE / ARMv5TE, sha256 %s...)" % sha_ipc[:16],
     "; ---- verify(int expected_type /*r0*/, unsigned char *tail128 /*r1*/) @ 0x29cfc - the only check of an uploaded package"]
L += ipc.range(0x29cfc, 0x29dac)
L.append("literal pool:")
L.append("00029db0  68785646  .word 0x46567868".ljust(48) + "; the whole secret: a fixed magic")
render("1.png", "ipc_server (IN-6014HD FW 3.1.2.69) verify@0x29cfc - token check = base64 length + 2 constants, no crypto", L,
       [r"bl\s+#0xd164", r"cmp\s+r0, #0x30", r"cmp\s+r2, r5", r"0x46567868", r"cmp\s+r1, r3", r"verify vendor\(%s\)"])

# ---- 2. the upload handler -----------------------------------------------------------------------
L = ["; ---- /mnt/mtd/ipc/tmpfs/ipc_server, upgrade.cgi handler (starts 0x2a1ec), firmware type 0x1002"]
a = ipc.xref_str("/mnt/mtd/ipc/tmpfs/upgrade.zip")[0]
L += ipc.range(a, a + 0x14) + ["        ..."]
L += ipc.range(0x2a5c0, 0x2a5e4, {0x2a5d0: "total - 0x82  (closing boundary + the 128-byte token)"})
L += ipc.range(0x2a5ec, 0x2a65c, {0x2a614: "last 128 bytes -> token", 0x2a650: "verify(type, token)",
                                   0x2a658: '-> puts("upload: verify failed!") [0x8b550], HTTP 400'})
L.append('; next: puts("upload: file end.") ; type 0x1002 -> memcpy(reply, "upgrade succeed.", 17) -> pthread_create(0x2962c)')
L.append("; ---- the same handler, start: only an authenticated session may upload")
L += ipc.range(0x2a27c, 0x2a288, {0x2a280: "session state must be 15 (logged in)"})
render("2.png", "ipc_server upload handler 0x2a1ec - payload minus 128 bytes -> upgrade.zip, last 128 bytes -> verify@0x29cfc", L,
       [r'"\/mnt\/mtd\/ipc\/tmpfs\/upgrade\.zip"', r"sub\s+r1, r1, #0x82", r"bl\s+#0xb150", r"mov\s+r2, #0x80",
        r"bl\s+#0xafdc", r"bl\s+#0x29cfc", r"bne\s+#0x2a990", r"cmp\s+r3, #0xf"])

# ---- 3. worker thread + installer ----------------------------------------------------------------
L = ["; ---- ipc_server worker thread 0x2962c (started after verify() returned 0)"]
L += ipc.range(0x29670, 0x2968c) + ipc.range(0x296c4, 0x296d4)
L.append("; ---- /mnt/mtd/ipc/upgrade, main @ 0x86a0 (installer, 4888 bytes, sha256 %s...; imports libc + libpthread only)" % sha_upg[:16])
a = upg.xref_str("/mnt/mtd/ipc/tmpfs/upgrade.zip")[0]
L += upg.range(a, a + 0x14) + ["        ..."]
a = upg.xref_str("unzip -o %s -d %s")[0]
L += upg.range(a - 0xc, a + 0x28) + ["        ..."]
a = upg.xref_str("chmod -R a+x /mnt/mtd/ipc/*")[0]
L += upg.range(a - 0x14, a + 0x28)
render("3.png", "ipc_server worker 0x2962c -> system(tmpfs/upgrade); installer upgrade: unzip -o <zip> -d / ; chmod -R a+x", L,
       [r'"cp -f %s %s"', r"bl\s+#0xacdc", r'tmpfs/upgrade\.zip"', r'"unzip -o %s -d %s"', r'= "/"', r"bl\s+#0x85dc",
        r"bl\s+#0x8564", r'"chmod -R a\+x'])


def grep(path, pat):
    return [l.rstrip() for l in open(path, encoding="latin-1") if re.search(pat, l)]


ev = rep / "emulation_evidence" / "agent_poc"
# ---- 4. HTTP transcript of run web5 ----------------------------------------------------------------
res = json.load(open(ev / "web5" / "results.json"))
L = ["; ---- emulation_evidence/agent_poc/web5/probes.txt (run web5: %d s, %d probes)" % (res["elapsed_s"], len(res["probes"])),
     "; ---- qemu-system-arm 10.2.1 -M virt -cpu cortex-a15 (TCG), vendor ipc_server on guest 192.168.0.158:80,"
     " host 127.0.0.1:%d" % res["host_port"]]
skip = False
for l in grep(ev / "web5" / "probes.txt", r"^(\$ curl|HTTP/1\.1|upgrade succeed|\[Succeed\]|^Error 400)"):
    if l.startswith("$ curl"):                       # drop the update.html probe (not part of the PoC)
        skip = "update.html" in l
    if not skip:
        L.append(l)
render("4_emulation.png", "QEMU full-system run web5 - HTTP probes against the emulated IN-6014HD (upgrade.cgi): forged .pkg accepted", L,
       [r"HTTP/1\.1 (400|401)", r"upgrade succeed", r"\[Succeed\]", r"\$ curl .*-u admin:instar -F"])

# ---- 5. guest side: vendor log, installer result, trust anchor, component-level run -------------------
L, B = [], []


def add(lines, pat):
    """append lines; box those matching pat"""
    for l in lines:
        L.append(l.rstrip())
        B.append(bool(re.search(pat, l.rstrip())))


def hdr(text):
    L.append(text)
    B.append(False)


c2 = [l.rstrip() for l in open(ev / "web5" / "console.log", encoding="latin-1")]
i0 = c2.index("[lab] before: auto-update trust anchor and client configuration")
i1 = next(i for i, l in enumerate(c2) if l.startswith("[lab] vendor ipc_server (lab-hook"))
i2 = next(i for i, l in enumerate(c2) if l.startswith("Archive:"))
i3 = c2.index("[lab] poc done")
hdr("; ---- emulation_evidence/agent_poc/web5/console.log (serial console, CR removed): vendor ipc_server log")
add([l for l in c2 if re.search(r"^upload: (filename|writelen|verify)|^upgrade: ", l)],
    r"verify flag\(0x46567869\)|verify vendor\(PWN\)|^upgrade: ")
hdr("; ---- [lab] lines come from the guest script; trust anchor of the auto-update client BEFORE the upload")
add([l for l in c2[i0:i1] if not re.search(r"^user |^MIIG", l)], r"never")
hdr("; ---- guest state 60 s after the upload (output of the vendor installer /mnt/mtd/ipc/upgrade)")
add([l for l in c2[i2:i3] if re.search(r"^  inflating|^root:|^lab-backdoor:|^[0-9a-f]{64}  (cert|update)/|^host_address|^pass = "
                                       r"|^LAB-ATTACKER|\[lab\] (after|/etc/passwd)", l)],
    r"inflating: (etc/passwd|mnt/mtd/ipc/(lab-backdoor|cert|update))|^root:labpwn|lab-backdoor: running|^[0-9a-f]{64}|^host_address|^LAB-ATTACKER")
hdr("; ---- emulation_evidence/agent_poc/poc2/console.log: component-level run (no network), verify() called through an entry stub")
add([l for l in open(ev / "poc2" / "console.log", encoding="latin-1") if re.search(r"^upload: verify|ipc_server\.vfy\.\w+ -> exit=", l)],
    r"vfy\.\w+ -> exit=")
assert len(L) == len(B), (len(L), len(B))
render("5_emulation.png", "QEMU runs web5 / poc2 - vendor log, installer output, replaced trust anchor, direct verify() results", L, boxed=B)
