#!/usr/bin/env python3
"""Render the screenshots of the B08-04 report with tools/shot/shot.py.

    python3 -I poc/make_shots.py --rootfs <unpack dir>/rootfs --pkg <unpack dir>/pkg \
        --evidence emulation_evidence --images image

(<unpack dir> is the output of poc/unpack.py.) Images 1-3 are cut from the vendor files
(disassembly of bin/CreateImage, .rodata strings of bin/Mercury.snos, upgrade scripts of
the firmware package); images 4-5 are the captured emulation transcripts in
emulation_evidence/report_run_2026-12-29/.
"""
import argparse
import json
import pathlib
import re
import struct
import subprocess
import sys

SHOT = pathlib.Path("~/FirmwareUpdateAudit/tools/shot/shot.py").expanduser()
PLT = ("strcpy popen printf strerror pclose getopt_long munmap fgets memcpy perror puts strtoul mmap "
       "abort strrchr write fstat fprintf strcat ntohl strncpy htonl strtok sscanf localtime memset "
       "strcmp sprintf strlen open strchr close").split()
EV = "report_run_2026-12-29"


def lines_of(path, first, last):
    lines = path.read_text(encoding="utf-8", errors="replace").replace("\r", "").split("\n")
    return lines[first - 1:last]


def shot(img, name, title, code, lang, start_line=1, hl=None):
    out = img / name
    spec_path = out.with_suffix(".spec.json")
    spec = {"output": str(out.resolve()), "lang": lang, "start_line": start_line,
            "hl_lines": hl or [], "title": title, "code": code}
    spec_path.write_text(json.dumps(spec, ensure_ascii=False))
    r = subprocess.run([sys.executable, "-I", str(SHOT), str(spec_path)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
    spec_path.unlink(missing_ok=True)
    out.with_suffix(".html").unlink(missing_ok=True)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    print("%s: %s rc=%d" % (name, last, r.returncode))
    if r.returncode != 0 or not out.exists():
        raise SystemExit("shot failed: %s\n%s" % (name, r.stdout))
    too_long = max(len(l) for l in code.split("\n"))
    if too_long > 120:
        print("  WARNING: longest line %d chars" % too_long)


def disasm(path, lo, hi):
    """[(addr, insn)] of a code range; nops dropped, PLT stubs resolved to libc names."""
    out = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", "--start-address=0x%x" % lo,
                          "--stop-address=0x%x" % hi, str(path)], capture_output=True, text=True).stdout
    res = []
    for line in out.splitlines()[3:]:
        m = re.match(r"\s*([0-9a-f]+):\s+(.*)$", line)
        if not m:
            continue
        ins = re.sub(r"\s*<(_end|write)(\+0x[0-9a-f]+)?>", "", m.group(2)).strip()
        if ins == "nop":
            continue
        m2 = re.match(r"jal\s+(0x[0-9a-f]+)\s*<_PROCEDURE_LINKAGE_TABLE_\+0x[0-9a-f]+>", ins)
        if m2:
            t = int(m2.group(1), 16)
            if 0x404920 <= t < 0x404920 + 16 * len(PLT):
                ins = "jal   <%s>" % PLT[(t - 0x404920) // 16]
        ins = re.sub(r"\s*<([A-Za-z_0-9]+)\+0x[0-9a-f]+>", r"  <\1>", ins)
        ins = re.sub(r"\s+<([A-Za-z_0-9]+)>$", r"  <\1>", ins)
        res.append((int(m.group(1), 16), ins))
    return res


def pick(dis, ranges, notes):
    """ranges: [(first_addr, last_addr)]; notes: {addr: comment}; '...' between ranges."""
    out, prev_end = [], None
    for lo, hi in ranges:
        sel = [(a, i) for a, i in dis if lo <= a <= hi]
        if not sel:
            raise SystemExit("empty range 0x%x-0x%x" % (lo, hi))
        if prev_end is not None:
            out.append("        ...")
        for a, i in sel:
            line = "%06x:  %-42s" % (a, i)
            if a in notes:
                line = "%06x:  %-40s; %s" % (a, i, notes[a])
            out.append(line.rstrip())
        prev_end = sel[-1][0]
    return out


def vstr(blob, segs, va):
    for v, o, sz in segs:
        if v <= va < v + sz:
            off = va - v + o
            end = blob.find(b"\0", off, off + 400)
            return blob[off:end].decode("latin1")
    raise SystemExit("va 0x%x not mapped" % va)


def static_shots(root, pkg, img):
    # ---- 1: bin/CreateImage - what the device verifies
    ci = root / "bin" / "CreateImage"
    handler = pick(disasm(ci, 0x4014c8, 0x401570), [(0x4014c8, 0x4014f0), (0x4014f8, 0x401518), (0x401560, 0x401564)], {
        0x4014dc: "parser_filename(optarg)",
        0x4014ec: "flag set only by -s ('extract header skip crc check')",
        0x4014f0: "skip flag set -> no check at all",
        0x401504: "(1) check_file_crc32(filename)",
        0x401510: "non-zero -> status -22 -> exit code 1",
        0x401560: "-22, printed by main() as 'strerror:Invalid argument'",
    })
    chk = pick(disasm(ci, 0x403860, 0x403bb4), [
        (0x4039ac, 0x4039e4), (0x403a50, 0x403a50), (0x403a5c, 0x403a7c), (0x403aa0, 0x403abc),
        (0x403b00, 0x403b00), (0x403b0c, 0x403b48), (0x403b88, 0x403b94)], {
        0x4039bc: "copy the 64-byte header",
        0x4039cc: "ntohl(hdr[0x00])",
        0x4039e0: "expected magic = value given with -g (global 0x4150b0)",
        0x4039e4: "(2) header magic == -g value? else return 1",
        0x403a50: "return 1",
        0x403a74: "(3) crc = update_crc32(payload, size - 0x40)",
        0x403aa8: "ntohl(hdr[0x18])",
        0x403abc: "(4) data crc field == crc? else return 1",
        0x403b14: "hdr[0x04] = 0",
        0x403b24: "(5) crc = update_crc32(header, 0x40)",
        0x403b48: "(6) header crc field == crc? else return 1",
        0x403b94: "return 0 = accepted; no signature and no key anywhere",
    })
    code = ["; bin/CreateImage (MIPS32 BE, not stripped, 28578 bytes): llvm-objdump -d, nops dropped,",
            "; '; ...' comments added for this report",
            "; ---- main(): option handler of '-d <file>' (decapsulate), 0x4014c8-0x401568"]
    code += handler
    code.append("; ---- check_file_crc32() 0x403860-0x403bb4: everything that is verified before an upgrade")
    code += chk
    code = "\n".join(l[:118] for l in code) + "\n"
    lines = code.split("\n")

    def idx(prefix):
        for k, l in enumerate(lines):
            if l.startswith(prefix):
                return k + 1
        raise SystemExit("line not found " + prefix)
    hl = [idx(p) for p in ("401504", "4039e4", "403a74", "403abc", "403b48", "403b94")]
    shot(img, "1.png", "bin/CreateImage: main() '-d' handler 0x4014c8 and check_file_crc32 0x403860 - "
         "a fixed magic and two CRC32 values are all that is verified", code, "text", 1, hl)

    # ---- 2: bin/Mercury.snos command strings
    blob = (root / "bin" / "Mercury.snos").read_bytes()
    phoff = struct.unpack(">I", blob[28:32])[0]
    phentsize, phnum = struct.unpack(">HH", blob[42:46])
    segs = []
    for i in range(phnum):
        typ, off, va, _, fsz = struct.unpack(">IIIII", blob[phoff + i * phentsize: phoff + i * phentsize + 20])
        if typ == 1:
            segs.append((va, off, fsz))
    rows = [  # (vaddr, description, substring the string at that address must contain)
        (0x02629708, "SNUpgradeFileCheck: stage the upload in /tmp/upgrade", "if [ -d /tmp/upgrade ];then rm -r /tmp/upgrade;fi;"),
        (0x026297fc, "SNUpgradeFileCheck: the gate (no -s, fixed magic 07600001)", "CreateImage -g '07600001' -d '/tmp/upgrade/%s'"),
        (0x02629868, "SNUpgradeFileCheck: read the magic line back from file_info.txt", "grep 'magic number'"),
        (0x0262991c, "SNUpgradeFileCheck: untar the decapsulated payload", "tar -xf BKS-RTL93xx.image"),
        (0x02629960, "SNUpgradeFileCheck: 1 = firmware package, 3 = config restore", "echo 3 ;else if"),
        (0x026299d8, "SNUpgradeFileCheck: 'model check' script taken from INSIDE the package", "./iss_imagecheck.sh %s"),
        (0x02629a94, "SNUpgradeFile: flasher script taken from INSIDE the package", "./iss_nand_imageupgrade.sh %d %s %s %s"),
        (0x02629a3c, "SNUpgradeFile: NOR variant, same scheme", "./iss_imageupgrade.sh %d %s %s %s"),
        (0x02629c90, "SNUpgradeFile type 3: force a 'root::' line into the restored account file",
         "sed -i '1i root::0:0:root:/:/bin/sh' current_config/passwd_j"),
        (0x02629d08, "SNUpgradeFile type 3: install the package's config, users, privil, passwd_j",
         "mv current_config/SNCSR.conf /mnt/data/iss_config/current_config"),
        (0x0262a510, "config backup: the device itself builds containers with 'CreateImage -e'",
         "CreateImage -e -f  Config.tar.bz2"),
        (0x02629f2c, "SNUpgradeFileCheckInBackground: same gate, detached with '&'", "(CreateImage -g '07600001'"),
        (0x0262a034, "SNUpgradeFileCheckInBackground: model check, detached with '&'", "./iss_imagecheck.sh %s) &"),
    ]
    code = ["; bin/Mercury.snos .rodata: strings passed to popen() (execmd_return), virtual addresses",
            "; vaddr 0x02629xxx = file offset 0x02229xxx (LOAD segment vaddr 0x400000 at file offset 0)"]
    for va, what, must in rows:
        text = vstr(blob, segs, va).replace("\n", "\\n")
        assert must in text, "0x%08x: %r does not contain %r" % (va, text[:60], must)
        code.append("; %s" % what)
        chunk = 92
        parts = [text[i:i + chunk] for i in range(0, len(text), chunk)] or [""]
        code.append("0x%08x  \"%s%s\"" % (va, parts[0], "" if len(parts) == 1 else " ..."))
        for k, part in enumerate(parts[1:]):
            code.append("          \"...%s%s\"" % (part, "" if k < len(parts) - 2 else ""))
    code = "\n".join(code) + "\n"
    lines = code.split("\n")
    hl = [k + 1 for k, l in enumerate(lines)
          if l.startswith(("0x026297fc", "0x026299d8", "0x02629a94", "0x02629c90"))]
    shot(img, "2.png", "bin/Mercury.snos .rodata 0x02629708-0x0262a034: upgrade command strings "
         "(SNUpgradeFileCheck / SNUpgradeFile / SNUpgradeFileCheckInBackground)", code, "text", 1, hl)

    # ---- 3: scripts shipped in the firmware package
    code = ["; files inside the upgrade container: <container>[0x40:] is a POSIX tar with the image/ directory"]
    for rel, lo, hi in (("iss_imagecheck.sh", 1, 13), ("iss_nand_imageupgrade.sh", 7, 11),
                        ("iss_nand_imageupgrade.sh", 32, 34), ("iss_nand_imageupgrade.sh", 43, 49)):
        code.append("; ---- image/%s:%d-%d" % (rel, lo, hi))
        for k, l in enumerate(lines_of(pkg / "image" / rel, lo, hi)):
            if l.strip():
                code.append("%s:%-3d %s" % (rel, lo + k, l.replace("\t", "    ")))
    code = "\n".join(l[:118] for l in code) + "\n"
    lines = code.split("\n")
    hl = [k + 1 for k, l in enumerate(lines)
          if l.startswith(("iss_imagecheck.sh:4 ", "iss_imagecheck.sh:7 ", "iss_nand_imageupgrade.sh:34 ",
                           "iss_nand_imageupgrade.sh:47 ", "iss_nand_imageupgrade.sh:49 "))]
    shot(img, "3.png", "image/iss_imagecheck.sh:1-13 and image/iss_nand_imageupgrade.sh (vendor package): "
         "self-supplied support list, unverified nandwrite, optional u-boot overwrite", code, "text", 1, hl)


def emulation_shots(ev, img):
    run = ev / "l1_full_system"
    # ---- 4: qemu-user gate
    keep = []
    for l in (ev / "l2_qemu_user_gate.log").read_bytes().decode("latin1").split("\n"):
        if l.startswith(("# ", "### case", "### accepted", "    exit code", "    stdout: strerror",
                         "    stdout: Data crc", "    output directory")) or re.match(r"^[0-9a-f]{64}  ", l):
            keep.append(l.replace("    ", "  "))
    code = ["; poc/gate_qemu_user.sh: vendor bin/CreateImage under qemu-mips 10.2.1 (-L <rootfs>)",
            "; unedited host output except dropped lines (header dump), see l2_qemu_user_gate.log"] + keep
    code = "\n".join(l[:118] for l in code) + "\n"
    lines = code.split("\n")
    hl = []
    for k, l in enumerate(lines):
        if l.startswith(("### case B", "### case C")):
            hl += [k + 1, k + 2]
        if l.startswith("db7877f58aa95638"):
            hl.append(k + 1)
    shot(img, "4_emulation.png", "Level 2 (qemu-mips): vendor CreateImage gate on the vendor / stale-CRC / forged "
         "containers with the magic the device passes (07600001)", code, "text", 1, hl)

    # ---- 5: full-system transcript
    con = (run / "console.log").read_bytes().replace(b"\r", b"").decode("latin1")
    con = "\n".join(l for l in con.split("\n") if not re.match(r"^\[ *\d+\.\d+\] ", l))
    con = con.replace("grep: (standard input): binary file matches\n", "")

    def between(start, end_marker):
        i = con.index(start)
        return con[i:con.index(end_marker, i)].split("\n")

    def keep(sec, firsts):
        return [l for l in sec if l.startswith(firsts)]

    dev = keep(between("== [1] emulated device", "== [2] upgrade upload 'orig.imag'"),
               ("$ uname", "Linux (none)", "$ netstat", "tcp", "$ cat /etc/passwd", "root::"))
    orig = between("== [2] upgrade upload 'orig.imag'", "== [2] upgrade upload 'tampered_stale_crc.imag'")
    orig = keep(orig, ("== [2]", "$ cd /tmp/upgrade/image;./iss_imagecheck.sh", "[device step 7] result"))
    stale = [l for l in between("== [2] upgrade upload 'tampered_stale_crc.imag'", "== [2] upgrade upload 'tampered.imag'")
             if l.strip() and not l.startswith("$ mv")]
    forg = between("== [2] upgrade upload 'tampered.imag'", "@@GATE-END")
    forg = [l for l in forg if l.strip() and not l.startswith(("$ mv", "$ ls -l", "total", "LGS352C", "Model:"))
            and not re.match(r"^-r", l) and not l.startswith(("[device step 3] magic", "date:", "filesize:", "company:",
                                                             "version:", "Module:"))]
    tel = [l for l in (run / "telnet.log").read_bytes().decode("latin1").split("\n")
           if l.strip() and not re.fullmatch(r"\.*", l.strip())]
    code = ["; Level 1: qemu-system-mips -M malta -cpu 24Kf, Debian vmlinux-4.19.0-21-4kc-malta, vendor CPIO",
            "; rootfs unchanged; serial console (l1_full_system/console.log, kernel timestamp lines removed;",
            "; poc/emu/guest_gate.sh replays the vendor command sequence as the device's popen() would)"]
    code += dev + ["..."] + orig + ["..."] + stale + ["..."] + forg
    code += ["...", "; --- same VM, host -> 127.0.0.1:<port> -> guest telnetd :8088 (l1_full_system/telnet.log)"] + tel
    code = "\n".join(l[:118] for l in code) + "\n"
    lines = code.split("\n")
    hl = [k + 1 for k, l in enumerate(lines) if l.startswith((
        "[device step 2] exit code: 1", "[device step 6] package type (1 = firmware, 3 = config): 1",
        "NOT-A-LINKSYS-BOARD", "forged iss_imagecheck.sh ran as uid 0", "root::0:0:root:/:/bin/sh.", "Uid:"))]
    shot(img, "5_emulation.png", "Level 1 (full-system QEMU): vendor SNUpgradeFileCheck sequence inside the booted "
         "firmware - stale CRC rejected, forged container accepted, its script runs as uid 0", code, "text", 1, hl)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs")
    ap.add_argument("--pkg")
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--only", default="static,emulation")
    a = ap.parse_args()
    ev = pathlib.Path(a.evidence).resolve() / EV
    img = pathlib.Path(a.images).resolve()
    img.mkdir(parents=True, exist_ok=True)
    if "static" in a.only:
        static_shots(pathlib.Path(a.rootfs).resolve(), pathlib.Path(a.pkg).resolve(), img)
    if "emulation" in a.only:
        emulation_shots(ev, img)


if __name__ == "__main__":
    main()
