#!/usr/bin/env python3
"""B01-09 - build the five screenshot specs of the report from real evidence files.

Usage: python -I make_shots.py <report_dir> <evidence_dir> <specs_dir>

Every code block is assembled from files produced by the other poc/ scripts (disassembly
listings, qemu-arm output) or from emulation_evidence/ raw logs.  Lines are taken verbatim;
on disassembly listings only the literal-pool annotation "; [0x....]=0x..." is dropped and
explanatory comments are appended.  Then calls tools/shot/shot.py.
"""
import os
import re
import subprocess
import sys

R, EV, SP = sys.argv[1:4]
E = os.path.join(R, "emulation_evidence")
SHOT = os.path.expanduser("~/FirmwareUpdateAudit/tools/shot/shot.py")
os.makedirs(SP, exist_ok=True)
os.makedirs(os.path.join(R, "image"), exist_ok=True)


def disasm_lines(fname, picks, extra=None):
    """picks: list of (addr_lo, addr_hi, comment_for_this_block_or_None); returns list of (text, addr)."""
    by_addr = {}
    for l in open(os.path.join(EV, fname)).read().split("\n"):
        m = re.match(r"\s*([0-9a-f]{4,8}):\s+(.*)$", l)
        if m:
            by_addr[int(m.group(1), 16)] = m.group(2)
    out = []
    for lo, hi, note in picks:
        if note:
            out.append(("---- " + note, None))
        for a in range(lo, hi + 4, 4):
            if a not in by_addr:
                continue
            t = by_addr[a]
            t = re.sub(r"\s+; \[0x[0-9a-f]+\]=0x[0-9a-f]+", "", t)
            t = t.replace('   ; r3=0x7e60 "p|"', "")      # GOT base, not a string
            for k, v in (extra or {}).items():
                if a == k:
                    t = t + "   ; " + v
            out.append(("%8x:  %s" % (a, t), a))
        out.append(("", None))
    while out and out[-1][0] == "":
        out.pop()
    return out


def render(name, title, lines, hl_pred, lang="text", start_line=1):
    """lines: list of str; hl_pred(i, line) -> True to box the line."""
    folded, fmap = [], []          # display folding of long lines (no character added or removed)
    for i, l in enumerate(lines):
        first = True
        while len(l) > 118:
            cut = max(l.rfind(" ", 0, 118), l.rfind(",", 0, 118) + 1)
            if cut < 40:
                break
            folded.append(l[:cut] + ("\\" if l.startswith("    -") else ""))
            fmap.append(i if first else None)
            l, first = "        " + l[cut:].lstrip(), False
        folded.append(l)
        fmap.append(i if first else None)
    lines = folded
    hl = [start_line + j for j, i in enumerate(fmap) if i is not None and hl_pred(i, lines[j])]
    code = "\n".join(lines) + "\n"
    spec = {"output": os.path.join(R, "image", name), "lang": lang, "start_line": start_line,
            "hl_lines": hl, "title": title, "code": code}
    p = os.path.join(SP, name.replace(".png", ".json"))
    open(p, "w").write(__import__("json").dumps(spec, indent=1))
    r = subprocess.run(["python3", SHOT, p], capture_output=True, text=True)
    print(name, "rc=%d" % r.returncode, r.stdout.strip()[-60:], r.stderr.strip()[-300:], "lines=%d" % len(lines),
          "maxlen=%d" % max(len(l) for l in lines), "hl=%d" % len(hl))


# ------------------------------------------------------------------ 1.png
L1 = []
L1.append("AVM FRITZ!OS 08.26 (B01-09)  lib/libfwupdate.so.0.0.0  sha256 56fc63d21af5b1b51279af231916ab9d973ead257123ccd20423bf95cf5a1ebd")
L1.append("vendor verifier: signature_check() @0x52d0  (called by usr/bin/fwupdate through PLT 0x2bdc)  return: 1 = valid, 0 = rejected")
L1.append("(ARM disassembly, poc/disasm_annot.py; trailing '; ...' comments added for this report)")
L1.append("")
X = {
    0x52E0: 'r6 = path of the 128-byte signature file',
    0x5350: 'fread(buf, 1, 128, f)',
    0x5370: 'fread(&c,1,1,f): a 129th byte must NOT exist',
    0x53B0: '"/etc/avm_firmware_public_key%u", index 1..9',
    0x53BC: 'verify_with_key(key file, signature)',
    0x53E4: 'same, with the fallback key file (absent in this firmware)',
    0x40D0: 'digest length = 16 bytes (MD5)',
    0x40CC: 'signature length = 128 bytes',
    0x40E0: 'digest[] set by signature_set_crc() from the fwstream sigcrc',
}
for t, a in disasm_lines("dis_sigcheck.txt", [
    (0x52D0, 0x5388, "signature_check(const char *sigfile)   0x52d0 - 0x5458"),
    (0x538C, 0x53E8, None),
    (0x524C, 0x5254, "signature_set_crc(const char *hex)   0x522c - 0x52b8"),
    (0x405C, 0x40E8, "static verify_with_key(keyfile, sig)   0x4030 - 0x4124"),
], X):
    L1.append(t)
hl1 = lambda i, l: bool(re.match(r"\s*(5354|5358|535c|5374|5378|5384|5388|524c|5250|5254|5398|53bc|53c8|53cc|53d0|53d4|53e0|40b8|40c0|40d0|40e4):", l))
render("1.png", "lib/libfwupdate.so.0.0.0 (rootfs, FRITZ.Box_7530-08.26): signature_check @0x52d0, signature_set_crc @0x522c, verify helper @0x4030", L1, hl1)

# ------------------------------------------------------------------ 2.png
L2 = ["AVM FRITZ!OS 08.26 (B01-09)  usr/bin/fwupdate  sha256 954e9889c6077eef32dc9dd238538aa5193b5182a7029b6d87077b275299baf9",
      "order of calls in the update state machine (ARM disassembly, poc/disasm_annot.py):", ""]
for t, a in disasm_lines("dis_fwupdate.txt", [
    (0x43C8, 0x43E0, "1) pipeline result -> digest input        0x43d8  bl libfwupdate::get_fwstream_error_and_crc (PLT 0x2bc4)"),
    (0x43F8, 0x4418, "   error branch: log + jump to the cleanup/exit path 0x4424"),
    (0x3FE4, 0x3FF0, "2) 0x3ff0  bl signature_set_crc (PLT 0x31e8) with the 32-hex 'sigcrc=' string of fwstream"),
    (0x48C4, 0x48F4, "3) 0x48c8  bl signature_check (PLT 0x2bdc) - first state branch"),
    (0x4D0C, 0x4D28, "3') 0x4d20  bl signature_check (PLT 0x2bdc) - second state branch, same fail-closed test"),
    (0x4C0C, 0x4C40, "4) only reached when both checks passed: 0x4c40  bl call_install_file(downgrade_mode=0, ...) (PLT 0x2e64)"),
]):
    L2.extend([x for x in t.split("\n")])
hl2 = lambda i, l: bool(re.match(r"\s*(43d8|43dc|43e0|3ff0|48c8|48cc|48d0|48e0|4d20|4d24|4d28|4c14|4c40):", l))
render("2.png", "usr/bin/fwupdate (rootfs): get_fwstream_error_and_crc 0x43d8 -> signature_set_crc 0x3ff0 -> signature_check 0x48c8/0x4d20 -> call_install_file 0x4c40 (mode 0)", L2, hl2)

# ------------------------------------------------------------------ 3.png
L3 = ["$ qemu-arm -L <rootfs> <rootfs>/usr/bin/fwstream 0 0 1048576 /dev/null < <image>      # unmodified vendor tool, stderr result line",
      "  (output of poc/signed_digest.py, run on the Tsinghua server; rootfs = unsquashfs of var/tmp/filesystem.image)",
      ""]
txt = open(os.path.join(EV, "12_signed_digest_rule.txt")).read().split("\n")
keep = []
for l in txt:
    if l.startswith("image:"):
        keep.append(len(keep) and keep[-1] or l)  # placeholder, replaced below
# simply take the blocks of the genuine + two tampered images, drop the raw-md5 line
blocks, cur = [], []
for l in txt:
    if l.startswith("image:"):
        cur = [l]
        blocks.append(cur)
    elif cur is not None and l.strip():
        cur.append(l)
for b in blocks[:3]:
    for l in b:
        if "python md5(raw file)" in l:
            continue
        L3.append("  " + l.replace("  python md5(file, signature tar block zeroed): ", "python md5(file, signature tar block zeroed): "))
L3.append("")
for l in open(os.path.join(EV, "11_fwstream_hash_probe.txt")).read().split("\n"):
    if l.startswith("one byte inside ./var/signature member") or l.startswith("one byte inside ./var/install member") \
            or l.startswith("one byte inside ./var/tmp/filesystem.image") or (l.startswith("  ") and "digest CHANGED" in l and L3 and "signature member" in L3[-1]) \
            or (l.startswith("  ") and "SAME digest" in l and L3 and "signature member" in L3[-1]):
        L3.append("  " + l.lstrip())
L3.append("  (poc/fwstream_hash_probe.py: one controlled change per image, vendor fwstream under qemu-arm)")
hl3 = lambda i, l: ("fwstream (qemu-arm)" in l and "sigcrc=" in l and ("540cda0f" in l or "24e99a5a" in l or "39924ca5" in l)) or "signature tar block zeroed" in l or "no key verifies" in l or "VERIFIED by key1 (signed digest 540c" in l
render("3.png", "Real server output: vendor /usr/bin/fwstream (qemu-arm) on the genuine and on single-byte tampered images; signed-digest rule", L3, hl3)

# ------------------------------------------------------------ 4_emulation.png
L4 = []
q = open(os.path.join(E, "qemu.cmd")).read().strip()
parts = q.split(" -")
L4.append("emulation_evidence/qemu.cmd  (full-system QEMU 10.2.1, ARM virt, vendor rootfs as initramfs; options folded one per line)")
L4.append(parts[0])
for p in parts[1:]:
    L4.append("    -" + p)
L4.append("")
for l in open(os.path.join(E, "run.log")).read().strip().split("\n"):
    L4.append("run.log: " + l)
L4.append("")
c = open(os.path.join(E, "console.log"), "rb").read().split(b"\n")           # byte-exact line numbering (log has bare CRs)
c = [x.decode("latin1") for x in c]
for n in (191, 201, 208, 446, 1176):
    L4.append("console.log:%d: %s" % (n, re.sub(r"\x1b\[[0-9;]*m", "", c[n - 1]).rstrip("\r")))
L4.append("")
ns = open(os.path.join(E, "netstat.txt"), errors="replace").read().split("\n")
for n in (545, 554):
    L4.append("netstat.txt:%d: %s" % (n, ns[n - 1].rstrip("\r")))
L4.append("")
h = open(os.path.join(E, "http.raw"), errors="replace").read().split("\n")
for n in (1, 3, 4):
    L4.append("http.raw:%d: %s" % (n, h[n - 1].rstrip("\r")))
h = open(os.path.join(E, "http.raw"), "rb").read().split(b"\n")
h = [x.decode("latin1") for x in h]
hits = [i + 1 for i, l in enumerate(h) if "PRODUKT_NAME" in l and "FRITZ!Box 7530" in l][:1]
for n in hits:
    l6 = h[n - 1].strip()
    L4.append("http.raw:%d: %s ...(line cut after 96 chars)" % (n, l6[:96]))
hits = [i + 1 for i, l in enumerate(h) if "login.init(data)" in l][:1]
for n in hits:
    L4.append("http.raw:%d: %s" % (n, h[n - 1].strip()))
hl4 = lambda i, l: "qemu-system-arm" in l or "ctlmgr.service notified: ready" in l or "configured virtio as lan" in l or ":::80 " in l or ":::443 " in l or "curl exit 0" in l or "HTTP/1.1 200 OK" in l
render("4_emulation.png", "Full-system emulation (qemu-system-arm -M virt, unmodified vendor rootfs/init/ctlmgr): real logs of emulation_evidence/", L4, hl4)

# ------------------------------------------------------------ 5_emulation.png
L5 = []
for l in open(os.path.join(EV, "13_sigcheck_matrix.txt")).read().split("\n"):
    if l.startswith("summary (") or l.startswith("--- ") and "exit=" in l:
        continue
    if l.startswith("$ bwrap") or l.strip().startswith("/mnt/qemu-arm"):
        if len(l) > 110:
            continue
    if l.strip() == "":
        continue
    L5.append(l.replace("/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/AVM/FRITZ_Box_7530__B01-09/_work/lab/", "<lab>/"))
hl5 = lambda i, l: ("[SIGNATURE VALID]" in l) or (l.startswith("--- ") and any(k in l for k in ("B  1 byte of ./var/install", "J  TEST-key", "K  TEST-key", "I  genuine"))) or "exit=0" in l
render("5_emulation.png", "Level-2 emulation (qemu-arm in a bwrap jail, read-only vendor rootfs): vendor libfwupdate.so::signature_check() driven by poc/emu/run_sigcheck.sh", L5, hl5)
