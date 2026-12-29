#!/usr/bin/env python3
"""Render the B16-27 report screenshots with tools/shot/shot.py.

  make_shots.py <tools/shot/shot.py>

All text comes from files in poc/emu/logs/ (annotated listings produced by
poc/dis_annotate.py, qemu-user logs, full-system serial console).  Long log lines
are wrapped for display only.  Usage:
  ~/.conda/envs/iotverify/bin/python poc/make_shots.py ~/FirmwareUpdateAudit/tools/shot/shot.py
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(HERE, "emu", "logs")
IMG = os.path.join(os.path.dirname(HERE), "image")
SPEC = os.path.join(os.path.dirname(HERE), "_work", "shots")
WIDTH = 108
shot_py = sys.argv[1]


def listing(name, ranges):
    """lines of an annotated listing whose address falls in one of ranges"""
    out = []
    for ln in open(os.path.join(LOGS, name)):
        m = re.match(r"^([0-9a-f]{8}):", ln)
        if not m:
            continue
        a = int(m.group(1), 16)
        if any(s <= a <= e for s, e in ranges):
            line = ln.rstrip("\n")
            if re.search(r"\s+nop\s", line) or re.search(r"\bnop$", line):
                continue
            out.append(re.sub(r"\s{2,}", "  ", line))
    return out


def wrap(line, width=WIDTH):
    if len(line) <= width:
        return [line]
    out = []
    cur = line
    for _ in range(20):
        cut = cur.rfind(" ", 0, width)
        if cut <= 0:
            break
        out.append(cur[:cut])
        cur = "      " + cur[cut + 1:]
        if len(cur) <= width:
            break
    out.append(cur)
    return out


class Block:
    def __init__(self, start=1):
        self.lines = []
        self.hl = []
        self.start = start

    def add(self, line, mark=False):
        idx = len(self.lines)
        self.lines.append(line)
        if mark:
            self.hl.append(self.start + idx)

    def add_all(self, lines, mark=False, marks=None):
        for ln in lines:
            self.add(ln, mark or (marks is not None and marks(ln)))

    def text(self):
        return "\n".join(self.lines) + "\n"


def gate_lines():
    """image 1: CmFirmwareWriteFile + the byte-sum loop"""
    b = Block()
    b.add("; /usr/bin/ISS.exe (vendor v2.10.024, MIPS32 BE) - firmware 2.10.024 rootfs, file offset = vaddr - 0x400000")
    b.add("; ---- CmFirmwareWriteFile(buf) @ 0x19c611c : every upgrade entry point ends here ----")
    b.add_all(listing("dis_writefile.txt", [(0x19C6138, 0x19C617C), (0x19C6184, 0x19C618C)]))
    b.add("        ...")
    b.add_all(listing("dis_writefile.txt", [(0x19C6198, 0x19C61C0)]),
              marks=lambda l: "CmFirmwareWriteDataToFlash" in l or "jr $t9" in l)
    b.add_all(listing("dis_writefile.txt", [(0x19C61C4, 0x19C61EC)]))
    b.add("")
    b.add("; ---- CmFirmwareVerifyChecksum(buf) @ 0x19c4b20 : the only integrity check, per chunk ----")
    b.add_all(listing("dis_verify.txt", [(0x19C4B8C, 0x19C4BCC)]),
              marks=lambda l: int(l[:8], 16) >= 0x19C4B94)
    b.add_all(listing("dis_verify.txt", [(0x19C4BD8, 0x19C4C04)]), mark=True)
    b.add("        ...")
    b.add_all(listing("dis_verify.txt", [(0x19C4D70, 0x19C4D90)]))
    return b


def header_lines():
    """image 2: CmFirmwareCheckHeader"""
    b = Block()
    b.add("; /usr/bin/ISS.exe (vendor v2.10.024, MIPS32 BE) - CmFirmwareCheckHeader(hdr) @ 0x19c3254")
    b.add("; returns 1 = header accepted.  strncmp / strlen are libc calls through the GOT")
    b.add_all(listing("dis_checkheader.txt", [(0x19C32A8, 0x19C32CC)]))
    b.add("; ...  (model-labelled images: strncmp(hdr+4, model, strlen(model)) and a version floor, see below)")
    b.add_all(listing("dis_checkheader.txt", [(0x19C3338, 0x19C3354)]), mark=True)
    b.add_all(listing("dis_checkheader.txt", [(0x19C3358, 0x19C3388)]), mark=True)
    b.add("; ...")
    b.add("; failure branches - the three texts are the complete list of header rejections:")
    b.add_all(listing("dis_checkheader.txt", [(0x19C33D4, 0x19C33E0)]))
    b.add_all(listing("dis_checkheader.txt", [(0x19C3450, 0x19C345C)]))
    b.add_all(listing("dis_checkheader.txt", [(0x19C3500, 0x19C350C)]))
    b.add("; version floor (only for 'TRENDNET' images on a TPE-1620WSF, and for model-labelled images):")
    b.add_all(listing("dis_checkheader.txt", [(0x19C348C, 0x19C34B4)]), mark=True)
    b.add_all(listing("dis_checkheader.txt", [(0x19C34D0, 0x19C34D8)]), mark=True)
    b.add("; 0x19c3144: returns 1 when strncmp(<version string at payload end - 0x20>, floor, strlen(floor)) > 0")
    b.add_all(listing("dis_checkheader_floor.txt", [(0x19C3178, 0x19C31AC), (0x19C320C, 0x19C3224)]))
    return b


def log_lines(name, pick=None):
    """display form: a trace format string that ends in a newline prints as one line"""
    out = []
    for ln in open(os.path.join(LOGS, name)):
        ln = ln.rstrip("\n")
        if pick is None or pick(ln):
            if out and out[-1].startswith("[vendor trace]") and not out[-1].endswith('"') \
                    and ln in ('"', ' "'):
                out[-1] = out[-1] + '\\n"'
                continue
            out.append(ln)
    return out


def add_wrapped(b, lines, mark=None):
    for ln in lines:
        for w in wrap(ln):
            b.add(w, mark=(mark is not None and mark(ln)))


def l2_block():
    b = Block()
    b.add("$ bash poc/emu/run_l2.sh <TEG-524WS_FW_3-01-012.zip> _work/l2      # unpack, build harness, forge images")
    b.add("  bwrap --unshare-user --unshare-pid --unshare-net --unshare-ipc --unshare-uts --die-with-parent \\")
    b.add("      --new-session --ro-bind <jail> / --dev /dev --tmpfs /tmp --chdir / -- /qemu -L / /ISS.exe <image>")
    b.add("; /qemu = qemu-mips 10.2.1, /ISS.exe = vendor v2.10.024 with the ELF entry replaced (poc/emu/patch_iss.py)")
    b.add("; ---- T2b_forged_min.hex : 4 KiB chunk built from scratch, product 'TRENDNET', byte-sum recomputed ----")
    add_wrapped(b, log_lines("l2_T2b_forged_min.log"),
                mark=lambda l: "[verdict]" in l or "WriteDataToFlash reached=1" in l)
    b.add("")
    b.add("; ---- T3_badsum.hex : same image, one payload byte flipped AFTER the sum (negative control) ----")
    add_wrapped(b, [l for l in log_lines("l2_T3_badsum.log")
                    if "[vendor trace]" in l or "returned" in l or "[verdict]" in l], mark=lambda l: True)
    return b


def l2_summary_block():
    b = Block()
    b.add("$ cat _work/l2/out/summary.txt      # one qemu-mips process per line, run inside the bwrap jail")
    add_wrapped(b, log_lines("l2_summary.txt"), mark=lambda l: "ACCEPTED" in l or "REJECTED" in l)
    b.add("")
    b.add("; ---- T8_vendor_v3.hex : official 3.01.012 (AES Crypt chunks) - payload start before / after the gate call ----")
    b.add_all([l for l in log_lines("l2_T8_vendor_v3.log") if l.startswith("[before]") or l.startswith("[after ]")],
              mark=True)
    add_wrapped(b, [l for l in log_lines("l2_T8_vendor_v3.log") if "vendor trace" in l or "[verdict]" in l],
                mark=lambda l: True)
    return b


def l1_block():
    b = Block()
    b.add("$ bash poc/emu/run_l1.sh _work/l2 75      # vendor /init -> /etc/inittab -> /etc/rc -> ./ISS.exe (entry = harness)")
    b.add("  qemu-system-mips -name B16-27-l1 -M malta -cpu 24Kf -m 256 -accel tcg -nodefaults -no-reboot \\")
    b.add("      -kernel ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd initrd.cpio.gz \\")
    b.add("      -append 'console=ttyS0,115200 rdinit=/init loglevel=4 panic=-1' -serial file:console.log -nic none")
    b.add("; ---- guest serial console (console.log, CR removed) ----")
    con = log_lines("l1_console.log")
    on = False
    for ln in con:
        if "init started" in ln:
            on = True
        if not on:
            continue
        if "rtcore" in ln or "Disabling lock" in ln:
            continue
        if "[drv] image /lab/T1_" in ln:
            break
        for w in wrap(ln):
            b.add(w, mark=("init started" in ln or "/etc/rc" in ln or "ELF entry replaced" in ln))
    b.add("; ...  T1 (official 2.10.024) and T2 (forged v2) were ACCEPTED just before this excerpt;")
    b.add("; ...  complete console log: poc/emu/logs/l1_console.log")
    on = False
    for ln in con:
        if "[lab] case T2b" in ln:
            on = True
        if on and "[lab] case T3" in ln:
            break
        if on:
            for w in wrap(ln):
                b.add(w, mark=("[verdict]" in ln or "WriteDataToFlash reached=1" in ln or "[lab] case" in ln))
    b.add("; ...  T3..T8 follow (controls rejected) until the summary:")
    on = False
    for ln in con:
        if "[full-system summary]" in ln:
            on = True
        if on:
            for w in wrap(ln):
                b.add(w, mark=("ACCEPTED" in ln))
    return b


def render(name, title, block, lang="text"):
    os.makedirs(SPEC, exist_ok=True)
    os.makedirs(IMG, exist_ok=True)
    out = os.path.abspath(os.path.join(IMG, name))
    assert out.endswith(".png")
    spec = {"output": out, "lang": lang, "start_line": block.start,
            "hl_lines": [[h, h] for h in block.hl], "title": title, "code": block.text()}
    sp = os.path.join(SPEC, name.replace(".png", ".json"))
    with open(sp, "w") as f:
        json.dump(spec, f)
    r = subprocess.run([sys.executable, shot_py, sp], capture_output=True, text=True)
    line = [l for l in (r.stdout + r.stderr).splitlines() if "WROTE" in l]
    print("%-20s %s" % (name, line[-1] if line else (r.stdout + r.stderr)[-300:]))
    html = out[:-4] + ".html"
    if os.path.exists(html):
        os.remove(html)
    bad = [l for l in block.lines if len(l) > 115]
    if bad:
        print("   WARNING: %d line(s) longer than 115 chars, max %d" % (len(bad), max(map(len, bad))))


def main():
    render("1.png", "ISS.exe v2.10.024: CmFirmwareWriteFile @0x19c611c / CmFirmwareVerifyChecksum @0x19c4b20 - byte-sum only",
           gate_lines())
    render("2.png", "ISS.exe v2.10.024: CmFirmwareCheckHeader @0x19c3254 - type byte, board mask, name and version floor",
           header_lines())
    render("3_emulation.png", "Level 2 qemu-mips (bwrap jail): forged image accepted by the vendor gate, stale-sum control rejected",
           l2_block())
    render("4_emulation.png", "Level 1 full-system QEMU Malta: vendor rc starts ISS.exe, gate verdicts on the serial console",
           l1_block())
    render("5_emulation.png", "Level 2: all cases, and official AES Crypt 3.01.012 decrypted in place by the vendor handler",
           l2_summary_block())


if __name__ == "__main__":
    main()
