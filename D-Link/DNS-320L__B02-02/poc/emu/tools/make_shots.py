#!/usr/bin/env python3
"""Build the evidence excerpts + screenshot specs for the B02-02 report from the raw run logs.

usage: make_shots.py <report_dir>
reads  : <report_dir>/_work/emu/out/{guest.log,run.json,driver.log,host/host_forge.log,asm/s*.txt}
writes : <report_dir>/poc/emu/evidence/*.txt, <report_dir>/image/*.png (via tools/shot/shot.py)
Only lines that exist verbatim in the raw logs are used; "..." marks omitted lines.
"""
import json
import os
import re
import subprocess
import sys

R = os.path.abspath(sys.argv[1])
OUT = os.environ.get("B02_OUT") or os.path.join(R, "_work", "emu", "out")
EV = os.environ.get("B02_EV") or os.path.join(R, "poc", "emu", "evidence")
IMG = os.environ.get("B02_IMG") or os.path.join(R, "image")
SHOT = os.path.expanduser("~/FirmwareUpdateAudit/tools/shot/shot.py")
os.makedirs(EV, exist_ok=True)
os.makedirs(IMG, exist_ok=True)


def lines_of(path):
    return open(path, "rb").read().decode("latin1").replace("\r", "").split("\n")


guest = lines_of(os.path.join(OUT, "guest.log"))


def block(src, start, end, keep, gap_text="    ...        ({} lines omitted)"):
    """Lines from the first line matching `start` up to (excluding) the next line matching `end`,
    keeping only lines that match `keep` (or are empty section headers); gaps are marked."""
    i = next(k for k, l in enumerate(src) if re.search(start, l))
    j = next((k for k in range(i + 1, len(src)) if re.search(end, src[k])), len(src))
    out, gap = [], 0
    for l in src[i:j]:
        if l.strip() == "":
            continue
        if re.search(keep, l):
            if gap >= 3:
                out.append(gap_text.format(gap))
            gap = 0
            out.append(l)
        else:
            gap += 1
    if gap >= 3:
        out.append(gap_text.format(gap))
    return out


def cut(lst, lo, hi):                       # shorten very long lines in the middle
    return [l if len(l) <= hi else l[:lo] + " ... " + l[-(hi - lo - 5):] for l in lst]


def section(name):
    i = next(k for k, l in enumerate(guest) if l.startswith("## " + name))
    j = next(k for k in range(i + 1, len(guest)) if guest[k].startswith("## ") or guest[k].startswith("=== END"))
    return guest[i:j]


KEEP_HDR = r"CH checksum 1 =|calculate checksum_1 =|calculate checksum 1 =|CH off 1 =|CH len 1 =|Next_offset = |Compare magic|Checksum error|error1$|error1\b|id the the same|percentage bar => (-4|100)|write (kernel|ramdisk|image\.cfs|default\.tar\.gz) ok|Extension File|upload moudle ok|verify firmware (start|finish) status|update firmware success|"
"""
`block()` keeps the lines of one guest_cli.sh / guest_web.sh section that match a regex and
replaces runs of >= 3 dropped lines by a marker (isolated drops stay invisible).
"""

# ---- image 4: negative control vs forged image ------------------------------------
b = block(section("B."), r"^### B_run", r"^--- files left", KEEP_HDR)
b += ["--- files left in /usr/local/upload:"] + block(section("B."), r"^--- files left", r"^## ", r"\(\+ \d+ nanddump")[-1:]
c_hdr = block(section("C."), r"^### C_run", r"^\d\d:\d\d:\d\d flash_eraseall", KEEP_HDR)
c_flash = block(section("C."), r"^\d\d:\d\d:\d\d flash_eraseall", r"^### C_mtd_md5", r"flash_eraseall|nandwrite|nanddump")
c_tail = block(section("C."), r"^### C_mtd_md5", r"^## ", r"/lab/nand/mtd[123]$|uImage name now|stand-in NAND now holds")
c_tail = [l for l in c_tail if not l.startswith("$ md5sum")]
cli = (["=== guest_cli.sh inside the emulated DNS-320L (vendor upload_firmware -D -n firmware, debug output) ==="]
       + [section("B.")[0]] + cut(b, 60, 150) + [""] + [section("C.")[0]] + cut(c_hdr, 60, 150) + [""] + cut(c_flash, 40, 150) + [""] + cut(c_tail, 60, 150))
open(os.path.join(EV, "guest_cli_excerpt.txt"), "w").write("\n".join(cli) + "\n")

# ---- image 5: extension entry + web upload -----------------------------------------
d = block(section("D."), r"^### D_run", r"^\d\d:\d\d:\d\d flash_eraseall",
          KEEP_HDR + r"|Directory:|File Name:|EX |checksum = 57717|/tmp exist|create /tmp|chmod 755|execute /tmp")
d_tail = block(section("D."), r"^--- content of the script", r"^=== END", r"poc\.sh|uid=|started by|^#!/bin|^# This|^id >|^echo \"started")
web_i = next(k for k, l in enumerate(guest) if l.startswith("=== BEGIN guest_web"))
web = guest[web_i:]
w = block(web, r"^=== BEGIN guest_web", r"^=== END guest_web",
          r"BEGIN guest_web|updater started by the CGI|upload firmware value|verify success|flash_eraseall|nandwrite|\(\+ \d+ nanddump|/lab/nand/mtd\d$|md5=|uImage name now|reboot|reboot suppressed|B02LAB")
run = json.load(open(os.path.join(OUT, "run.json")))
drv = [l for l in lines_of(os.path.join(OUT, "driver.log")) if re.search(r" login:| init_upload:| upload:| web phase done", l)]
drv = [re.sub(r"^\S+T", "", l) for l in drv]
w = [l for l in w if "reboot calls answered" not in l]   # header only; empty in this run
webtxt = (["=== D. same forged image with an appended extension entry (/tmp/poc.sh, chmod 755, execute=1) ==="]
          + cut(d, 60, 150) + [""] + cut(d_tail, 60, 150) + ["", "",
          "=== phase 'web': run_vm.py drives the vendor web UI over http://127.0.0.1:%d (host) -> 192.168.0.32:80 ===" % run["host_port"]]
          + drv + [""] + cut(w, 40, 150))
open(os.path.join(EV, "guest_ext_web_excerpt.txt"), "w").write("\n".join(webtxt) + "\n")

# ---- raw evidence copies ------------------------------------------------------------
for src, dst in (("guest.log", "guest.log"), ("run.json", "run.json"), ("qemu-command.txt", "qemu-command.txt"),
                 ("host/host_forge.log", "host_forge.log"), ("asm/s1_checksum.txt", "static_1_checksum.txt"),
                 ("asm/s2_gate.txt", "static_2_gate_flash.txt"), ("asm/s3_ext.txt", "static_3_extension.txt"),
                 ("asm/s4_cgi.txt", "static_4_cgi.txt")):
    open(os.path.join(EV, dst), "wb").write(open(os.path.join(OUT, src), "rb").read())
for src, dst in (("driver.log", "driver.log"), ("console.log", "console.log")):
    open(os.path.join(EV, dst), "wb").write(open(os.path.join(OUT, src), "rb").read())
console = lines_of(os.path.join(OUT, "console.log"))
open(os.path.join(EV, "console_excerpt.txt"), "w").write("\n".join(
    [l for l in console if re.search(r"B02LAB|built-in shell|reboot cause|Requesting system reboot|reboot: Restarting", l)]) + "\n")

# ---- screenshots -------------------------------------------------------------------
def shot(name, title, code, lang="text", hl=()):
    spec = {"output": os.path.join(IMG, name), "lang": lang, "title": title, "code": code,
            "start_line": 1, "hl_lines": list(hl)}
    sp = os.path.join(OUT, "spec_" + name.replace(".png", "") + ".json")
    json.dump(spec, open(sp, "w"))
    r = subprocess.run([sys.executable, SHOT, sp], capture_output=True, text=True)
    print(name, r.returncode, (r.stdout + r.stderr).strip()[-200:])


def hl_of(code, *pats):
    n = set()
    for i, l in enumerate(code.split("\n"), 1):
        if any(re.search(p, l) for p in pats):
            n.add(i)
    return sorted(n)


s1 = open(os.path.join(OUT, "asm/s1_checksum.txt")).read().rstrip("\n")
shot("1.png", "upload_firmware 0xA47C-0xA548 (image.cfs:/usr/local/modules/usrsbin/upload_firmware) - the per-section \"checksum\" is a plain XOR of 32-bit words",
     s1, hl=hl_of(s1, r"^\s+a480:", r"^\s+a4d4:", r"^\s+a4e0:", r"^\s+a4e8:", r"^\s+a540:"))
s2 = open(os.path.join(OUT, "asm/s2_gate.txt")).read().rstrip("\n")
shot("2.png", "upload_firmware 0xADAC-0xAEDC / 0xB2BC-0xB33C / 0x9CA0-0x9CE4 - four XOR words are the only gate in front of flash_eraseall + nandwrite",
     s2, hl=hl_of(s2, r"^\s+adb4:", r"^\s+adc8:", r"^\s+adc[0-9a-f]:", r"^\s+addc:", r"^\s+adf0:", r"^\s+ae48:", r"^\s+ae4c:", r"^\s+aecc:", r"^\s+aed8:", r"^\s+b324:", r"^\s+b328:", r"^\s+b32c:", r"^\s+b33c:", r"^\s+9ca0:", r"^\s+9ca8:", r"^\s+9cb0:", r"^\s+9cd8:"))
s3 = open(os.path.join(EV, "host_forge.log")).read().rstrip("\n")
shot("3.png", "server session (bash poc/emu/host_evidence.sh) - all four header words reproduced; forged image = vendor image + 33 bytes; negative control",
     s3, lang="bash", hl=hl_of(s3, r"section kernel", r"UNCHANGED", r"^33$", r"extension entry"))
s4 = "\n".join(cli)
shot("4_emulation.png", "QEMU full-system guest (qemu-system-arm -M virt, vendor rootfs armel): vendor upload_firmware on the negative control and on the forged image",
     s4, hl=hl_of(s4, r"^## B\.", r"calculate checksum_1 = 2AE8A73", r"Checksum error", r"percentage bar => -4", r"\(\+ 0 nanddump", r"^## C\.", r"CH checksum 1 = 2AE8A73", r"id the the same", r"write kernel ok", r"upload moudle ok", r"percentage bar => 100", r"nandwrite /dev/mtd1", r"uImage name now"))
s5 = "\n".join(webtxt)
shot("5_emulation.png", "QEMU full-system guest: extension entry of the forged image runs as root during the update; forged image then accepted through the vendor web UI (lighttpd + system_mgr.cgi)",
     s5, hl=hl_of(s5, r"^=== D\.", r"EX execute", r"create /tmp", r"chmod 755", r"execute /tmp", r"uid=0\(root\)", r"started by: upload_firmware", r"login:", r"init_upload:", r"^.*upload: \{", r"upload firmware verify success", r"nandwrite /dev/mtd1", r"uImage name now", r"web phase done"))
