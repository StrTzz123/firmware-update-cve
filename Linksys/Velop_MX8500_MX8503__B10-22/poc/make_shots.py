#!/usr/bin/env python3
"""Render the screenshots of the B10-22 report with tools/shot/shot.py.

    python3 -I poc/make_shots.py --rootfs <extracted ubifs root> --evidence <emulation_evidence dir> \
                                 --images <report_dir>/image [--only static,emulation]

Images 1-3 are cut verbatim from the extracted vendor rootfs / fwupd ELF (line
numbers = file lines), images 4-5 from the captured emulation transcripts.
"""
import argparse
import json
import pathlib
import re
import struct
import subprocess
import sys

SHOT = pathlib.Path("~/FirmwareUpdateAudit/tools/shot/shot.py").expanduser()


def lines_of(path: pathlib.Path, first: int, last: int) -> str:
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    return "\n".join(lines[first - 1:last]) + "\n"


def shot(image_dir: pathlib.Path, name: str, title: str, code: str, lang: str,
         start_line: int = 1, hl=None):
    for i, line in enumerate(code.split("\n")):
        assert len(line) <= 118, f"{name}: line {start_line + i} is {len(line)} chars"
    out = image_dir.resolve() / name
    html = out.with_suffix(".html")
    spec = {"output": str(out), "lang": lang, "start_line": start_line,
            "hl_lines": hl or [], "title": title, "code": code}
    spec_path = out.with_suffix(".json")
    spec_path.write_text(json.dumps(spec, ensure_ascii=False))
    for p in (html, out):
        if p.exists():
            p.unlink()
    r = subprocess.run([sys.executable, "-I", str(SHOT), str(spec_path)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=240)
    print(f"{name}: {(r.stdout.strip().splitlines() or [''])[-1]} rc={r.returncode}", flush=True)
    html.unlink(missing_ok=True)
    spec_path.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        raise SystemExit(f"shot failed: {name}\n{r.stdout}")


def fwupd_listing(root: pathlib.Path, start=0x1DF30, end=0x1DF68) -> str:
    """ARM (capstone) listing of the shell-out in usr/sbin/fwupd, literal pool resolved."""
    import capstone
    data = (root / "usr/sbin/fwupd").read_bytes()
    phoff, phentsize, phnum = struct.unpack_from("<I", data, 28)[0], struct.unpack_from("<H", data, 42)[0], struct.unpack_from("<H", data, 44)[0]
    segs = [struct.unpack_from("<8I", data, phoff + i * phentsize) for i in range(phnum)]
    segs = [(p[2], p[1], p[4]) for p in segs if p[0] == 1]

    def off(va):
        for v, o, s in segs:
            if v <= va < v + s:
                return va - v + o
        raise ValueError(hex(va))

    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    out = ["; ---- usr/sbin/fwupd  VA 0x%x-0x%x (ARM mode; file offset = VA - 0x%x)  download verified? ----" % (start, end, 0x10000)]
    for ins in md.disasm(data[off(start):off(end)], start):
        note = ""
        m = re.search(r"pc, #(-?0x[0-9a-f]+)", ins.op_str)
        if m and ins.mnemonic.startswith("ldr"):
            pool = ins.address + 8 + int(m.group(1), 16)
            word = struct.unpack_from("<I", data, off(pool))[0]
            note = "; [%s] = 0x%x" % ("0x%x" % pool, word)
            try:
                o = off(word)
                s = data[o:data.index(b"\0", o)].decode("latin1")
                if s and all(32 <= ord(c) < 127 for c in s):
                    note += '  "%s"' % s
            except Exception:
                pass
        out.append("%08x  %-7s %-34s %s" % (ins.address, ins.mnemonic, ins.op_str, note))
    return "\n".join(out) + "\n"


def console_lines(ev: pathlib.Path, first: str, last: str):
    """[POC] / fw.sh lines of the serial console between two markers (CR stripped)."""
    text = (ev / "console.log").read_text(encoding="utf-8", errors="replace").replace("\r", "")
    a = text.index(first)
    b = text.index(last, a + 1) if last else len(text)
    keep = re.compile(r"^(\[POC\]|\+\+\+POC|\[fw\.sh\])")
    return [l for l in text[a:b].split("\n") if keep.match(l)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--evidence", required=True, help="emulation_evidence/report_run directory")
    ap.add_argument("--images", required=True)
    ap.add_argument("--only", default="static,emulation")
    a = ap.parse_args()
    root, ev, img = pathlib.Path(a.rootfs).resolve(), pathlib.Path(a.evidence).resolve(), pathlib.Path(a.images).resolve()
    img.mkdir(parents=True, exist_ok=True)

    if "static" in a.only:
        fwcc = root / "usr/sbin/fwcc"
        shot(img, "1.png",
             "usr/sbin/fwcc:15-65  verify_linksys_header(): '.LINKSYS.' magic (26-31) and POSIX cksum (47-54) "
             "are the only checks; sign_type/signer parsed but never tested; SKU check commented out (56-62)",
             lines_of(fwcc, 15, 65), "bash", 15, [[26, 31], [40, 42], [47, 54], [56, 62]])
        code = lines_of(fwcc, 255, 293).rstrip("\n") + "\n\n" + fwupd_listing(root).rstrip("\n") + "\n"
        lst = code.split("\n")
        hl2 = [255 + i for i, l in enumerate(lst) if re.search(r"1df44|1df50", l) or re.search(r"^0001df(5[4-9a-f]|6[0-4]) ", l)]
        shot(img, "2.png",
             "usr/sbin/fwcc:255-293  verify_signature(): no /etc/fwcaps.sig in this build -> verify_linksys_header; "
             "fwupd 0x1df30-0x1df64: system(\"/usr/sbin/fwcc verify_signature <file> > /dev/null\"), exit code checked",
             code, "text", 255, [[264, 270], 287, 289] + hl2)
        shot(img, "3.png",
             "usr/sbin/update_slave:163-176  mesh child node: firmware image pulled from the master over plain HTTP "
             "(SERVER_CACHE = master::ip + /cache, :11) and handed to 'fwupd -m 2 -U <url>'",
             lines_of(root / "usr/sbin/update_slave", 163, 176), "bash", 163, [[174, 174], [176, 176]])
        shot(img, "4.png",
             "usr/local/lib/lua/5.1/firmwareupdate.lua:212-236  updateNow(): admin-supplied updateServerURL with "
             "plain 'http:' accepted and stored as fwup_altserver_uri (-> 'fwupd -m N -u <url>')",
             lines_of(root / "usr/local/lib/lua/5.1/firmwareupdate.lua", 212, 236), "lua", 212, [[223, 231], [235, 235]])

    if "emulation" in a.only:
        run = json.loads((ev / "run.json").read_text())
        qcmd = (ev / "qemu-command.txt").read_text().split()

        def opt(name):
            return qcmd[qcmd.index(name) + 1]
        head = ["$ qemu-system-arm -M %s -cpu %s -accel tcg -m %s -smp %s -kernel vmlinuz-6.1.0-50-armmp" % (
                    opt("-machine"), opt("-cpu"), opt("-m"), opt("-smp")),
                "    -initrd <vendor UBIFS rootfs as initramfs + /lab/poc> -append 'rdinit=/lab/init ...'",
                "    -netdev user,restrict=on,...,hostfwd=tcp:127.0.0.1:%d-192.168.1.1:80   (serial console log)" % run["host_port"],
                "[POC] %s  QEMU pid %d, /lab/init at +%ss, GET / 200 at +%ss" % (
                    run["start"][:19].replace("T", " "), run["pid"], run["milestones"]["Run /lab/init"][0], run["first_http_200_at_s"])]
        gate = head + console_lines(ev, "+++POC 0 env+++", "+++POC B1")
        gate = [l for l in gate if not l.startswith("[POC] uname")]
        hl = [i + 1 for i, l in enumerate(gate) if re.search(r"exit code = [02]$|trailer\[0:64\]|/etc/version inside|cksum over|md5sum", l)]
        (ev / "poc_gate_transcript.txt").write_text("\n".join(gate) + "\n")
        shot(img, "5_emulation.png",
             "Full-system QEMU, vendor userland 1.0.11.208937: vendor 'fwcc verify_signature' rejects the forged image "
             "only while the checksum is stale, accepts it (exit 0) after re-stamping 8 trailer bytes - poc_gate_transcript.txt",
             "\n".join(gate) + "\n", "text", 1, hl)
        text = (ev / "console.log").read_text(encoding="utf-8", errors="replace").replace("\r", "")
        a0 = text.index("+++POC B1"); b0 = text.index("+++POC DONE+++", a0)
        lines = text[a0:b0].split("\n")
        picks = [  # (pattern, max chars) - first match at/after the previous pick keeps the console order
            (r"^\[POC\] HEAD /FW_", 118), (r"^\[POC\] GET /api/v2/fw/update", 118), (r"^\+\+\+POC B2", 118),
            (r"^\[POC\] fwupd -U exit", 118), (r"\* Could not resolve: update1", 118), (r"ERROR: Connecting server", 118),
            (r"^\+\+\+POC B3", 118), (r"ServerURI: http://127", 118), (r"^\[fwupd\]\s+version:1", 118),
            (r"^\[fwupd\]\s+download_url:", 118), (r"^\[fwupd\]\s+signed: false", 118),
            (r"^\[fwupd\]\s+filename:_1", 118), (r"^\[fwupd\]\s+fullpath", 118), (r"^\[fwupd\]\s+Downloading", 118),
            (r"^\[fwupd\]\s+\d+ / \d+\s*$", 118), (r"Image verification succeeded", 118), (r"^\[fwupd\]\s+name=_1", 118), (r"^\[fwupd\]\s+Flashing", 118),
            (r"^\[fwupd\]\s+Image: ", 118), (r"QuitHandler", 118), (r"^\[POC\] fwupd -u exit", 118),
            (r"^    > GET /api", 118), (r"^    < HTTP/1.1 200", 118), (r"^    < Content-Length", 118)]
        ota = head[:1]
        pos = 0
        for pat, mx in picks:
            for i in range(pos, len(lines)):
                if re.search(pat, lines[i]):
                    ota.append(lines[i].rstrip()[:mx]); pos = i + 1
                    break
            else:
                ota.append("(line not found: %s)" % pat)
        b3 = next(i for i, l in enumerate(lines) if l.startswith("+++POC B3"))
        fwsh = next((l for l in lines[b3:] if l.startswith("[fw.sh] verify_linksys_header: success")), None)
        # fwcc writes straight to /dev/console, fwupd's stdout was block-buffered: insert it before fwupd's own verdict
        k = next(i for i, l in enumerate(ota) if "Image verification succeeded" in l)
        ota.insert(k, fwsh or "(fwcc line not found)")
        for s_ in run["samples"]:
            if s_["label"] == "upgrade-page" or ((s_["label"].startswith("root-") or s_["label"].startswith("jnap")) and s_["status"].startswith("HTTP/1.1 200")):
                ota.append("$ %s   -> %s" % (s_["request"], s_["status"] or s_.get("error", "")))
        jf = sorted(ev.glob("jnap-unauth-*.http"))
        jn = jf[-1].read_bytes().replace(b"\r\n", b"\n").decode("latin1") if jf else b""
        body = " ".join(jn.split("\n\n", 1)[1].split()) if "\n\n" in jn else "(no response captured)"
        ota[-1] = ota[-1].split("   -> ")[0] + "   -> " + body[:100]
        hl2 = [i + 1 for i, l in enumerate(ota) if re.search(r"exit code = 0$|HTTP/1.1 200|succeeded|Flashing|> GET /|_Error|64356352 / 64356352", l)]
        (ev / "poc_ota_keylines.txt").write_text("\n".join(ota) + "\n")
        shot(img, "6_emulation.png",
             "Full-system QEMU: vendor 'fwupd -m 2 -u http://127.0.0.1:8090 -d' (service_autofwup.sh:121 form) - forged image "
             "fetched over plaintext HTTP from the attacker's server and accepted; firmware lighttpd / JNAP answers - poc_ota_keylines.txt",
             "\n".join(ota) + "\n", "text", 1, hl2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
