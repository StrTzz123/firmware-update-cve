#!/usr/bin/env python3
"""B05-08 - render the report screenshots (image/N.png) with tools/shot/shot.py from the real
evidence: vendor binaries / scripts (extracted workdir) and the captured emulation transcripts.

usage: python3 -I make_shots.py <extracted_workdir from unpack.py>
"""
import json
import re
import subprocess
import sys
from pathlib import Path

RD = Path(__file__).resolve().parent.parent
EV = RD / "emulation_evidence"
IMG = RD / "image"
SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
W = Path(sys.argv[1])


def listing(name, lo, hi, notes=None):
    out = []
    for ln in (RD / "poc/disasm" / name).read_text().splitlines():
        addr = int(ln[:8], 16)
        if lo <= addr <= hi:
            ln = re.sub(r"\s+", " ", ln.strip())
            if notes and ln[:8] in notes:
                ln += "  ; " + notes[ln[:8]]
            out.append(ln)
    return out


def section(text, start, stop=None):
    """Lines of a transcript section starting at the line containing `start`."""
    lines = text.split("\n")
    i = next(n for n, ln in enumerate(lines) if ln.startswith(start))
    j = i + 1
    while j < len(lines) and not (lines[j].startswith("=====") or (stop and lines[j].startswith(stop))):
        j += 1
    return [ln for ln in lines[i:j]]


NOISE = re.compile(r"echo LAB-READY|^LAB-READY|cho LAB-READY|not found|^/ #$|^/ #$")


def clean(lines):
    return [ln for ln in (l.rstrip() for l in lines) if ln and not NOISE.search(ln)]


def short_nonce(ln):
    return re.sub(r'nonce="[0-9a-f]+"', 'nonce="<64 hex>"', ln)


shots = []

# ---- 1: the only check in the web upload handler -----------------------------------------------
notes = {
    "000399d8": "form->content_md5 value (from the multipart part), length form->0x120",
    "000399e6": "sprintf(path, \"%s%s\", \"/userdata/\", filename)",
    "000399fc": "check_content_m5d(expected = uploader's Content-MD5, path)",
    "00039a06": "match -> 0x39a2e (flags raised); mismatch falls through to 0x39a08",
    "00039a1e": '"Content-MD5 String Miss Match"',
    "00039a40": 'system("touch /dev/onvif_upgrade_flag")',
    "00039a4c": 'system("touch /dev/mtd_upgrade")  -> vendor `upgrade` daemon',
}
code = [
    "# /customer/www/cgi-bin/param.cgi  upload_postHandle  0x399d8-0x39a50  (ARM Thumb, annotated listing)",
    "# strings: 0x44a8c \"/userdata/\"  0x44a98 \"%s%s\"  0x44dbc \"Content-MD5 String Miss Match\"",
    "#          0x44e44 \"touch /dev/onvif_upgrade_flag\"   0x44e64 \"touch /dev/mtd_upgrade\"",
] + listing("param_upload_postHandle.txt", 0x399D8, 0x39A50, notes)
hl = [i + 1 for i, ln in enumerate(code) if re.search(r"000399fe:|00039a06:|00039a40:|00039a4c:", ln)]
shots.append(("1.png", "c", 1, hl, "param.cgi upload_postHandle 0x399d8-0x39a50 - only check is the "
                 "uploader's own Content-MD5", code))

# ---- 2: the recovery script that flashes everything ---------------------------------------------
src = (W / "rootfs-recovery/home/restore_upgrade_emmc.sh").read_text().split("\n")[11:57]
code = ["# (rootfs-recovery partition, /home/restore_upgrade_emmc.sh - lines 12-57 of 92, verbatim)"] + [
    ln.rstrip() for ln in src]
first, last = 2, len(code)
hl = [2, 3, 11, 12, 18, 19, 24, 25, 44, 45]
shots.append(("2.png", "bash", 11, hl, "rootfs-recovery /home/restore_upgrade_emmc.sh:13-55 - unzip the "
                 "package and dd/simg2img every partition, no verification", code))

# ---- 3: factory default credentials and where they are used -------------------------------------
pw = (W / "customer/conf_backup/passwd.conf").read_text().rstrip().split("\n")
dg = (W / "customer/lighttpd/config/conf.d/auth_digest.conf").read_text().split("\n")
lp = (W / "customer/lighttpd/config/lighttpd.conf").read_text().split("\n")
code = ["# /customer/conf_backup/passwd.conf  (vendor factory default; conf_exe copies it to /data/passwd.conf)"]
code += [f"{n + 1:>3}  {pw[n]}" for n in range(len(pw))]
code += ["", "# /customer/lighttpd/config/conf.d/auth_digest.conf"]
code += [f"{n + 1:>3}  {dg[n].rstrip()}" for n in [2, 3] + list(range(32, 43))]
code += ["", "# /customer/lighttpd/config/lighttpd.conf  (web server runs as root)"]
code += [f"{n + 1:>3}  {lp[n]}" for n in (66, 67)]
hl = [i + 1 for i, ln in enumerate(code) if re.search(
    r'username = "admin"|userpasswd = "admin"|userfile|authn_digest|cgi-bin/\(\?!|valid-user|server\.(username|groupname)', ln)]
shots.append(("3.png", "text", 1, hl, "conf_backup/passwd.conf (admin/admin), auth_digest.conf and "
                 "lighttpd.conf:67-68", code))

# ---- 4: Level-2 PoC transcript (vendor param.cgi under qemu-arm) --------------------------------
t = (EV / "poc_l2/transcript.txt").read_text().split("\n")
i0 = next(n for n, ln in enumerate(t) if ln.startswith("== 1."))
i1 = next(n for n, ln in enumerate(t) if "check_allow_upgrade.sh exit" in ln)
keep = [ln for ln in t[i0:i1 + 1] if not re.search(r"^(Cache-Control|Pragma|Content-Type|-- cat)", ln)]
code = ["# Level-2 PoC: unmodified vendor param.cgi + vendor busybox under qemu-arm 10.2.1 in a bwrap jail",
        "# (poc/l2_param_cgi.sh, 2026-12-29 05:34 CST; HTTP header lines trimmed; raw: emulation_evidence/poc_l2/)"] + keep
hl = [i + 1 for i, ln in enumerate(code) if re.search(
    r'Miss Match|\{"Response":\{"Result":"Success"\}\}|/dev/mtd_upgrade$|onvif_upgrade_flag$|inflating: dev/MBOOT|'
    r'inflating: etc/poc_marker|compatible_version_flag exist|exit 1   \(1 = upgrade allowed\)|'
    r"cannot access '/dev/mtd_upgrade'|/etc/poc_marker_B05-08$", ln)]
shots.append(("4_emulation.png", "text", 1, hl, "Emulation (Level 2): vendor param.cgi accepts the unsigned "
                 "attacker package - real output", code))

# ---- 5: full-system QEMU transcript --------------------------------------------------------------
fs = (EV / "poc_fullsystem/transcript.txt").read_text()
net = (EV / "netstat.txt").read_text().replace("\r", "").split("\n")
XML = re.compile(r'^<|www\.w3\.org|^\{|^ +<')
KEY = re.compile(r'^\d+ root.*(upgrade|lighttpd)|username = "admin"|userpasswd = "admin"')
code = ["# Full-system QEMU: qemu-system-arm 10.2.1 -M virt, cortex-a15, TCG, Debian vmlinuz-6.1.0-50-armmp",
        "#   + vendor initramfs (rootfs+miservice+customer+data_ext), vendor /sbin/init/rcS/vhd_start.sh",
        "# sources: emulation_evidence/poc_fullsystem/transcript.txt (2026-12-29 05:27 CST), netstat.txt (00:45 CST);",
        "#          tty noise and 401 HTML bodies removed, nonces abbreviated",
        ""]
hl = []
for title in ("guest> vendor processes", "guest> factory-default credential file",
              "[1] GET without credentials is refused", "[2] Digest admin:admin - variant std_noquery"):
    sec = [short_nonce(ln) for ln in section(fs, "===== " + title)
           if not ln.startswith(("# guest>", "--- Authorization", "Digest username="))
           and not XML.search(ln) and not NOISE.search(ln)]
    base = len(code)
    code += sec + [""]
    hl += [base + k + 1 for k, ln in enumerate(sec) if KEY.search(ln)]
code += ["===== guest netstat -lnt (earlier full-system run, 00:45 CST) ====="]
code += [ln.rstrip() for ln in net if ("lighttpd" in ln or "/upgrade" in ln) and ln.startswith("tcp")]
hl = sorted(set(hl + [len(code) - 2, len(code) - 1, len(code)]))
shots.append(("5_emulation.png", "text", 1, hl, "Emulation (full system): vendor lighttpd/upgrade daemon "
                 "up, factory-default passwd.conf, Digest challenge (long lines cut)", code))

# ---- render ------------------------------------------------------------------------------------
IMG.mkdir(exist_ok=True)
for name, lang, start, hl, title, code in shots:
    if lang == "text":                       # transcripts: over-long lines are cut (stated in the title)
        code = [ln if len(ln) <= 130 else ln[:126] + " ..." for ln in code]
    assert max(len(ln) for ln in code) <= 130, (name, max(len(ln) for ln in code))
    spec = {"output": str(IMG / name), "lang": lang, "start_line": start, "hl_lines": hl,
            "title": title, "code": "\n".join(code)}
    sp = RD / "poc" / ("_spec_" + name.replace(".png", ".json"))
    sp.write_text(json.dumps(spec, indent=1))
    res = subprocess.run([sys.executable, "-I", str(SHOT), str(sp)], capture_output=True, text=True)
    print(name, len(code), "lines", "hl", hl, "->", (res.stdout + res.stderr).strip()[-160:])
    sp.unlink()
for html in IMG.glob("*.html"):
    html.unlink()
