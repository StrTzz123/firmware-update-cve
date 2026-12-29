#!/usr/bin/env python3
"""B09-02 - render the report screenshots with tools/shot/shot.py from the real evidence files.

usage: python3 -I make_shots.py <report_dir> <work_dir> <firmware.img>
  <work_dir>/poc/u/rootfs/bin/{brmd5,server}              vendor binaries (poc/unpack.py)
  <work_dir>/poc/payload-verify/img/*.img|inc.pkg     forged files (poc/forge_image.py, poc/forge_incremental.py)
  <work_dir>/poc/run-verify/console.log               serial console of the Level 1 VM (poc/emu/run_poc.sh verify)
  <work_dir>/poc/run-forged-boot/console.log          serial console of the VM booted from the forged image
  <work_dir>/l2/out/final.txt                         Level 2 output (poc/emu/l2_run.sh)
Writes image/1.png, 2.png, 3.png, 4_emulation.png, 5_emulation.png (absolute paths; .html side files removed).
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

RD, W, FW = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
IMG = RD / "image"
IMG.mkdir(exist_ok=True)
SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
PY = Path.home() / ".conda/envs/iotverify/bin/python"          # has capstone
BIN = W / "poc/u/rootfs/bin"


def run(*a):
    r = subprocess.run([str(x) for x in a], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if r.returncode != 0:
        raise SystemExit(f"{a[0]} failed: {r.stderr.decode('latin1')[-400:]}")
    return r.stdout.decode("latin1")


def dis(elf, start, end):
    return run(PY, "-I", RD / "poc/emu/annot.py", elf, start, end).rstrip("\n")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def wrap(line, width=112, indent="      "):
    out, rest = [], line
    while len(rest) > width:
        cut = rest.rfind(" ", 0, width)
        if cut < width // 2:
            cut = width
        out.append(rest[:cut])
        rest = indent + rest[cut:].lstrip()
    out.append(rest)
    return out


def render(name, title, code, hl):
    bad = [k for k, l in enumerate(code.splitlines(), 1) if len(l) > 118]
    assert not bad, f"{name}: lines too wide {bad}"
    spec = {"output": str(IMG / name), "lang": "text", "title": title, "code": code, "hl_lines": hl}
    sp = RD / "_work" / f"shot_{name}.json"
    sp.write_text(json.dumps(spec))
    print(name, run("python3", SHOT, sp).strip().splitlines()[-1][-12:])
    html = IMG / (name[:-4] + ".html")
    if html.exists():
        html.unlink()
    bad = [k for k, l in enumerate(code.splitlines(), 1) if len(l) > 118]
    assert not bad, f"{name}: lines too wide {bad}"


def ranges_of(text, pred):
    hl, s = [], None
    for k, l in enumerate(text.splitlines(), 1):
        on = pred(l)
        if on and s is None:
            s = k
        if not on and s is not None:
            hl.append([s, k - 1]); s = None
    if s is not None:
        hl.append([s, len(text.splitlines())])
    assert hl, "nothing to highlight"
    return hl


def console(path):
    return Path(path).read_bytes().decode("latin1").replace("\r", "").splitlines()


def between(lines, first, last):
    """lines from the first line containing `first` up to (including) the first later line with `last`."""
    i = next(k for k, l in enumerate(lines) if first in l)
    j = next(k for k in range(i, len(lines)) if last in lines[k])
    return lines[i:j + 1]


# ---------------------------------------------------------------- 1: /bin/brmd5
br = BIN / "brmd5"
code = [f"; /bin/brmd5 - {br.stat().st_size} bytes, stripped ARM EABI5",
        f"; sha256 {sha(br)}",
        "; vaddr = file offset + 0x8000;  parse() @ 0x8c9c - the uploaded file is the ONLY input: both 16-byte tags",
        "; come from its own tail",
        "; 0x8e34-0x8e6c: last 16 bytes = unit-type tag -> /tmp/unittypeextract.txt (the file firm.sh greps later)"]
code += dis(br, "8e34", "8ea0").splitlines()
code += ["; ... the tag just read is cut off the file; 0x8ea0: lseek(fd, -16, SEEK_END) again for the second tag (MD5)",
         "; 0x90c0-0x9114: MD5 (MD5Init 0x94bc / MD5Update 0x9fbc / MD5Final 0x9f08) over what is left of the file"]
code += dis(br, "90c0", "9120").splitlines()
code += ["; 0x917c-0x91a0: the 16 bytes stored in the file (r1) are compared with the computed digest (r1-16)"]
code += dis(br, "917c", "91a4").splitlines()
code += ["; main() @ 0x8768: parse() == 0 -> /tmp/parseOK.txt, otherwise /tmp/parseFAIL.txt; exit code = |return value|"]
code += dis(br, "87ac", "87c4").splitlines()
text = "\n".join(l.rstrip() for l in code) + "\n"
render("2.png", "/bin/brmd5 0x8e34-0x91a0 - the only check of an uploaded image is an MD5 stored in the image itself",
       text, ranges_of(text, lambda l: re.match(r"\s+(8e[789]|90[c-f]|91[01]|917|918|919|91a0|87b|87c0)", l) is not None))

# ---------------------------------------------------------------- 2: trailer of the real files
code = run("python3", "-I", RD / "poc/verify_static.py", FW, W / "poc/payload-verify/img/forged.img",
           W / "poc/payload-verify/img/forged_stale.img").rstrip("\n").splitlines()
code = [x.replace(str(W), "<work>") for l in code for x in wrap(l)]
text = "\n".join(code) + "\n"
render("1.png", "poc/verify_static.py <official.img> <forged.img> <forged_stale.img> - trailer and MD5 of the real files",
       text, ranges_of(text, lambda l: "trailer[" in l or "MD5(file" in l or l.startswith("== ") or "sub-image table" in l))

# ---------------------------------------------------------------- 3: /bin/server incremental handler
sv = BIN / "server"
code = [f"; /bin/server - sha256 {sha(sv)[:40]}...",
        "; INCREMENTAL_UPGRADE handler, vaddr 0x2b70f0-0x2b7d40 (reached via",
        "; /etc/firm.sh -> /bin/wtinwcon incrementalupgrade).  r11 = frame pointer; fp-0x50000-0x14-4 = 0x50000-byte buffer",
        "; 0x2b71b8-0x2b7230: system(\"tar -jxvf /tmp/ramdisk1/image.binary1 -C /tmp/\")  <- unpacks the accepted package"]
code += dis(sv, "2b7204", "2b7240").splitlines()
code += ["; 0x2b7c9c-0x2b7d04: next <install>...</install> block of the attacker's /tmp/install.xml is copied to the buffer",
         ";           (xml_extract_block 0x3c4a6c, searched from offset [fp-0x14-0x746f8]); loop while one is found"]
code += dis(sv, "2b7cd0", "2b7d08").splitlines()
code += ["; loop body 0x2b77e4: <filename> (max 32) and <filepath> (max 96) are taken from that block - no validation"]
code += dis(sv, "2b7880", "2b789c").splitlines() + dis(sv, "2b7920", "2b7944").splitlines()
code += ["; 0x2b79dc-0x2b7a30: snprintf(cmd, 0x50000, \"cp -af /tmp/%s /%s%s\", filename, filepath, filename); system(cmd)"]
code += dis(sv, "2b79dc", "2b7a34").splitlines()
code += ["; ... mkdir -p /flash2/updates/<title>;  cp -af /tmp/<filename> /flash2/updates/<filepath><filename>  (same pattern)",
         "; 0x2b7b38-0x2b7b64: /flash2/updates/precopy.sh is created (chmod 0744), one more cp line is appended per file"]
code += dis(sv, "2b7b38", "2b7b68").splitlines() + dis(sv, "2b7c04", "2b7c18").splitlines()
code += ["; /etc/init.d/wtifsmount.sh:129-130 runs /flash2/updates/precopy.sh as root at every boot"]
text = "\n".join(l.rstrip() for l in code) + "\n"
render("3.png", "/bin/server 0x2b7204-0x2b7c18 - incremental package: cp -af to /<filepath><filename> + precopy.sh, no checks",
       text, ranges_of(text, lambda l: "<system@plt>" in l or "cp -af" in l or "'filename'" in l or "'filepath'" in l))

# ---------------------------------------------------------------- 4: Level 1 console (verify run)
con = console(W / "poc/run-verify/console.log")
win = between(con, "--- case: official.img", "===B09-02 DONE===")
keep = re.compile(r"^(\[lab\]|--- case|--- incremental|\$ |brmd5 exit code|/tmp/parse|/tmp/unittypeextract|VENDOR VERDICT|"
                  r"\./install\.xml|\./wti_lab_marker\.sh|exit code:|Open /tmp/install\.xml|TAR command|To RAM|To FLASH|"
                  r"iVersion|Look for|SAME VERSION|Software Installed|REBOOT|cp -af |total |drwx|-rw|B09-02 PoC|<)")
sel = [l for l in win if keep.search(l)]
code = ["; qemu-system-arm -M virt -cpu cortex-a15 (TCG), kernel vmlinuz-6.1.0-50-armmp, vendor rootfs as initramfs,",
        "; vendor /sbin/init -> run level 3 -> /bin/server (pid 845, 'VMR Version 4.08').  Serial console of the VM,",
        "; unrelated boot output removed (full log: poc/emu/logs/run-verify.console.log)", ""]
code += [x for l in sel for x in wrap(l)]
text = "\n".join(code) + "\n"
render("4_emulation.png", "Level 1 full-system QEMU: vendor /bin/brmd5 verdicts; incremental package installed by /bin/server",
       text, ranges_of(text, lambda l: "VENDOR VERDICT" in l or "B09-02 PoC payload" in l))

# ---------------------------------------------------------------- 5: forged-boot console + Level 2
con = console(W / "poc/run-forged-boot/console.log")
sel = [l for l in between(con, "===B09-02 TEST START (forged-boot)", "===B09-02 DONE===") if l.startswith("[lab]")]
l2 = (W / "l2/out/final.txt").read_bytes().decode("latin1").replace("\r", "").splitlines()


def l2case(name):
    a = next(k for k, l in enumerate(l2) if l.startswith(f"=== case: {name} "))
    b = next(k for k in range(a, len(l2)) if l2[k].startswith("brmd5_dbg exit code"))
    return [l for l in l2[a:b + 1] if re.search(r"=== case|brmd5 exit code|VENDOR VERDICT|md5sum|upgrade file|Error \(", l)]


code = ["; Level 1: VM booted from the rootfs unpacked from the FORGED image (sha256 5f190234...) - serial console, lab lines", ""]
code += [x for l in sel for x in wrap(l)]
code += ["", "; Level 2: qemu-arm user mode in a chroot jail with the vendor rootfs - vendor debug checker /bin/brmd5_dbg", ""]
for n in ("forged", "forged_stale"):
    code += l2case(n) + [""]
text = "\n".join(code).rstrip("\n") + "\n"
render("5_emulation.png", "Emulation: payload of the forged firmware runs from cron as root; vendor brmd5_dbg accepts the forged image",
       text, ranges_of(text, lambda l: "RESULT" in l or "upgrade file" in l or "Error (-1)" in l))
for f in sorted(IMG.iterdir()):
    print(f.name, f.stat().st_size)
