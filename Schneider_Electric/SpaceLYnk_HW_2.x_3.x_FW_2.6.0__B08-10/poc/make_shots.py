#!/usr/bin/env python3
"""B08-10 - render the report screenshots from real firmware files and real emulation output.

usage: make_shots.py <report_dir> <extracted rootfs> <embedded upgrade page .js> <poc_run evidence dir>
Requires the vendor rootfs extracted (read-only) and the PoC evidence files.
"""
import json, subprocess, sys
from pathlib import Path

rd, rootfs, js, ev = (Path(a) for a in sys.argv[1:5])
SHOTS = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
specs = rd / "_work/shots"
specs.mkdir(parents=True, exist_ok=True)


def lines(rel, first, last):
    out = []
    for n, l in enumerate((rootfs / rel).read_text(errors="replace").split("\n"), 1):
        if first <= n <= last:
            out.append((n, l))
    return out


def numbered(sections):
    """sections: [(header, [(lineno, text)])] -> text block with real line numbers in column 1."""
    out = []
    for header, ls in sections:
        out.append("; ---- %s ----" % header)
        out += ["%5d  %s" % (n, t) for n, t in ls]
    return out


def hl(block, needles, take=(1,)):
    """line numbers (1-based in the rendered block) of lines containing any needle"""
    res = []
    for i, l in enumerate(block, 1):
        if any(n in l for n in needles):
            res.append(i)
    return res


def render(name, title, code, lang="text", hl_lines=(), start_line=1):
    out = rd / "image" / name
    out.parent.mkdir(exist_ok=True)
    spec = {"output": str(out.resolve()), "lang": lang, "start_line": start_line, "title": title, "code": code}
    if hl_lines:
        spec["hl_lines"] = hl_lines
    sp = specs / (name + ".json")
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run(["python3", str(SHOTS), str(sp)], capture_output=True, text=True)
    print(name, "rc=%d" % r.returncode, (r.stdout + r.stderr).strip()[-160:])
    for l in code.split("\n"):
        if len(l) > 118:
            print("  LONG LINE %d chars: %s" % (len(l), l[:60]))


# 1 - the only check
common = lines("lib/upgrade/common.sh", 152, 159)
render("1.png", "/lib/upgrade/common.sh:152-159 - check_image(): the only firmware image check "
        "(4-byte magic + gzip CRC32 test)", "\n".join(t for _, t in common), "bash", [157, 158], 152)

# 2 - write path
b = numbered([
    ("/lib/flashsys/upgrade/check.sh:1-3  (gate used by the web upload)", lines("lib/flashsys/upgrade/check.sh", 1, 3)),
    ("/lib/upgrade/platform.sh:1-21  (check + flash)", lines("lib/upgrade/platform.sh", 1, 21)),
    ("/sbin/sysupgrade:22-28,41-42", [x for x in lines("sbin/sysupgrade", 22, 42) if x[0] <= 28 or x[0] >= 41]),
])
hl2 = hl(b, ['echo 1 || echo 0', 'dd of=/dev/mmcblk0p1', 'xargs rm -rf', 'tar -xzf - -C /mnt', 'platform_check_image "$ARGV"', 'run_ramfs'])
render("2.png", "Vendor flash chain: check.sh -> platform.sh -> sysupgrade (real file text, real line numbers)",
       "\n".join(b), "text", hl2)

# 3 - web entry, default credentials, page script
jl = js.read_text(errors="replace").split("\n")
pick = ("type: 'file', name: 'fwfile'", "saveModule: 'upgrade'", "saveAction: 'save'", "upload: true",
        "callback: function(r)", "if (r.toInt() == 1)", "FlashSYS.load({ module: 'upgrade', action: 'start' })",
        "notifyWindow($TR('upgrade_invalid')")
jsl = [(i, l.strip()) for i, l in enumerate(jl, 1) if any(p in l for p in pick)]
b = numbered([
    ("/etc/config/httpd:1-5  (factory default accounts)", lines("etc/config/httpd", 1, 5)),
    ("/etc/nginx.conf:1,40-41", [x for x in lines("etc/nginx.conf", 1, 41) if x[0] in (1, 40, 41)]),
    ("/etc/nginx/flashsys.locations:1-7", lines("etc/nginx/flashsys.locations", 1, 7)),
    ("/lib/flashsys/upgrade/main.lua (LuaJIT 2.0 bytecode) - embedded page script, string constant",
     jsl),
])
hl3 = hl(b, ["option password admin", "user root root", "listen 80", "location /flashsys", "type: 'file', name: 'fwfile'",
             "if (r.toInt() == 1)", "action: 'start'"])
render("3.png", "Reachability: default password, nginx on port 80 as root, /flashsys handler, upgrade page logic",
       "\n".join(b), "text", hl3)

# 4 - Level 2: vendor fwsplit under qemu-user
t4 = (ev / "fwsplit_qemu_user.txt").read_text(encoding="latin1").rstrip("\n").split("\n")
t4 = [l.replace(rootfs.name, "<rootfs>") if False else l for l in t4]
# drop the unreadable binary "kernel first bytes" line of the stock image (non-ASCII)
t4 = [("<not shown: 48 bytes of high-entropy vendor kernel data>" if "kernel first bytes" in l and "ATTACKER" not in l else l)
      for l in t4 if "kernel first bytes" not in l or "ATTACKER" in l]
hl4 = hl(t4, ["forged.img (", "ATTACKER", "small.img", "badmagic.img"]) + [i for i, l in enumerate(t4, 1)
        if "rc=0" in l and i > hl(t4, ["forged.img ("])[0] - 1][:1]
render("4_emulation.png", "Level 2 - vendor /sbin/fwsplit under qemu-arm: forged SLX6 image passes the check_image() "
       "pipeline, malformed ones do not", "\n".join(t4), "text", hl4)

# 5 - Level 1: full system PoC
h = (ev / "http.txt").read_text().split("\n")
t5 = ["# Full-system QEMU (ARM virt, Cortex-A15, vendor rootfs): HTTP transcript of poc/emu/run_poc.py",
      "# target = emulated device, plain HTTP on port 80 (127.0.0.1:hostfwd)"]
start = next(i for i, l in enumerate(h) if l.startswith("$ ") and "step 0" in l)
for l in h[start:]:
    l = l.replace("b'data=%7B%7D'", "data=%7B%7D")
    if l.startswith("> ") and not l.startswith(("> Host", "> Connection")):
        t5.append("   " + l)
    elif l.startswith("< HTTP"):
        t5.append("   " + l)
    elif l.startswith("< body"):
        t5.append("   " + (l if len(l) <= 112 else l[:112] + " ...").replace("b'data=%7B%7D'", "data=%7B%7D"))
    elif l.startswith("$ "):
        t5.append(l)
t5.append("# serial console of the emulated device (poc_run/console_lab_lines.txt)")
t5 += ["  " + l for l in (ev / "console_lab_lines.txt").read_text().rstrip("\n").split("\n")
       if any(k in l for k in ("mmcblk0p1", "md5 before", "starts with", "setup done", "Restarting"))]
t5.append("# host side after the guest rebooted: virtual eMMC kernel partition (poc_run/kernel_partition.json)")
for l in json.loads((ev / "kernel_partition.json").read_text()).items():
    if l[0] in ("md5_before", "md5_after", "first_changed_offset", "last_changed_offset", "first_48_bytes_after",
                "forged_kernel_segment_found_at_offset_0"):
        t5.append('  "%s": %s,' % (l[0], json.dumps(l[1])))
t5.append("# poc_run/result.json")
res = json.loads((ev / "result.json").read_text())
for k in ("4_forged_upload", "5_start", "6_guest_rebooted_qemu_exit", "1_page_reports"):
    t5.append('  "%s": %s,' % (k, json.dumps(res[k])))
t5 = [l[:118] for l in t5]
hl5 = hl(t5, ["HTTP/1.1 200 OK\n"]) if False else []
idx = [i for i, l in enumerate(t5, 1)]
want = []
for i, l in enumerate(t5, 1):
    s = l.strip()
    if s.startswith(("< HTTP 401", "< HTTP 200", "< body (1 bytes)", '"md5_after"', '"md5_before"', '"first_48_bytes_after"',
                     '"forged_kernel_segment', '"4_forged_upload"', '"5_start"', '"6_guest_rebooted"', '"SW"')) \
            or "Restarting system" in l:
        want.append(i)
render("5_emulation.png", "Level 1 - full-system QEMU PoC: default password, forged image accepted (1), flashed, reboot",
       "\n".join(t5), "text", want)
