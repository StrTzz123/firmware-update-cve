#!/usr/bin/env python3
"""Render the screenshots of the B16-24 report with tools/shot/shot.py.

usage: python3 -I make_shots.py <rootfs> <evidence_dir> <report_dir>
  <rootfs>       unpacked firmware (poc/unpack_cramfs.py)      -> images 1, 2, 3
  <evidence_dir> poc/emu/evidence (transcripts of the VM run)  -> images 4, 5
  <report_dir>   report directory (image/*.png are written there)

Everything shown is read from the firmware binaries / the saved transcripts; the
only post-processing of transcripts is `tr -d '\\r'` and removal of the
`@@END_*@@` marker lines emitted by the lab shell driver.
"""
import hashlib, json, pathlib, re, subprocess, sys

rootfs, ev, R = (pathlib.Path(p).resolve() for p in sys.argv[1:4])
PY = sys.executable
HERE = pathlib.Path(__file__).resolve().parent
SHOT = pathlib.Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
SPECS = R / "_work" / "shots"
SEP = "; " + "." * 72


def disasm(elf, start, end, mode="thumb"):
    out = subprocess.run([PY, "-I", str(HERE.parent / "elf_thumb_disasm.py"), str(elf),
                          hex(start), hex(end), mode], capture_output=True, text=True, check=True)
    return out.stdout.splitlines()


def pick(lines, ranges):
    """Instruction lines whose address lies in one of the (lo, hi) ranges."""
    sel, last = [], None
    for line in lines:
        m = re.match(r"\s*(0x[0-9a-f]+):", line)
        if not m:
            continue
        a = int(m.group(1), 16)
        for rng in ranges:
            if rng[0] <= a <= rng[1]:
                if last is not None and last is not rng:
                    sel.append(SEP)
                sel.append(line.rstrip())
                last = rng
                break
    return sel


def cstrings(path, addrs):
    data = path.read_bytes()
    out = []
    for a in addrs:
        s = data[a:data.index(b"\0", a)].decode("ascii")
        out.append(f"  {a:#7x}: \"{s}\"")
    return out


def transcript(name):
    lines = (ev / "queue" / f"{name}.txt").read_text().split("\n")
    body = [l for l in lines[1:] if l.strip()]        # drop the "===== name [time] =====" line
    return body


def render(name, title, lines, marks):
    """marks: substrings; every line containing one gets a red box."""
    hl = [i + 1 for i, l in enumerate(lines) if any(m in l for m in marks)]
    assert hl, name
    for l in lines:
        assert len(l) <= 125, (name, len(l), l)
    SPECS.mkdir(parents=True, exist_ok=True)
    spec = SPECS / (name + ".json")
    spec.write_text(json.dumps({"output": str((R / "image" / name).resolve()), "lang": "text",
                                "start_line": 1, "hl_lines": hl, "title": title,
                                "code": "\n".join(lines) + "\n"}))
    subprocess.run([PY, str(SHOT), str(spec)], check=True, stdout=subprocess.DEVNULL)
    (R / "image" / name).with_suffix(".html").unlink(missing_ok=True)
    print(name, len(lines), "lines, boxed:", hl)


bas_upd = rootfs / "bin" / "bas_upd"

# ---- 1: updater configuration (no crypto anywhere: password + plain-HTTP URL + target partition)
cfg = disasm(bas_upd, 0x2820, 0x285a)
img1 = pick(cfg, [(0x2826, 0x2840)]) + [SEP, "; .rodata strings referenced above (bas_upd, file offset = vaddr):"]
img1 += cstrings(bas_upd, [0x2860, 0x288c, 0x28b0, 0x28bc, 0x28d0, 0x28d8])
img1 += [SEP, f"$ readelf -d bin/bas_upd | grep NEEDED      (no libcrypto / libssl; sha256 {hashlib.sha256(bas_upd.read_bytes()).hexdigest()[:16]}...)"]
img1 += [l.strip() for l in subprocess.run(["readelf", "-d", str(bas_upd)], capture_output=True,
                                            text=True).stdout.splitlines() if "NEEDED" in l]
render("1.png", "bin/bas_upd (ARM Thumb) 0x2826-0x2840 - updater configuration: plain-HTTP OTA URL, "
                "hard-coded ZIP password \"Sheej2hu\", target partition /dev/block/nande",
       img1, ['"http://192.168', '"Sheej2hu"', "bl       #0x5874", "/dev/block/nande", "no libcrypto"])

# ---- 2: the only "verification": open the archive member with the password, read it (CRC-32), print OK
chk = disasm(bas_upd, 0x8930, 0x8b70)
img2 = pick(chk, [(0x89de, 0x89f8), (0x8a1e, 0x8a64), (0x8a78, 0x8a92), (0x8ae0, 0x8afa), (0x8aba, 0x8ac2)])
render("2.png", "bin/bas_upd (ARM Thumb) 0x89de-0x8ac2 - \"check\" handler: '.img' member test, "
                "open member with the stored password, minizip CRC-32 read, then \"OK\"",
       img2, ['".img"', "#0x67", "bl       #0x4b64", "check: '%s'", "bl       #0x4b7a", "crc error", '"OK"', "movs     r0, #0"])

# ---- 3: OTA metadata of the shipped firmware + the vendor's real OTA package opened with that password
vj = (rootfs / "bin" / "version.json").read_text().splitlines()
img3 = ["; firmware bin/version.json - lines 3, 5 and 27 of the file (device_model, version, url_address)"]
img3 += [f"{i + 1}: {l}" for i, l in enumerate(vj) if '"device_model"' in l or '"version"' in l or "url_address" in l]
img3 += [SEP, "$ 7z l -slt vendor-ota.img   (the vendor package named in url_address, saved as vendor-ota.img; fetched over plain HTTP)"]
img3 += [l for l in (ev / "vendor-ota-package.txt").read_text().splitlines() if l.startswith(("Path", "Size", "Encrypted", "CRC", "Method"))]
img3 += [SEP, "$ python3 -I -c 'zipfile.ZipFile(...).read(member, pwd=...)'   (password taken from bas_upd + 0x28d8)"]
img3 += [l for l in (ev / "vendor-ota-package.txt").read_text().splitlines()
         if l.startswith("password '") or l.startswith("    sha256")]
img3 += [SEP, "sha256 of the audited firmware file: e5861be31524656b3a4c9183466fe9301b22a9624de9091fc08bf0c0fbc2cb09"]
render("3.png", "bin/version.json (url_address) and the vendor OTA package av-04sd-3.14.2-ota.img: "
                "plain-HTTP download, ZipCrypto with the hard-coded password, no signature",
       img3, ["url_address", "Encrypted = +", "Method = ZipCrypto", "OPENED", "sha256 of the audited"])

# ---- 4: emulation - bas_upd check on the genuine and on the attacker package
img4 = ["; Emulated BAS-IP AV-04SD 3.14.2 (qemu-system-arm virt, Debian 6.1 armmp kernel, unmodified vendor /dnake",
        "; userland; bas_upd sha256 da26d5e1b68c552cb197ca17482a72960333583d15b86253a1e4c26316b9df87).",
        "; Vendor updater run from the lab shell exactly as the web backend drives it: cwd /dnake/data,",
        "; work dir /dnake/data/update. Transcripts of poc/emu/evidence/queue/0*-*.txt, 20-B2-updfile.txt."]
for name in ("0V-V", "0A-A", "0B-B", "0P-P", "0S-S"):
    img4 += [SEP] + transcript(name)
b2 = transcript("20-B2-updfile")
img4 += [SEP, "; (inline lab-shell script, transcript 20-B2-updfile.txt; only the result lines are shown)"] \
       + [l for l in b2 if l.startswith("== [B2] $ bas_upd check")] + [l for l in b2 if l.startswith("[rc=")][:1]
render("4_emulation.png", "Emulation (full-system QEMU, armhf): vendor bas_upd 'check' - genuine package, attacker package, "
                "tampered payload, wrong password, no '.img' suffix",
       img4, ["[rc=34]", "[rc=2]", "[rc=1]", "check: 'version.json'", "OK", "1 byte of the version.json"])

# ---- 5: emulation - full OTA flow against a rogue update server (plain HTTP) + vendor web UI alive
d = transcript("10-D")
web = (ev / "web-root.http").read_text(errors="replace").split("\n")
index = (rootfs / "http" / "index.html").read_bytes()
body = (ev / "web-root.http").read_bytes().replace(b"\r\n", b"\n").split(b"\n\n", 1)[1].strip()
zeros = hashlib.sha256(bytes(16600000)).hexdigest()          # the reset (all-zero) stand-in partition
after = next(l for l in d if l.startswith("== after:")).split()[-1]
procs = transcript("07-procs")
img5 = ["; Same VM (guest 192.168.1.90; only 127.0.0.1:<port> -> guest:80 / :5555 forwarded, restrict=on):",
        "; vendor processes up:"] + [l for l in procs if "LISTEN" in l]
img5 += [l.strip() for l in procs if re.match(r"\s+\d+ (monitor|desktop|upgrade|dnake_nvs)$", l)]
img5 += [SEP, "$ curl -q --noproxy '*' --http1.1 -i http://127.0.0.1:57679/     (host -> guest:80, vendor 'desktop')"]
img5 += [l for l in web[:5] if l.strip()]
img5 += [f"; body: {len(body)} bytes, <title>Panel web interface</title>, identical to firmware http/index.html: {body == index}"]
img5 += [SEP] + [l for l in d if l.strip()]
img5 += [f"; (the 110 NUL bytes dumped from the start of /dev/block/nande were removed here; its sha256 after the run",
        f";  equals the sha256 of 16,600,000 zero bytes, i.e. the partition was not written: {after == zeros})"]
render("5_emulation.png", "Emulation (full-system QEMU, armhf): bas_upd update http://<rogue>/version.json - plain-HTTP download "
                "of the attacker package, check OK; flash step not reached (rc=2)",
       img5, ["HTTP/1.1 200 OK", "identical to firmware", "bas_upd update http", "ver 9.99.99", "/dnake/bin/curl", "check: 'version.json'",
              "OK", "url:/version.json", "url:/poc-ota.img", "[rc=2]", "after:  /dev/block/nande"])
