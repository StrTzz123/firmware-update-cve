import re, struct, subprocess, sys
D = "/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Htek/UC926S__B14-01/_work"
V = D + "/ubifs_out/usr/bin/voip"
WEB = D + "/ubifs_out/etc_ro/web/upgrade.htm"
OUT = D + "/evidence/"
f = open(V, "rb").read()
dis = open(OUT + "voip_full.dis", encoding="latin1").read().splitlines()

def cstr(va):
    off = va - 0x10000
    if 0 <= off < len(f):
        e = f.find(b"\0", off); b = f[off:e]
        if 0 < len(b) <= 90 and all(32 <= c < 127 for c in b):
            return b.decode()
    return None

def lines(lo, hi):
    r = []
    for ln in dis:
        m = re.match(r"^\s+([0-9a-f]+):\s", ln)
        if m:
            a = int(m.group(1), 16)
            if lo <= a < hi:
                r.append(ln.rstrip())
    return r

def w(va):
    return struct.unpack_from("<I", f, va - 0x10000)[0]

# ---- ev1: URL registration (mg_set_handler call sites + literal pool) ----
ev = []
ev.append("; usr/bin/voip (ARM, UC926S DSPG rootfs) -- civetweb URL registration")
ev.append("; code at 0x2de7c..0x2de88 (one registration; r0=ctx, r1=uri, r2=handler, r3=cbdata):")
ev += lines(0x2de7c, 0x2de8c)
ev.append("; literal pool 0x2e680..0x2e6b8 (arguments of the following bl 0x51190 calls),")
ev.append("; each pair is  (handler, uri)  -- string bytes read from the binary at the uri address:")
for va in range(0x2e680, 0x2e6bc, 8):
    h = w(va); u = w(va + 4)
    ev.append("0x%05x: 0x%08x  0x%08x  %-26s -> handler 0x%05x" % (va, h, u, '"%s"' % cstr(u), h))
open(OUT + "ev1_url_table.txt", "w").write("\n".join(ev) + "\n")

# ---- ev2: the flag-setting handlers ----
ev = ["; usr/bin/voip 0x36340..0x36470 -- handlers registered for the upgrade/test URLs", ";"]
ev += lines(0x36340, 0x36470)
ev += [";", "; literal pool values used above (read from the binary):",
       ';   0x0067f5b8 = "%s"' % cstr(0x67f5b8),
       ';   0x0067f7d8 = "%s"' % cstr(0x67f7d8),
       ';   0x0067f6a0 = "%s"' % cstr(0x67f6a0),
       "; 0x43820 = civetweb mg_printf(conn, fmt, ...);  0x188268/0x1a3088/0x188864/0x6a9ac/0x19cb7c/0x19cc14 =",
       "; the flag setters / upgrade actions.  None of these handlers calls the session check 0x4928c."]
open(OUT + "ev2_handlers.txt", "w").write("\n".join(ev) + "\n")

# ---- ev3: authentication evidence ----
ev = ["; usr/bin/voip -- every call site of the session check function 0x4928c in .text:"]
for i, ln in enumerate(dis):
    if re.search(r"\bbl\s+0x4928c\b", ln):
        ev += dis[max(0, i - 2):i + 1]
ev.append(";")
ev.append("; 0x4928c(conn, host, path) compares the request against the session file; strings:")
for va in (0x67fa28, 0x67fa40):
    ev.append(";   0x%06x = \"%s\"" % (va, cstr(va)))
ev.append(";")
ev.append("; /upgrade_upload handler 0x32394..0x32440 (raw disassembly):")
ev += lines(0x32394, 0x32440)
tg = sorted({(int(m.group(1), 16), int(m.group(2), 16)) for m in
             (re.search(r"^\s+([0-9a-f]+):.*\bbl\s+0x([0-9a-f]+)\b", l) for l in lines(0x32394, 0x32560)) if m})
ev.append("; bl targets of the whole handler 0x32394..0x32560: " + " ".join("0x%x" % t for _, t in tg))
ev.append("; (0x4928c is NOT among them)")
open(OUT + "ev3_auth.txt", "w").write("\n".join(ev) + "\n")

# ---- ev4: ROM check + strings ----
ev = ["; usr/bin/voip 0x1995e0..0x1996c4 -- UpgradeImpl_CheckRomFile (source: Upgrade.c)"]
ev += lines(0x1995e0, 0x1996c4)
ev += [";", "; strings that mention keys/signatures/digests anywhere in the 7.8 MB binary:"]
out = subprocess.run("strings -a %s | grep -iE 'rsa|ecdsa|ed25519|signature|sha256|sha1|md5|verify|public key' | sort | uniq -c | sort -rn | head -40" % V,
                     shell=True, capture_output=True, text=True).stdout
ev += [l for l in out.splitlines()]
open(OUT + "ev4_romcheck.txt", "w").write("\n".join(ev) + "\n")

# ---- ev5: web form ----
web = open(WEB, encoding="latin1").read().splitlines()
ev = ["; etc_ro/web/upgrade.htm lines 323-338 (UC926S DSPG rootfs)"] + web[322:338]
open(OUT + "ev5_form.txt", "w").write("\n".join(ev) + "\n")
print("ev1", len(open(OUT+"ev1_url_table.txt").read().splitlines()))
print("ev2", len(open(OUT+"ev2_handlers.txt").read().splitlines()))
print("ev3", len(open(OUT+"ev3_auth.txt").read().splitlines()))
print("ev4", len(open(OUT+"ev4_romcheck.txt").read().splitlines()))
print("ev5", len(open(OUT+"ev5_form.txt").read().splitlines()))
