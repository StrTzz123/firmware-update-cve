#!/usr/bin/env python3
"""Merge the guest PoC transcript with the vendor Debug lines from the serial console and copy
the raw logs of a run into emulation_evidence/.

    make_transcripts.py <run dir> <emulation_evidence dir> <run name> gate|ota

<run dir>/poc.log        text written by poc.sh to the virtio-serial port "lab.poc"
<run dir>/console.log    guest serial console; fwcc/update print "[fw.sh]/[up.sh] ..." Debug lines
                         there, bracketed by poc.sh with "[lab-poc] BEGIN/END <name>" markers
Output (gate):
    <ev>/poc_gate_transcript.txt   sections [1]-[4]  (vendor gate verdicts) + poc_gate_hl.json
Output (ota):
    <ev>/poc_ota_transcript.txt    section [5]       (fwupd against the fake update server) + poc_ota_hl.json
Both:   <ev>/<run name>/           raw logs (poc.log, console.log, diag.log, http-*.raw, ...)
The transcripts only drop dd's "records in/out" chatter, collapse runs of blanks and fold long
lines; nothing is reworded.
"""
import json
import pathlib
import re
import shutil
import sys

WIDTH = 118
MARK = {
    "$ /usr/sbin/fwcc verify_signature /tmp/stale.img": ("fwcc-stale", "[exit="),
    "$ /usr/sbin/fwcc verify_signature /lab/poc/restamped.img": ("fwcc-restamped", "[exit="),
    "$ /usr/sbin/update /lab/poc/restamped.img": ("update-restamped", "[exit="),
    "$ fwupd -m 2 -u http://127.0.0.1:8090 -d": ("fwupd", "[fwupd exit="),
}
# vendor Debug lines that belong to the gate / to the update script. After `source fwcc` the update
# script uses fwcc's Debug(), hence "[fw.sh] Erasing/Writing ..." (other fwcc users such as the firmware's
# own fwupc print "[fw.sh] fwup_checked_after_boot ..." meanwhile and are dropped).
VENDOR = r"\[(fw\.sh\] (verify_linksys_header|Checksum Error|Fail : |Erasing|Writing)|up\.sh\] )"


def text(path):
    return path.read_bytes().decode("utf-8", "replace").replace("\r", "").split("\n")


def clean(line):
    """rstrip, collapse blank runs (cut pads short lines with spaces)."""
    return re.sub(r"^ console:", "    console:", re.sub(r"\s+", " ", line.rstrip()))


def console_block(console, name):
    """Vendor Debug lines between the BEGIN/END markers of one call."""
    out, inside = [], False
    for line in console:
        s = line.strip()
        if s == f"[lab-poc] BEGIN {name}":
            inside, out = True, []
            continue
        if inside and s == f"[lab-poc] END {name}":
            return out
        if inside and re.search(VENDOR, s):
            out.append(s[min(x for x in (s.find("[fw.sh]"), s.find("[up.sh]")) if x >= 0):].strip())
    return None


def wrap(line):
    if len(line) <= WIDTH:
        return [line]
    out, cur = [], ""
    for part in re.split(r"(?<= )", line):
        if len(cur) + len(part) > WIDTH and cur:
            out.append(cur.rstrip())
            cur = "        " + part
        else:
            cur += part
    return out + [cur.rstrip()]


def emit(ev, fname, lines):
    out = []
    for line in lines:
        if re.match(r"^\d+\+0 records (in|out)$", line.strip()):     # dd chatter (kept: "N bytes copied")
            continue
        out.extend(wrap(clean(line)))
    (ev / fname).write_text("\n".join(out) + "\n")
    return out


DROP = ("[fwupd]", "[fwupd] set_stateprogress: state 256+0 records in", "3, progress 43",
        "256+0 records in", "256+0 records out", "1+0 records in", "1+0 records out")
KEY = (r"^--- \[5\]", r"^\$ fwupd -m 2", r"^(>|<) (GET|HTTP)", r"^\s+HTTP/1\.1$", r"currVersion",
       r"ServerURI", r"FwUpdChecker_v2::success", r"\] (version|download_url|checksum|signed)[: ]",
       r"filename:|download location|set_download", r"uri_ |checksum_ |fullpath", r"Downloading",
       r"set_stateprogress: state 3, progress (1|100)$", r"59637760 / 59637760|59637504 bytes", r"MTD device|environment not",
       r"completionCallback|Image verification succeeded|name=_1|Flashing|\] Image:", r"QuitHandler|fwupd exit",
       r"console: .*success", r"^\d+s GET", r"=== LAB POC END")


def condense(lines):
    """OTA transcript only: fold repeated progress / wait lines; they carry no verdict.
    Rules: (1) empty "[fwupd]" debug lines, dd "records" lines and two fragments that fwupd and the
    fwcc child printed into one pipe at the same time are dropped; (2) a run of >=3 consecutive
    lines with the same 30-character prefix is replaced by its first line, an "[... k more lines
    of this kind omitted ...]" note and its last line."""
    out, i = [], 0
    lines = [l.rstrip() for l in lines if l.strip() not in DROP]
    while i < len(lines):
        l = lines[i]
        j = i + 1
        while j < len(lines) and lines[j] != "" and lines[j][:30] == l[:30]:
            j += 1
        if j - i >= 3:
            out += [l, f"    [... {j - i - 2} more lines of this kind omitted ...]", lines[j - 1]]
        else:
            out += lines[i:j]
        i = j
    return out


def keylines(full, width_max=135):
    """Excerpt of a transcript for the screenshot: every line matching KEY, wrapped lines joined
    again, prefixed with its line number in the full transcript (L<n>)."""
    joined, cur = [], None
    for n, l in enumerate(full, 1):
        if l.startswith("        ") and cur is not None:
            cur[1] = cur[1].rstrip() + " " + l.strip()
            continue
        cur = [n, l]
        joined.append(cur)
    out = []
    for n, l in joined:
        if any(re.search(k, l) for k in KEY):
            out.append(f"L{n:<4} {l.strip()}" if len(l.strip()) + 7 <= width_max else
                       f"L{n:<4} {l.strip()[:width_max - 12]} [...]")
    return out


def hl(lines, pats):
    return [i + 1 for i, l in enumerate(lines) if any(re.search(p, l) for p in pats)]


def main() -> int:
    run = pathlib.Path(sys.argv[1]).resolve()
    ev = pathlib.Path(sys.argv[2]).resolve()
    name, what = sys.argv[3], sys.argv[4]
    poc = text(run / "poc.log")
    console = text(run / "console.log")

    merged, pending = [], None
    for line in poc:
        key = line.strip()
        if key in MARK:
            pending = MARK[key]
        if pending and key.startswith(pending[1]):
            block = console_block(console, pending[0])
            merged.append(line)
            if block is None:
                merged.append("    console: (no END marker)")
            for b in block:
                merged.append(f"    console: {b}")
            pending = None
            continue
        merged.append(line)

    runlog = text(run / "run.log")
    http = next((l.split(" ", 1)[1] for l in runlog if "http-first" in l), "n/a")
    guest = next((l for l in merged if l.startswith("guest: ")), "")
    begin = next((i for i, l in enumerate(merged) if l.startswith("=== LAB POC BEGIN")), 0)
    end = next((i for i, l in enumerate(merged) if l.startswith("=== LAB POC END")), len(merged))
    s5 = next((i for i, l in enumerate(merged) if l.startswith("--- [5]")), len(merged))

    if what == "gate":
        lines = [f"B08-03 {name}: full-system QEMU, vendor rootfs booted with the vendor /sbin/init; guest-side",
                 f"transcript of poc.sh (virtio-serial lab.poc) merged with the vendor [fw.sh]/[up.sh] console lines.",
                 f"host probe at the same time: {http}", ""]
        lines += merged[begin:s5]
        lines.append("[section 5 of the PoC (fwupd against a fake update server): poc_ota_transcript.txt]")
        g = emit(ev, "poc_gate_transcript.txt", lines)
        (ev / "poc_gate_hl.json").write_text(json.dumps(hl(g, [
            r"No such file", r"^\[exit=1\]", r"^\[exit=2\]", r"Checksum Error", r"^\[exit=0\]",
            r"verify_linksys_header: success", r"(Erasing|Writing) kernel", r"flash_erase: error"])))
        print(f"poc_gate_transcript.txt: {len(g)} lines")
    else:
        lines = [f"B08-03 {name}: full-system QEMU, vendor rootfs booted with the vendor /sbin/init; {guest}",
                 "fwupd started by hand with the same arguments service_autofwup.sh:121 uses for a JNAP-supplied",
                 "update-server URL (fwupd -m ${UPDATEMODE} -u ${ALTSERVERURL}); fake server = busybox nc in the guest.",
                 "fwupd output streamed with -d (curl trace + vendor log), then the request log of the fake server.",
                 "Folded in this rendering: repeated download-progress / wait lines, dd 'records' lines, empty debug lines.", ""]
        lines += merged[s5:end] + ["=== LAB POC END ==="]
        lines = condense(lines)
        o = emit(ev, "poc_ota_transcript.txt", lines)
        k = ["B08-03 run4-ota - excerpt of emulation_evidence/poc_ota_transcript.txt (L<n> = line number there);",
             "separate boot of the same lab image as poc_gate_transcript.txt (vendor userland up, /etc/version 1.1.10.208526);",
             "download-progress and wait lines omitted here, the complete log is the transcript file.", ""]
        k += keylines(o)
        (ev / "poc_ota_keylines.txt").write_text("\n".join(k) + "\n")
        print(f"poc_ota_keylines.txt: {len(k)} lines")
        o = k
        (ev / "poc_ota_hl.json").write_text(json.dumps(hl(o, [
            r"\$ fwupd -m 2", r"> GET /api", r"ServerURI", r"download_url:http", r"checksum_ ",
            r"Downloading", r"59637760 / 59637760", r"Image verification succeeded", r"Flashing",
            r"\] Image:", r"console: .*success", r"GET /FW_"])))
        print(f"poc_ota_transcript.txt: {len(o)} lines")

    raw = ev / name
    raw.mkdir(exist_ok=True)
    for p in sorted(run.iterdir()):
        if p.is_file() and p.suffix in (".log", ".raw", ".argv", ".json", ".stderr"):
            shutil.copy2(p, raw / p.name)
    print(f"raw logs copied to {raw}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
