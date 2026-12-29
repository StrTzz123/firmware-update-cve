#!/usr/bin/env python3
"""Render the report screenshots (image/1..5) with tools/shot/shot.py from REAL data:
  - image/1..3.png : objdump excerpts of the vendor /usr/local/bin/upgraded (extracted from the
                     firmware's ext2 rootfs image with debugfs), string immediates annotated;
  - image/4_emulation.png / 5_emulation.png : guest serial log (ttyS1) + host session transcript of
                     the PoC runs produced by poc/emu/run_vm.py.
usage: make_shots.py --upgraded <extracted usr/local/bin/upgraded> --run-forged <runB dir>
                     --run-stale <runA dir> --image <report_dir>/image
"""
import argparse
import re
import struct
import subprocess
from pathlib import Path

SHOT = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
BASE = 0x400000


def load(path):
    elf = Path(path).read_bytes()
    phoff = struct.unpack_from("<Q", elf, 0x20)[0]
    phentsize, phnum = struct.unpack_from("<HH", elf, 0x36)
    segs = []
    for i in range(phnum):
        p = phoff + i * phentsize
        p_type, p_flags, p_off, p_va, p_pa, p_filesz = struct.unpack_from("<IIQQQQ", elf, p)
        if p_type == 1:
            segs.append((p_va, p_filesz, p_off))
    return elf, segs


def cstr(elf, segs, va):
    for p_va, p_filesz, p_off in segs:
        if p_va <= va < p_va + p_filesz:
            off = va - p_va + p_off
            end = elf.find(b"\0", off, off + 100)
            if end < 0:
                return None
            s = elf[off:end]
            if not s:
                return '""'
            ok = sum(1 for c in s if 32 <= c < 127) / len(s)
            return repr(s.decode("latin-1")) if ok > 0.9 else None
    return None


def excerpt(upgraded, start, end, note=""):
    """objdump lines for [start, end) with rodata strings annotated."""
    out = subprocess.run(["objdump", "-d", "--no-show-raw-insn", f"--start-address={start:#x}",
                          f"--stop-address={end:#x}", str(upgraded)], capture_output=True, text=True).stdout
    elf, segs = load(upgraded)
    lines = [f"; ---- {Path(upgraded).name} @ {start:#x}-{end:#x} {note}".rstrip()]
    for line in out.splitlines():
        m = re.match(r"\s+([0-9a-f]+):\t(.*)", line)
        if not m:
            continue
        addr, ins = int(m.group(1), 16), m.group(2).strip()
        ann = ""
        mm = re.search(r"\$0x([0-9a-f]{6,}),%", ins)
        if mm:
            s = cstr(elf, segs, int(mm.group(1), 16))
            if s:
                ann = f"   ; {s}"
        lines.append(f" {addr:x}:\t{ins}{ann}")
    return lines


def clean(p):
    t = Path(p).read_bytes().replace(b"\r", b"").decode("latin-1")
    return [re.sub(r"\x1b\[[0-9;]*m", "", l).rstrip() for l in t.split("\n")]


def shot(out, title, lines, lang, hl, start=1):
    hl = [h for h in hl if not lines[h - 1].lstrip().startswith((";", "#"))]   # never box editorial notes
    hl = [h - start + 1 for h in hl]
    spec = {"output": str(out), "lang": lang, "title": title, "code": "\n".join(lines),
            "start_line": start, "hl_lines": hl}
    out = Path(out).resolve()
    spec["output"] = str(out)
    import os
    if os.environ.get("SHOT_DEBUG"):
        for h in sorted(set(hl)):
            print(f"  HL {start + h - 1}: {lines[h - 1][:100]}")
    sp = out.with_suffix(".json")
    sp.write_text(__import__("json").dumps(spec, indent=1))
    subprocess.run(["python3", SHOT, str(sp)], check=True)
    sp.unlink()
    out.with_suffix(".html").unlink(missing_ok=True)      # shot.py leaves it next to the png
    print("wrote", out, len(lines), "lines")


def short(line):
    """'reply <64 hex digits>' -> decoded header fields of the 32-byte reply (same data, shorter)."""
    m = re.search(r"reply ([0-9a-f]{64})", line)
    if m:
        r = bytes.fromhex(m.group(1))
        tag = r[9:14].split(b"\0")[0].decode("latin-1")
        line = line.replace(m.group(0), "reply [cmd]=%#04x [8]=%d %s[0x18]=%d" % (
            r[0], r[8], ("[9:14]=%r " % tag) if r[0] == 0xBA else "[9]=%d " % r[9], r[0x18]))
    return line.replace("[login ", "[").replace("] reply", "] reply")


def between(lines, first, last, include_last=True):
    i = next(n for n, l in enumerate(lines) if first in l)
    j = next(n for n, l in enumerate(lines) if n > i and last in l)
    return lines[i:j + 1] if include_last else lines[i:j]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upgraded", required=True)
    ap.add_argument("--run-forged", required=True)
    ap.add_argument("--run-stale", required=True)
    ap.add_argument("--image", required=True)
    a = ap.parse_args()
    img = Path(a.image)
    img.mkdir(parents=True, exist_ok=True)
    U = a.upgraded

    # 1) GetHeader: magic {DHI7, PKI7} + key-less CRC-32 over the payload
    l1 = (excerpt(U, 0x40F0B7, 0x40F0FB, "GetHeader: magic check, accepts DHI7 or PKI7")
          + ["; ... (prints the header fields) ..."]
          + excerpt(U, 0x40F100, 0x40F13D, "CRC-32 table loop over payload [0x3BC, size); crc starts at 0, no key")
          + ["; ... (per-item CRC bookkeeping, result not evaluated) ..."]
          + excerpt(U, 0x40F181, 0x40F1BB, "compare with header+0x2A4: the only integrity decision"))
    h1 = [n for n, l in enumerate(l1, 1) if any(k in l for k in (
        "cmpw   $0x3749", "xor    %r9d,%r9d", "xor    0x51a0d0", "cmp    %eax,%r9d", "0xfffffffc"))]
    shot(img / "1.png", "/usr/local/bin/upgraded (sha256 0bf90f6b...) GetHeader 0x40f0b7-0x40f1bb: "
         "magic + unkeyed CRC-32 are the only checks of an update package", l1, "text", h1)

    # 2) upgradeV: package-supplied extended_script.sh written to /tmp and executed
    l2 = (excerpt(U, 0x40DD61, 0x40DD6A, "upgradeV: header+0x2AC == need_check_script")
          + ["; ... (setup of the item loop, skipped when a script is requested) ..."]
          + excerpt(U, 0x40DDC6, 0x40DDFA, "open(header+0x2B8 path, O_RDWR|O_CREAT|O_TRUNC, 0777)")
          + ["; ... (error path) ..."]
          + excerpt(U, 0x40DE21, 0x40DE41, "write(fd, package + header+0x2B0, header+0x2B4)")
          + ["; ..."]
          + excerpt(U, 0x40DE70, 0x40DE98, "close(); snprintf(cmd, 128, \"%s > /tmp/script_result\", path)")
          + ["; ..."]
          + excerpt(U, 0x40DEBD, 0x40DEC9, "system(cmd)  (0x416992 = glibc system)"))
    h2 = [n for n, l in enumerate(l2, 1) if any(k in l for k in (
        "0x2ac(%rbp)", "lea    0x2b8(%rbp)", "mov    $0x242", "mov    $0x1ff", "call   0x4660d0",
        "0x2b0(%rbp)", "0x2b4(%rbp)", "call   0x465850", "script_result", "call   0x416992"))]
    shot(img / "2.png", "/usr/local/bin/upgraded upgradeV 0x40dd61-0x40dec9: the package's "
         "/tmp/extended_script.sh is created with mode 0777 and passed to system()", l2, "text", h2)

    # 3) item handling: kernel path whitelist vs. unchecked item.path for bin/dom_*/bios
    l3 = (excerpt(U, 0x40DF91, 0x40DFB6, "item i: type at header+0x64+i*0x128")
          + excerpt(U, 0x40DFB6, 0x40DFE1, "type 'kernel': path must equal /mnt/dom_bin/bzImage ...")
          + excerpt(U, 0x40E009, 0x40E01A, "... or /dev/mtdblock0/linux-dev/vmlinuz ...")
          + excerpt(U, 0x40E058, 0x40E07E, "... otherwise: 'unknow path' (refused)")
          + ["; ... types rootfs | bin | dom_bin | dom_data | bios: item.path (header+0x7C+i*0x128) is used as is ..."]
          + excerpt(U, 0x40E1C8, 0x40E1F6, "type 'bin': open(item.path, O_RDWR|O_CREAT|O_TRUNC, 0777), then write()")
          + ["; ..."]
          + excerpt(U, 0x40EC88, 0x40ECAE, "type 'bios': item.path is formatted into a shell command")
          + ["; ..."]
          + excerpt(U, 0x400F0A, 0x400F4F, "login(): hard-coded user/password 'dahua'/'dahua' accepted first"))
    h3 = [n for n, l in enumerate(l3, 1) if any(k in l for k in (
        "'/mnt/dom_bin/bzImage'", "'unknow path", "'bin\"", "lea    0x7c(%r12,%rbx,1),%rbx", "mov    $0x242",
        "call   0x4660d0", "flashit_s.sh", "call   0x47ad10", "call   0x416992", "'dahua'",
        "mov    $0x0,%eax", "je     0x40133e"))]
    shot(img / "3.png", "/usr/local/bin/upgraded DoUpdate 0x40df91-0x40ecae and login 0x400f0a: item.path "
         "unchecked for types bin/dom_*/bios; hard-coded upgrade-protocol credential", l3, "text", h3)

    # 4) emulation: forged package accepted by the unmodified daemon
    obs = [l for l in clean(Path(a.run_forged) / "observer.log")
           if "boot fail count" not in l and "reset_watchdog" not in l and "Watchdog" not in l and l.strip()]
    ses = [short(l) for l in clean(Path(a.run_forged) / "session.log") if "qemu-system" not in l and "wait POC" not in l]
    con = clean(Path(a.run_forged) / "console.log")
    l4 = ["# host (PoC client, poc/emu/run_vm.py --neg-login):"] + [l[9:] if len(l) > 9 else l for l in ses]
    l4 += ["# guest ttyS1: output of the unmodified /usr/local/bin/upgraded (sha256 0bf90f6b...)"]
    l4 += between(obs, "Account not exist!", "Kill ")
    l4 += between(obs, "UPGRADED_MSG: Received", "Leave GetHeader")
    l4 += [l for l in obs if "ungrade using scriptFile" in l]
    l4 += between(obs, "script support ungrade", "write Fd=7 Size=262144")
    writes = [l for l in obs if "write Fd=7 Size=262144" in l]
    l4 += [f"[... {len(writes) - 1} more identical 'write Fd=7 Size=262144' lines omitted ...]"]
    l4 += between(obs, "write Fd=7 Size=211632", "Leave UpdateSystem")
    l4 += ["# guest ttyS1: labinit observer (files left by the package)"]
    l4 += between(obs, "MARKER /tmp/pwned FOUND", "POC_DONE")
    l4 += between(obs, "System upgrade done", "update ok")
    l4 += ["# guest ttyS0 (kernel console):"] + [l.strip() for l in con if "B02-26 POC" in l or "reboot: Restarting" in l]
    h4 = [n for n, l in enumerate(l4, 1) if any(k in l for k in (
        "LOGIN REFUSED", "LOGIN SUCCESS", "Download Complete", "file CRC checksum", "Leave GetHeader",
        "script support ungrade", "type:bin OK", "Size=57", "MARKER /tmp/pwned", "uid=0", "poc_item_write",
        "B02-26 POC arbitrary", "upgrade done", "update ok", "package script executed as uid=0"))]
    shot(img / "4_emulation.png", "Full-system QEMU (vendor kernel 4.2.0 x86-64 + vendor rootfs; unmodified "
         "upgraded on TCP/3800): forged package accepted, its script ran as root", l4, "text", h4)

    # 5) emulation: negative control - same package with the vendor CRC left in place
    obs = [l for l in clean(Path(a.run_stale) / "observer.log")
           if "boot fail count" not in l and "reset_watchdog" not in l and "Watchdog" not in l and l.strip()]
    ses = [short(l) for l in clean(Path(a.run_stale) / "session.log") if "qemu-system" not in l and "wait POC" not in l]
    l5 = ["# host (PoC client); package = poc/forge.py make ... --stale-crc"] + [l[9:] if len(l) > 9 else l for l in ses]
    l5 += ["# guest ttyS1: unmodified /usr/local/bin/upgraded"]
    l5 += [l for l in obs if "UPGRADED_MSG: Login success" in l]
    l5 += between(obs, "UPGRADED_MSG: Received", "reboot now")
    l5 += ["# -> no 'ungrade using scriptFile' / 'script support ungrade' lines, no /tmp/pwned marker:"]
    l5 += ["#    upgradeV() was never entered; the daemon still rebooted the device"]
    h5 = [n for n, l in enumerate(l5, 1) if any(k in l for k in ("stale-crc", "file CRC checksum", "checksum invalid", "update error", "will reboot", "never entered"))]
    shot(img / "5_emulation.png", "Full-system QEMU, negative control: same package with the vendor CRC value "
         "left in the header is rejected and its script is not run", l5, "text", h5)


if __name__ == "__main__":
    main()
