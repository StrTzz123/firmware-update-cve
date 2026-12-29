import json, subprocess, os
BASE = "/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Htek/UC926S__B14-01"
W = BASE + "/_work"; EV = W + "/evidence"; EMU = W + "/emu"; IMG = BASE + "/image"
SHOT = "/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py"
V = W + "/ubifs_out/usr/bin/voip"

def read(p):
    return open(p, encoding="latin1").read().splitlines()

def find(lines, key):
    for i, l in enumerate(lines):
        if l.startswith(key):
            return i
    raise KeyError(key)

# ---- ev4: add the digest strings that mention the upgrade path ----
ev4 = read(EV + "/ev4_romcheck.txt")
total = subprocess.run("strings -a %s | grep -icE 'rsa|ecdsa|ed25519|signature|sha256|sha1|md5|verify|public key'" % V,
                       shell=True, capture_output=True, text=True).stdout.strip()
ev4.append("; (the list above is the first 40 of %s matching strings, sorted by count;" % total)
ev4.append(";  none of them refers to a signature or digest of a firmware image)")
ev4.append("; digest-related strings that mention rom/rootfs/upgrade/partition/image:")
out = subprocess.run("strings -a %s | grep -iE 'md5|sha' | grep -iE 'rom|rootfs|upgrade|partition|image' | sort | uniq -c | sort -rn | head -20" % V,
                     shell=True, capture_output=True, text=True).stdout
for l in out.splitlines():
    ev4.append(l)
open(EV + "/ev4_romcheck.txt", "w").write("\n".join(ev4) + "\n")
print("ev4 lines", len(ev4), "total matches", total)

# ---- ev6: emulation transcript ----
o1 = read(EMU + "/out1.txt"); o2 = read(EMU + "/out2.txt")
ev = []
i = find(o2, "== qemu argv ==")
ev.append(o2[i]); ev.append(o2[i + 1]); ev.append(o2[i + 2])
i = find(o2, "== run.sh rc =="); j = find(o2, "== probe page")
ev.append("== guest serial console (run.sh output) ==")
keep = ("--- guest", "[ ", "--- waited", "Active Internet", "Proto ")
for l in o2[i + 1:j]:
    if l == "2" or l.startswith(keep):
        ev.append(l)
ev.append("(no rows: nothing is listening -- the embedded civetweb server never started)")
ev.append("== /tmp/voip.log (vendor stderr + tracer output), run 1 ==")
for key in ("1:segv shim loaded", "2:tracer: seize", "4:tracer: setoptions", "45:tracer: event 3 tid=170", "373:["):
    ev.append(o1[find(o1, key)])
a = find(o1, "379:CRASH"); b = find(o1, "398:CRASH")
for k in range(a, b + 1):
    ev.append(o1[k])
ev.append(o1[find(o1, "417:HANDLER")])
ev.append("== run 2: the NULL-call thread is parked instead of killed; 60 s later ==")
for l in o2[i + 1:j]:
    if l == "2" or l == "--- waited 60 s" or l.startswith(("Active Internet", "Proto ")):
        ev.append(l)
ncrash = sum(1 for l in o2 if ":CRASH tid=180" in l)
npark = sum(1 for l in o2 if ":PARKED tid=180" in l)
ev.append("(voip.log line 499511: CRASH tid=180 sig=11 addr=0x0000006c pc=0x00000000; the full log holds %d 'CRASH tid=180' and %d 'PARKED tid=180' lines)" % (ncrash, npark))
ev.append("== HTTP probes to the forwarded guest port 80, no credentials ==")
for k in range(j, find(o2, "== post.sh rc")):
    ev.append(o2[k])
open(EV + "/ev6_emulation.txt", "w").write("\n".join(ev) + "\n")

def wrap(l, width=150):
    if len(l) <= width:
        return [l]
    parts = []
    while len(l) > width:
        cut = l.rfind(" ", 0, width)
        if cut <= 0:
            cut = width
        parts.append(l[0:cut])
        l = "      " + l[cut:].lstrip(" ")
    parts.append(l)
    return parts

wrapped = []
for l in ev:
    for p in wrap(l):
        wrapped.append(p)
hl6 = [find(wrapped, "== boot ==") + 1, find(wrapped, "--- waited 60 s") + 1, find(wrapped, "379:CRASH") + 1,
       find(wrapped, "== probe page") + 1, find(wrapped, "== probe skip_rom_check") + 1, find(wrapped, "== probe upgrade_upload") + 1]
print("ev6 lines", len(ev), "wrapped", len(wrapped), "hl6", hl6)

specs = [
    ("1", {"code_file": EV + "/ev1_url_table.txt", "hl_lines": [6, [9, 15]],
           "title": "usr/bin/voip (ARM, UC926S DSPG rootfs) 0x2de7c-0x2e6b8: civetweb URL registration, upgrade/test endpoints"}),
    ("2", {"code_file": EV + "/ev2_handlers.txt", "hl_lines": [[3, 13], [16, 26], [68, 78]],
           "title": "usr/bin/voip 0x36340-0x3646c: handlers of /skip_rom_check, /enable_abyss_autotest, /allow_to_upgrade_boot, /upgrade_boot"}),
    ("3", {"code_file": EV + "/ev3_auth.txt", "hl_lines": [[2, 13], 63, 64],
           "title": "usr/bin/voip: session check 0x4928c call sites vs. /upgrade_upload handler 0x32394"}),
    ("4", {"code_file": EV + "/ev4_romcheck.txt", "hl_lines": [33, [50, 52]],
           "title": "usr/bin/voip 0x1995e0 UpgradeImpl_CheckRomFile: size/header checks only; signature-related strings in the binary"}),
    ("5_emulation", {"code": "\n".join(wrapped) + "\n", "hl_lines": hl6,
           "title": "QEMU full-system boot (armel) of the UC926S DSPG rootfs: voip daemon crashes in init before the HTTP server starts"}),
]
for name, s in specs:
    out = IMG + "/" + name + ".png"
    spec = {"output": out, "lang": "text", "start_line": 1}
    spec.update(s)
    sp = EV + "/spec_" + name + ".json"
    json.dump(spec, open(sp, "w"), indent=1)
    r = subprocess.run(["python3", SHOT, sp], capture_output=True, text=True)
    print(name, "rc", r.returncode, r.stdout.strip()[-120:], r.stderr.strip()[-300:])
    side = out[0:-4] + ".html"
    if os.path.exists(side):
        os.unlink(side)
