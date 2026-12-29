#!/usr/bin/env python3
"""B09-28: copy the lab evidence into emulation_evidence/glm_run/ and render the report screenshots
with tools/shot/shot.py.

usage: make_shots.py <run_dir> <work_dir> [ev_dir] [img_dir]
       run_dir = output of poc/emu/vm_poc.py; ev_dir/img_dir default to
       emulation_evidence/glm_run and image/ inside the report directory

Every image shows text taken verbatim from the firmware files (static) or from the captured
transcript / serial console of the QEMU run (emulation); only tftp progress-meter lines are dropped
and the count noted.
"""
import json, re, shutil, subprocess, sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent          # report_dir
run = Path(sys.argv[1]).resolve()
W = Path(sys.argv[2]).resolve()
SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
EV = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else R / "emulation_evidence/glm_run"
IMG = Path(sys.argv[4]).resolve() if len(sys.argv) > 4 else R / "image"
EV.mkdir(parents=True, exist_ok=True)
IMG.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- evidence
for name in ["transcript.txt", "hvc0.raw", "console.log", "qemu-command.txt", "qemu.log", "run.json"]:
    shutil.copyfile(run / name, EV / name)
shutil.copyfile(W / "poc/manifest.json", EV / "forged_packages_manifest.json")
shutil.copyfile(W / "lab_files.json", EV / "lab_files.json")
shutil.copyfile(W / "static_scan.txt", EV / "static_scan.txt")
net = subprocess.run(["strings", "-a", "-t", "x", str(W / "payload/fs/networkd")], stdout=subprocess.PIPE,
                     env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, check=True).stdout.decode("latin-1")
sel = [l for l in net.splitlines() if re.match(r"\s*3(69[0-9a-f]{2}|6[cd-e][0-9a-f]{2}|70[0-9a-f]{2}|71[0-9a-f]{2}|7[4-9a-f][0-9a-f]{2}|80[0-9a-f]{2}|81[0-9a-f]{2}) ", l)]
(EV / "networkd_strings_autoupdate.txt").write_text(
    "$ LC_ALL=C strings -a -t x <smg200_fs>./fs/networkd   # ELF 64-bit LSB executable, ARM aarch64, stripped, 320512 B\n"
    + "\n".join(sel) + "\n")

T = (EV / "transcript.txt").read_text(errors="replace").splitlines()
C = (EV / "console.log").read_bytes().replace(b"\r", b"").decode("utf-8", "replace").splitlines()
short = lambda s: re.sub(r"^\[2026-12-29T(\d\d:\d\d:\d\d)\+08:00\]", r"[\1]", s)
PROGRESS = re.compile(r"\d+%\s*\|")


def rng(lines, first, last, n_after=0):
    """lines from the first line containing `first` up to the first later line containing `last`"""
    a = next(i for i, l in enumerate(lines) if first in l)
    b = next(i for i in range(a, len(lines)) if last in lines[i])
    return lines[a:b + 1 + n_after]


def squeeze(lines):
    out, dropped = [], 0
    for l in lines:
        if PROGRESS.search(l):
            dropped += 1
            continue
        if dropped:
            out.append("        [... %d tftp progress-meter lines omitted ...]" % dropped)
            dropped = 0
        if l.strip():
            out.append(short(l))
    return out


i_ctl = next(i for i, l in enumerate(T) if "===== control" in l)
i_poc = next(i for i, l in enumerate(T) if "===== PoC:" in l)
i_end = next(i for i in range(i_poc, len(T)) if "Please reboot" in T[i] and T[i + 1].startswith("[exit code"))
ctl = squeeze(T[i_ctl:i_poc])
poc = squeeze(T[i_poc:i_end + 2])
ex4 = (["# emulation_evidence/glm_run/transcript.txt -- QEMU full-system run, qemu-system-aarch64 10.2.1 (TCG),",
        "# vendor Linux 4.4.52 + vendor rootfs + vendor init; commands typed on the lab operator console;",
        "# smg200_firmware_tampered*.bin = vendor 3.20.5.4900 package with fs/install and buildinfo modified",
        "# (poc/emu/forge.py); the two files differ ONLY in image/image.hash"]
       + ctl + [""] + poc)
(EV / "excerpt_4_emulation.txt").write_text("\n".join(ex4) + "\n")


def cmd_block(first, keep=None, note=None):
    """command line containing `first`, its output up to the exit-code line. keep=(a,b): only output
    lines [a:b] are shown, `note` says what was left out."""
    i = next(k for k, l in enumerate(T) if first in l)
    j = next(k for k in range(i, len(T)) if T[k].startswith("[exit code"))
    out = T[i + 1:j]
    if keep is not None:
        out = out[keep[0]:keep[1]] if note is None else [note] + out[keep[0]:keep[1]]
    return [short(l) for l in [T[i]] + out + [T[j]]]


i_up = next(i for i, l in enumerate(T) if "guest came back after the reboot" in l)
reboot = [l for l in T[i_up - 40:i_up] if "] $ reboot -f" in l and "typed on" in l]
reboot += [T[i_up], next(l for l in T[i_up:] if "guest is up after" in l)]
ci = len(C) - next(i for i, l in enumerate(reversed(C)) if "B09-28-PoC" in l) - 1   # console.log: last hit = 2nd boot
k = C[ci - 2:ci + 2]
boot_no = sum(1 for l in C[:ci] if "Kernel command line" in l)
ih = next(i for i, l in enumerate(T) if l.startswith("host-side md5 of the files inside the forged package"))
host_md5 = T[ih:next(i for i in range(ih, len(T)) if T[i] == "}") + 1]
blocks = [
    ["# transcript.txt -- after the accepted update, reboot, and the next boot (same run, timestamps shortened)"],
    cmd_block("$ ls -la /boot/image; cat /boot/image/buildinfo", keep=(-5, None),
              note="        (ls -la output omitted)"),
    cmd_block("$ md5sum /boot/image/*"),
    host_md5,
    cmd_block("$ md5sum /tmp/fs/install; grep -n", keep=(0, 4),
              note="        (fs/install line 6 and the head output omitted)"),
    cmd_block("$ test -e /etc/lab_poc_marker"),
    [short(l) for l in reboot],
    cmd_block("$ cat /etc/lab_poc_marker"),
    cmd_block("$ ls -la /tmp/disk/lab/"),
    ["# console.log -- vendor serial console (ttyAMA0), boot #%d (the reboot above):" % boot_no]
    + ["%5d  %s" % (ci - 2 + i, l) for i, l in enumerate(k)],
]
ex5 = []
for n, blk in enumerate(blocks):
    if n:
        ex5.append("")
    ex5 += blk
(EV / "excerpt_5_emulation.txt").write_text("\n".join(ex5) + "\n")


def find(lines, needle, nth=0):
    hits = [i for i, l in enumerate(lines) if needle in l]
    return hits[nth] + 1


tf = (W / "rootfs/usr/local/scripts/test_firmware").read_text().splitlines()
rc = (W / "rootfs/etc/init.d/rc.params").read_text().splitlines()
ns = (EV / "networkd_strings_autoupdate.txt").read_text().splitlines()[1:]
ns = ns[:45]     # offsets 0x36908 .. 0x37d50: au_* names, download commands, DHCP handling
dhcp = [l for l in (EV / "networkd_strings_autoupdate.txt").read_text().splitlines()[1:] if "66/67/43" in l
        or "update by DHCP" in l or "server: '%s' config" in l]
ns_show = [l for l in ns if any(k in l for k in ("get_firmware", "wget %s", "----> reboot"))] + dhcp
(EV / "networkd_strings_excerpt.txt").write_text("\n".join(ns_show) + "\n")

specs = [
    dict(out="1.png", lang="bash", lines=tf[134:152], start=135, hl=[[145, 149]],
         title="rootfs /usr/local/scripts/test_firmware:135-152  (smg200_initrd -> ext2) -- the only integrity check: "
               "image/image.hash, which ships inside the package, vs `cat * | md5sum`"),
    dict(out="2.png", lang="bash", lines=rc[2:19], start=3, hl=[[5, 9]],
         title="rootfs /etc/init.d/rc.params:3-19 -- at every boot the vendor init runs /tmp/fs/install "
               "(= fs/install of the installed update package) as root"),
    dict(out="3.png", lang="text", lines=ns_show, start=1,
         hl=[find(ns_show, "36e58"), find(ns_show, "37038"), find(ns_show, "catch DHCP 66/67/43"),
             find(ns_show, "update by DHCP")],
         title="application package smg200_fs -> ./fs/networkd (ELF aarch64, stripped) -- `strings -t x`: AutoUpdate "
               "download commands and the DHCP 66/67/43 trigger (file offsets)"),
    dict(out="4_emulation.png", lang="text", lines=ex4, start=1,
         hl=[find(ex4, "Bad Hash"), find(ex4, "[exit code: 3"), [find(ex4, "Hash correct"), find(ex4, "Firmware installed")],
             find(ex4, "[exit code: 0")],
         title="QEMU full-system run, operator console transcript (emulation_evidence/glm_run/transcript.txt) -- "
               "control: vendor image.hash kept -> 'Bad Hash'; PoC: image.hash recomputed -> 'Firmware installed'"),
    dict(out="5_emulation.png", lang="text", lines=ex5, start=1,
         hl=[find(ex5, "13c19f7539cb7a90914dd6c5596ffd1c"), find(ex5, "POC=B09-28-tampered-package"),
             find(ex5, "guest came back after the reboot: True"), find(ex5, "attacker code executed as [uid=0(root)"),
             find(ex5, "B09-28-PoC", -1)],
         title="same run -- staged files after the accepted update, reboot, and the attacker's line executed by "
               "rc.params -> /tmp/fs/install as root (transcript.txt + vendor console.log)"),
]
for s in specs:
    spec = {"output": str((IMG / s["out"]).resolve()), "lang": s["lang"], "start_line": s["start"],
            "hl_lines": s["hl"], "title": s["title"], "code": "\n".join(l[:118] for l in s["lines"]) + "\n"}
    sp = EV / ("spec_" + s["out"].replace(".png", ".json"))
    sp.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    r = subprocess.run(["python3", str(SHOT), str(sp)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(s["out"], "->", [l for l in r.stdout.splitlines() if "WROTE" in l or "rror" in l][-1:], r.returncode)
    html = IMG / s["out"].replace(".png", ".html")
    if html.exists():
        html.unlink()
    (EV / ("spec_" + s["out"].replace(".png", ".json"))).unlink()
for f in sorted(IMG.iterdir()):
    print(f.name, f.stat().st_size)
