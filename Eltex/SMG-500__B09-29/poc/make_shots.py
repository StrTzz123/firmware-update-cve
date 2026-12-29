#!/usr/bin/env python3
"""Render the B09-29 report screenshots (tools/shot/shot.py) from the real firmware and the saved lab transcripts.

image/1.png            vendor /usr/local/scripts/test_firmware, the MD5 gate and what it unlocks   (real file lines)
image/2.png            vendor /etc/init.d/rc.params, the payload installer run as root at every boot (real file lines)
image/3.png            static evidence: defaults and command strings found in the extracted firmware
image/4_emulation.png  guest transcript, boot 1: forged package rejected / accepted by the unmodified vendor script
image/5_emulation.png  guest transcript, boot 2: what the forged update left behind (+ vendor web probe of the lab)

usage: make_shots.py <firmware.bin> <report_dir>      (reads emulation_evidence/poc-run/, writes image/*.png)
"""
import gzip, hashlib, io, json, re, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

fw, rep = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
img, ev = rep / "image", rep / "emulation_evidence"
shot = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
tmp = Path(tempfile.mkdtemp(prefix="_shots_", dir=rep))


def copy_gz(src, dst):
    with gzip.open(src, "rb") as a, open(dst, "wb") as b:
        shutil.copyfileobj(a, b)


try:
    copy_gz(fw, tmp / "layer.tar")
    with tarfile.open(tmp / "layer.tar") as t:
        for m in t.getmembers():
            if m.isfile():
                p = tmp / "pkg" / Path(m.name).name
                p.parent.mkdir(exist_ok=True)
                p.write_bytes(t.extractfile(m).read())
    image = tmp / "pkg"
    (tmp / "initrd.gz").write_bytes((image / "smg500_initrd").read_bytes()[64:])
    copy_gz(tmp / "initrd.gz", tmp / "root.ext2")
    copy_gz(image / "smg500_fs", tmp / "fs.tar")

    def rfile(path):
        return subprocess.run(["debugfs", "-R", "cat " + path, str(tmp / "root.ext2")], capture_output=True, check=True).stdout

    def member(name):
        with tarfile.open(tmp / "fs.tar") as t:
            return t.extractfile("./fs/" + name).read()

    def lines(path, a, b):
        return rfile(path).decode("latin1").split("\n")[a - 1:b]

    def off(data, needle):
        return ", ".join(f"{m.start():#x}" for m in re.finditer(re.escape(needle.encode()), data)) or "NOT FOUND"

    def spec(name, title, code, lang, start=1, hl=()):
        out = img / name
        s = tmp / (name + ".json")
        s.write_text(json.dumps({"output": str(out), "lang": lang, "start_line": start, "hl_lines": list(hl), "title": title,
                                 "code": "\n".join(code) + "\n"}))
        r = subprocess.run([sys.executable, shot, str(s)], capture_output=True, text=True, timeout=180)
        print(name, "->", (r.stdout + r.stderr).strip().splitlines()[-1][:120], "max line", max(len(x) for x in code))
        html = out.with_suffix(".html")
        if html.exists():
            html.unlink()

    # ---- 1: the gate ---------------------------------------------------------------------------------------------
    code = lines("/usr/local/scripts/test_firmware", 145, 181)
    spec("1.png", "/usr/local/scripts/test_firmware:145-181 (initrd of smg500_firmware_3.20.5.4900.bin) - the only check "
                   "before the image is written", code, "bash", 145, [[145, 150], 175, 176])
    # ---- 2: persistence ------------------------------------------------------------------------------------------
    code = lines("/etc/init.d/rc.params", 1, 19)
    spec("2.png", "/etc/init.d/rc.params:1-19 - the installer inside the update payload runs as root at every boot",
         code, "bash", 1, [[5, 11], [13, 19]])

    # ---- 3: static evidence --------------------------------------------------------------------------------------
    snmpd, netd, webs = member("snmpd"), member("networkd"), member("webspp")
    cfg = rfile("/etc/config/cfg.yaml").decode("latin1").split("\n")
    txt = [
        "$ gzip -dc smg500_firmware_3.20.5.4900.bin | tar -xf - ; tar -xzf image/smg500_fs ; debugfs -R 'cat <path>' <initrd ext2>",
        "--- initrd:/etc/config/snmpd.conf lines 4-5 (factory default communities) ---",
        "  L4  " + lines("/etc/config/snmpd.conf", 4, 5)[0],
        "  L5  " + lines("/etc/config/snmpd.conf", 4, 5)[1],
        "--- initrd:/etc/inittab line 52 ---",
        "  " + [l for l in rfile("/etc/inittab").decode("latin1").split("\n") if "snmpd" in l][0],
        "--- fs/snmpd  sha256 " + hashlib.sha256(snmpd).hexdigest() + " ---",
        "  " + off(snmpd, "Usage: SET value 'file_name_at_tftpboot_without_space tftp_ip_addr'") + "  'Usage: SET value "
        "'file_name_at_tftpboot_without_space tftp_ip_addr'",
        "  " + off(snmpd, "/tmp/firmware/fw_copy_XXXXXX") + "  '/tmp/firmware/fw_copy_XXXXXX'",
        "  " + off(snmpd, "tftp -g -r %s -l %s %s") + "  'tftp -g -r %s -l %s %s'",
        "  " + off(snmpd, "/usr/local/scripts/test_firmware") + "  '/usr/local/scripts/test_firmware'",
        "  " + off(snmpd, "reboot -f") + "  'reboot -f'",
        "--- fs/networkd  sha256 " + hashlib.sha256(netd).hexdigest() + " ---",
    ]
    for s in ("wget %s --no-check-certificate https://%s/%s -O /tmp/firmware/firmware.tar.gz",
              "/usr/local/scripts/get_firmware tftp %s %s", "/usr/local/scripts/get_firmware ftp %s %s %s %s",
              "catch DHCP 66/67/43 options: server '%s', bootfile '%s', ecs '%s'",
              "stop processing 66/67/43 options. auto update disabled"):
        txt.append("  " + off(netd, s) + "  '" + s + "'")
    txt.append("--- initrd:/etc/config/cfg.yaml lines 3175-3183 (AutoUpdate, factory default) ---")
    for i in range(3175, 3184):
        txt.append(f"  L{i}  {cfg[i - 1]}")
    txt.append("--- fs/webspp  sha256 " + hashlib.sha256(webs).hexdigest() + " ---")
    for s in ("mkdir /tmp/firmware", "/tmp/firmware/firmware.tar.gz", "/usr/local/scripts/test_firmware backup",
              "/usr/local/scripts/test_firmware"):
        txt.append("  " + off(webs, s) + "  '" + s + "'")
    hl = [i + 1 for i, l in enumerate(txt) if "rwcommunity" in l or "no-check-certificate" in l or "enable: yes" in l
          or "tftp -g" in l or "inittab line" in l or "test_firmware'" in l]
    spec("3.png", "Static evidence: factory defaults and update command strings (file offsets) in the extracted firmware",
         txt, "text", 1, hl)


    def transcript(name, keep_from=None, keep_to=None):
        raw = (ev / "poc-run" / name / "observer.log").read_bytes().replace(b"\r", b"").decode("latin1")
        ls = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in raw.split("\n")]
        while ls and not ls[0].strip():
            ls.pop(0)
        while ls and not ls[-1].strip():
            ls.pop()
        if keep_from is not None:
            ls = ls[keep_from:keep_to]
        return ls


    def idx(ls, *needles):
        return [i + 1 for i, l in enumerate(ls) if any(n in l for n in needles)]

    # ---- 4: boot 1 -----------------------------------------------------------------------------------------------
    t1 = transcript("boot1")
    head = ["[lab] guest hook output, boot 1 (vendor kernel 4.4.52 + vendor initrd, qemu-system-aarch64 virt, eMMC stand-in)",
            "[lab] /usr/local/scripts/test_firmware is the unmodified vendor script (md5 f7eff79622604aacd1168e813ea6a96f)"]
    spec("4_emulation.png", "Emulation boot 1: vendor test_firmware on the forged package - control (vendor hash) vs attack "
                            "(recomputed hash)", head + t1, "text", 1,
         [i + len(head) for i in idx(t1, "Bad Hash", "case 1 exit code", "Hash correct", "Firmware installed",
                                 "case 2 exit code")])
    # ---- 5: boot 2 -----------------------------------------------------------------------------------------------
    t2 = transcript("boot2")
    web = (ev / "lab-web.log").read_text().split("\n")
    web = [l for l in web if "'status'" in l or "QEMU started" in l]
    head2 = ["[lab] guest hook output, boot 2: the VM restarted on the same eMMC stand-in (qcow2 overlay kept between boots)"]
    tail = ["[Codex pass, emulation_evidence/lab-web.log: the same lab reached from the host through the vendor web server]"] + web
    spec("5_emulation.png", "Emulation boot 2: the attacker-modified installer ran as root through rc.params; vendor web server "
                            "still up", head2 + t2 + tail, "text", 1,
         [i + 1 + len(head2) for i, l in enumerate(t2) if "ATTACKER_MARKER content" in l] +
         [len(head2) + len(t2) + 2 + i for i, l in enumerate(web) if "login" in l])
finally:
    shutil.rmtree(tmp)
print("images:", sorted(p.name for p in img.iterdir()))
