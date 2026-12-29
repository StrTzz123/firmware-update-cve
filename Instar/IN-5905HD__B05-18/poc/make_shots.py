#!/usr/bin/env python3
"""Render the report screenshots (image/*.png) from real firmware bytes and the archived emulation logs.

Every line of the disassembly listings is produced by capstone from the extracted vendor binary; the
"; ..." columns are the author's annotations (resolved literals / PLT names).  The emulation images quote
verbatim lines of emulation_evidence/agent_poc/{web7,run4}/ (HTTP transcript and guest serial console).

usage (iotverify conda env, which has capstone):
    make_shots.py <report_dir> <extracted ipc_server ELF> <extracted upgrade ELF> <shot.py> [<firmware web dir>]
"""
import hashlib
import os
import struct
import subprocess
import sys
from pathlib import Path

import capstone

report, ipc_path, upgrade_path, shot = (Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
EV = report / "emulation_evidence" / "agent_poc"
specs = report / "_work" / "shot_specs"
specs.mkdir(parents=True, exist_ok=True)
BASE = 0x8000


def cstr(d, vaddr):
    o = vaddr - BASE
    return d[o:d.index(b"\0", o)].decode("latin-1")


def listing(path, ranges, comments):
    d = open(path, "rb").read()
    phoff = struct.unpack_from("<I", d, 0x1C)[0]
    phentsize, phnum = struct.unpack_from("<HH", d, 0x2A)
    segs = [struct.unpack_from("<IIIIII", d, phoff + i * phentsize) for i in range(phnum)]
    segs = [(p[2], p[1], p[4]) for p in segs if p[0] == 1]

    def off(v):
        for va, o, fs in segs:
            if va <= v < va + fs:
                return o + (v - va)
        raise SystemExit("unmapped %#x" % v)

    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    out = []
    for s, e in ranges:
        for ins in md.disasm(d[off(s):off(s) + (e - s)], s):
            txt = "%08x: %-8s %-26s" % (ins.address, ins.mnemonic, ins.op_str)
            if ins.mnemonic.startswith("ldr") and "[pc, #" in ins.op_str:
                imm = int(ins.op_str.split("[pc, #")[1].rstrip("]"), 0)
                a = ((ins.address + 8) & ~3) + imm
                w = struct.unpack_from("<I", d, off(a))[0]
                lit = "; [%#x]=%#x" % (a, w)
                c = comments.get(ins.address, "")
                txt += lit + ("  " + c if c else "")
            elif ins.address in comments:
                txt += " " * (43 - len(txt) if len(txt) < 43 else 1) + "; " + comments[ins.address]
            out.append(txt.rstrip())
    return out


ipc = open(ipc_path, "rb").read()
up = open(upgrade_path, "rb").read()
images = []

# ---------------------------------------------------------------- 1: the token check
c = {
    0x29CFC: "int verify_token(int type /*r0*/, unsigned char *token128 /*r1*/)",
    0x29D00: "r6 = token = last 128 bytes of the uploaded file",
    0x29D08: "r5 = expected type (0x1002 firmware, 0x1001 config)",
    0x29D1C: "memset(out, 0, 0x400)",
    0x29D20: "token[0:4] = base64 length",
    0x29D24: "token+4 = base64 text",
    0x29D28: "sp = decoded bytes",
    0x29D30: "base64_decode(in, len, out, outsize) @0xd164",
    0x29D34: "must decode to exactly 48 bytes",
    0x29D40: "word0",
    0x29D44: "word0 == expected type",
    0x29D4C: "word1",
    0x29D50: "hard-coded magic 0x46567868",
    0x29D54: "word1 == magic",
    0x29D5C: "vendor text = decoded+8",
    0x29D64: "printf(\"upload: verify vendor(%s) succeed.\\n\", vendor) - only printed",
    0x29D68: "return 0 = ACCEPTED",
    0x29D78: "printf(\"upload: verify len(%d) failed!\")",
    0x29D8C: "printf(\"upload: verify flag(0x%x) error!\")",
    0x29DA0: "printf(\"upload: verify type(%d : %d) error!\")",
}
l1 = ["; /mnt/mtd/ipc/ipc_server (inner zip) -> ELF32 LSB ARM EABI5, stripped; vaddr = file offset + 0x8000",
      "; callers: upload handler 0x2a650  (bl 0x29cfc), PLT: 0xad84=memset  0xb0b4=printf",
      "; nothing here reads the zip payload: no digest, no HMAC, no RSA, no key"]
l1 += listing(ipc_path, [(0x29CFC, 0x29DAC)], c)
l1 += ["; resolved strings:",
       ";   0x8b18c \"upload: verify vendor(%s) succeed.\\n\"   <- vendor text is only printed",
       ";   0x8b168 \"upload: verify flag(0x%x) error!\\n\"      <- wrong magic -> -1",
       ";   0x8b140 \"upload: verify type(%d : %d) error!\\n\"    <- wrong type  -> -1",
       "; readelf --dyn-syms: no RSA_verify / EVP_Verify* / X509_verify in ipc_server"]
addr_lines = {}
for i, t in enumerate(l1):
    if len(t) > 9 and t[8:10] == ": " and all(ch in "0123456789abcdef" for ch in t[:8]):
        addr_lines.setdefault(int(t[:8], 16), i + 1)
hl1 = []
for a, b in ((0x29D00, 0x29D08), (0x29D20, 0x29D34), (0x29D40, 0x29D68)):
    hl1.append([addr_lines[a], addr_lines[b]])
images.append(("1.png", l1, hl1, "ipc_server (ARM, stripped) verify_token @0x29cfc: the only 'signature' check of an uploaded package"))

# ---------------------------------------------------------------- 2: upload handler -> verify -> dispatch
c = {
    0x2A5EC: "strlen(multipart boundary)",
    0x2A5F4: "received length",
    0x2A5F8: "128 bytes",
    0x2A5FC: "len - (token 0x80 + CRLF 2)",
    0x2A600: "- header length",
    0x2A604: "- boundary length",
    0x2A608: "dst = stack buffer",
    0x2A60C: "src = body + offset of the last 128 bytes",
    0x2A614: "memcpy(dst, src, 0x80)",
    0x2A63C: "\"upload: writelen=%d, remainlen=%d\"",
    0x2A644: "r1 = token",
    0x2A64C: "r0 = type (0x1002 firmware upgrade)",
    0x2A650: "verify_token(type, token)  <- figure 1",
    0x2A658: "!= 0 -> 0x2a990: \"upload: verify failed!\"",
    0x2A660: "puts(\"upload: file end.\")  [0xb27c]",
    0x2A674: "0x1002",
    0x2A680: "firmware upgrade -> 0x2a948",
    0x2A670: "config restore -> 0x2a960",
    0x2A94C: "\"upgrade succeed.\" (HTTP body)  [0x8b590]",
    0x2A958: "memcpy(reply, msg, 17)",
    0x2A990: "\"upload: verify failed!\"  [0x8b550]",
}
l2 = ["; /mnt/mtd/ipc/tmpfs/ipc_server - upgrade.cgi multipart upload handler (ARM, stripped)",
      "; after the file part has been written to /mnt/mtd/ipc/tmpfs/upgrade.zip:"]
l2 += listing(ipc_path, [(0x2A5E4, 0x2A684)], c)
l2.append("; ---- dispatch after a successful verify (0x2a948) and the failure path (0x2a990) ----")
l2 += listing(ipc_path, [(0x2A948, 0x2A95C), (0x2A990, 0x2A99C)], c)
l2 += ["; worker thread 0x2962c then runs (strings 0x8ada4 \"cp -f %s %s\", 0x8adb0, 0x8adc8):",
       ";   fwrite(body, 1, filelen-0x80, upgrade.zip)  (0x2a5c4-0x2a5e0): the stored zip has NO token",
       ";   cp -f /mnt/mtd/ipc/upgrade /mnt/mtd/ipc/tmpfs/upgrade ; system(\"/mnt/mtd/ipc/tmpfs/upgrade\")"]
addr_lines = {}
for i, t in enumerate(l2):
    if len(t) > 9 and t[8:10] == ": " and all(ch in "0123456789abcdef" for ch in t[:8]):
        addr_lines.setdefault(int(t[:8], 16), i + 1)
hl2 = [[addr_lines[0x2A5F0], addr_lines[0x2A614]], [addr_lines[0x2A644], addr_lines[0x2A658]], [addr_lines[0x2A990], addr_lines[0x2A994]]]
images.append(("2.png", l2, hl2, "ipc_server upgrade.cgi handler 0x2a5f0-0x2a658: last 128 bytes -> verify_token -> 'upgrade succeed.'"))

# ---------------------------------------------------------------- 3: the installer has no check at all
st = subprocess.run(["strings", "-a", "-t", "x", str(upgrade_path)], capture_output=True, text=True).stdout.splitlines()
keep = []
on = False
for t in st:
    off = int(t.split()[0], 16)
    if off == 0xA28:
        on = True
    if on:
        keep.append(t.rstrip())
    if off == 0xBF8:
        break
l3 = ["$ strings -a -t x upgrade        (firmware file /mnt/mtd/ipc/upgrade: ELF32 LSB ARM EABI5, stripped,",
      "                        4888 bytes, main@0x86a0)"] + keep
l3.append("$ readelf -r upgrade | grep JUMP_SLOT       (18 JUMP_SLOT imports, names condensed on 3 lines; no digest/crypto)")
l3.append("   open sync abort __libc_start_main fclose system fopen memset usleep ioctl pthread_create")
l3.append("   printf close sleep puts sprintf pthread_join")
l3.append("; ---- disassembly of main: the only use of the package is this system() call ----")
c = {0x8784: "\"unzip -o %s -d %s\" (0x8b6c)", 0x8788: "\" /\" (0x8b80) -> extraction root = /",
     0x878C: "r8 = /mnt/mtd/ipc/tmpfs/upgrade.zip", 0x879C: "sprintf(cmd, fmt, zip, \"/\")",
     0x87AC: "printf(\"upgrade: %s\", cmd)", 0x87B4: "system(cmd)  [0x8564 = system]"}
l3 += listing(upgrade_path, [(0x8784, 0x87B8)], c)
l3.append("; next: chmod -R a+x /mnt/mtd/ipc/*  (0x87e4-0x8804), sync/sleep, return - no check before or after")
addr_lines = {}
for i, t in enumerate(l3):
    if len(t) > 9 and t[8:10] == ": " and all(ch in "0123456789abcdef" for ch in t[:8]):
        addr_lines.setdefault(int(t[:8], 16), i + 1)
hl3 = [i + 1 for i, t in enumerate(l3) if "unzip -o %s -d %s" in t or "chmod -R a+x" in t]
hl3.append([addr_lines[0x879C], addr_lines[0x87B4]])
images.append(("3.png", l3, hl3, "vendor installer /mnt/mtd/ipc/upgrade: unzip -o <pkg> -d / as root, no verification anywhere"))

# ---------------------------------------------------------------- 4: end-to-end HTTP PoC (web7)
probe_lines = [t.rstrip("\r") for t in (EV / "web7" / "probes.txt").read_text(errors="replace").split("\n")]
console = [t.rstrip() for t in (EV / "web7" / "console.log").read_text(errors="replace").replace("\r", "").split("\n")]


def pick(tag):
    """first $ line of probes.txt that matches the tag (the compact curl lines carry no tag)"""
    url = [t for t in probe_lines if t.startswith("$ curl http://127.0.0.1:")][0].split(" ", 2)[2]
    rule = {
        "00-root-noauth": lambda t: t == "$ curl " + url,
        "00b-upgrade-noauth": lambda t: "upgrade.cgi" in t and "-u" not in t,
        "00c-upgrade-badpw": lambda t: "admin:wrong" in t,
        "01-update-page": lambda t: "/update.html" in t,
        "02-insu-873284": lambda t: "insu" in t,
        "03-upgrade-badflag": lambda t: "bad.pkg" in t,
        "04-upgrade-forged": lambda t: "poc.pkg" in t and "admin:instar" in t,
    }[tag]
    for t in probe_lines:
        if t.startswith("$ ") and rule(t):
            return t
    raise SystemExit("no transcript block for " + tag)


def block(tag):
    i = probe_lines.index(pick(tag))
    j = [k for k in range(i, len(probe_lines)) if probe_lines[k].startswith("[exit=")][0]
    return probe_lines[i:j + 1]


def body_hash(tag, n):
    raw = (EV / "web7" / "http" / (tag + ".http")).read_bytes()
    return hashlib.sha256(raw[-n:]).hexdigest()


fw_web = Path(sys.argv[5]) if len(sys.argv) > 5 else report / "_work" / "emu" / "_work" / "x" / "rootfs" / "mnt" / "mtd" / "ipc" / "web"
fw_update_html = hashlib.sha256(open(fw_web / "update.html", "rb").read()).hexdigest()
l4 = ["; Full-system QEMU: qemu-system-arm 10.2.1 -M virt -cpu cortex-a15 (TCG), Debian armmp kernel 6.1.0-50,",
      ";   vendor /mnt/mtd tree + Debian armel busybox/glibc initramfs, QEMU slirp restrict=on,",
      ";   hostfwd tcp:127.0.0.1:<port> -> 192.168.0.158:80.  Vendor ipc_server runs with ONE lab hook",
      ";   (HI_Media_Init@0x3a284 -> return 0; the media SDK needs the camera SoC/drivers).",
      "; A. host side - HTTP requests to the vendor web server (verbatim probes.txt, fixed curl options omitted):"]
keep_hdr = ("Server:", "WWW-Authenticate:", "Content-Type", "Content-Length", "Connection:")
for tag, note in (("00-root-noauth", None), ("00b-upgrade-noauth", None), ("00c-upgrade-badpw", None),
                  ("01-update-page", "update"), ("02-insu-873284", None),
                  ("03-upgrade-badflag", None), ("04-upgrade-forged", None)):
    b = block(tag)
    l4.append("")
    l4.append(b[0])
    blank = b.index("")
    for t in b[1:blank + 1]:
        if t == b[1] or t == "" or t.startswith(keep_hdr):
            l4.append(t)
    for t in b[blank + 1:-1]:          # body lines, HTML boilerplate of the login page omitted
        if note == "update" or t.startswith("<"):
            continue
        if t.strip():
            l4.append(t)
    if note == "update":
        assert body_hash(tag, 2969) == fw_update_html, "served update.html differs from the firmware file"
        l4.append("<body: 2969 bytes, sha256 identical to the firmware's /mnt/mtd/ipc/web/update.html>")
    l4.append(b[-1])


def cfind(pref, start=0):
    idx = [k for k in range(start, len(console)) if console[k].startswith(pref)]
    assert idx, pref
    return idx[0]


l4 += ["", "; B. guest serial console - vendor ipc_server stdout and the vendor installer (verbatim console.log):"]
a = cfind("upload: Content-Length", cfind("upload: filename=bad.pkg") - 3)
z = cfind("upgrade: /mnt/mtd/ipc/tmpfs/upgrade")
for t in console[a:z + 1]:
    if t.startswith(("upload:", "upgrade:")):
        l4.append(t)
ex = [t for t in console if t.startswith("workthread: Exiting")][0]
l4 += [ex, "mv /mnt/mtd/ipc/web /mnt/mtd/ipc/tmpfs/"]
a = cfind("  inflating: etc/passwd")       # printf output of the installer is buffered, so it lands last
z = cfind("[lab] guest state after the upload")
for t in console[a:z]:
    if t.startswith(("upgrade:", "  inflating")):
        l4.append(t)
a, z = z, cfind("[lab] poc done")
for t in console[a:z]:
    if t.startswith(("[lab] /etc/passwd", "root:", "lab-backdoor")) or t.startswith("-rwx") and "lab-backdoor" in t:
        l4.append(t)
assert any(t.startswith("root:labpwn") for t in l4) and any("inflating: etc/passwd" in t for t in l4)
l4 = [t if len(t) <= 136 else t[:133] + "..." for t in l4]
hl4 = []
for i, t in enumerate(l4):
    if t.startswith(("HTTP/1.1 401", "HTTP/1.1 400", "HTTP/1.1 200 OK", "upload: verify", "upload: filename", "[Succeed]", "upgrade succeed.", "inflating", "root:labpwn", "lab-backdoor:", "Error: username")):
        hl4.append(i + 1)
images.append(("4_emulation.png", l4, hl4, "Emulation (full system): forged package through upgrade.cgi - vendor responses, vendor log, installed files"))

# ---------------------------------------------------------------- 5: component-level run (run4)
l5 = ["; Full-system QEMU (same guest image, labmode=poc, no network device). Serial console, verbatim console.log."]
console = [t.rstrip() for t in (EV / "run4" / "console.log").read_text(errors="replace").replace("\r", "").split("\n")]
a = cfind("[lab] ---- 1.")
z = cfind("[lab] poc done")
for t in console[a:z + 1]:
    if t.startswith("sh: can't kill pid") or t.startswith("killall:") or t.startswith("rm: can't"):
        continue
    l5.append(t)
l5.append(console[z + 1])
l5 = [t if len(t) <= 118 else t[:115] + "..." for t in l5]
hl5 = []
for i, t in enumerate(l5):
    if t.startswith(("upload:", "exit=", "-> exit=", "upgrade: unzip", "inflating", "root:labpwn", "lab-backdoor:")):
        hl5.append(i + 1)
images.append(("5_emulation.png", l5, hl5, "Emulation (component level): vendor verify routine + unmodified installer on the crafted package"))

for name, lines, hl, title in images:
    assert max(len(t) for t in lines) <= 136, (name, max(len(t) for t in lines))
    out = (report / "image" / name).resolve()
    out.parent.mkdir(exist_ok=True)
    spec = {"output": str(out), "lang": "text", "start_line": 1, "hl_lines": hl, "title": title, "code": "\n".join(lines) + "\n"}
    sp = specs / (name + ".json")
    sp.write_text(__import__("json").dumps(spec))
    r = subprocess.run([sys.executable, "-I", shot, str(sp)], capture_output=True, text=True)
    print(name, "lines=%d maxwidth=%d hl=%s" % (len(lines), max(len(t) for t in lines), hl))
    print("   ", (r.stdout.strip().splitlines() or [""])[-1][:160], r.stderr.strip()[-300:])
    html = Path(str(out)[:-4] + ".html")
    if html.exists():
        html.unlink()
print("done")
