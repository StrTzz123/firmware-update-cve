#!/usr/bin/env python3
"""Render the report screenshots with tools/shot/shot.py from real evidence files.

usage: python3 -I make_shots.py <report_dir> <evidence_dir>
  <evidence_dir>/poc/static_strings.txt          - poc/verify_static.py output (string offsets in libmoros.so)
  <evidence_dir>/poc/run1_web_upload/*            - poc/poc_run.py transcript, fake server log (web upload)
  <evidence_dir>/poc/run2_autoupdate/*            - poc/poc_autoupdate.py transcript, fake server log, UART log
Every line of the rendered text is taken verbatim from those files (offsets, strings, commands,
outputs); only lines starting with ';' are descriptive headers.
"""
import json
import os
import re
import subprocess
import sys

SHOT = os.path.expanduser("~/FirmwareUpdateAudit/tools/shot/shot.py")


def render(report, name, title, lines, hl, lang="text"):
    code = "\n".join(lines) + "\n"
    width = max(len(l) for l in lines)
    assert width <= 118, (name, width)
    spec = {"output": os.path.join(report, "image", name), "lang": lang, "title": title,
            "code": code, "hl_lines": hl}
    sp = os.path.join(report, "_work", "shots", name + ".json")
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    json.dump(spec, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
    out = subprocess.run([sys.executable, "-I", SHOT, sp], capture_output=True, text=True, timeout=300)
    line = [l for l in (out.stdout + out.stderr).splitlines() if "WROTE" in l]
    for html in (os.path.join(report, "image", name + ".html"),
                 os.path.join(report, "image", name[:-4] + ".html")):
        if os.path.exists(html):
            os.unlink(html)
    print(name, "lines", len(lines), "maxlen", width, line[-1][-40:] if line else out.stderr[-200:])


def pick(text, pattern):
    """the verify_static.py line whose string part matches the regex (kept verbatim)."""
    for l in text.splitlines():
        m = re.match(r"\s+(lib/libmoros\.so \S+)\s+(.*)$", l)
        if m and "NOT FOUND" not in l and re.search(pattern, m.group(2)):
            where, offsets = m.group(1).rsplit(" ", 1)
            return f"{where} {offsets.split(',')[0]:>10s}  {m.group(2)}"   # first file offset only
    raise SystemExit("missing: " + pattern)


def main():
    report, ev = sys.argv[1], sys.argv[2]
    os.makedirs(os.path.join(report, "image"), exist_ok=True)
    static = open(os.path.join(ev, "poc", "static_strings.txt"), encoding="latin1").read()

    import textwrap
    root = next((x for x in sys.argv[3:] if x != "static"), None)

    def vfile(path, nums, width=96):
        """verbatim lines <nums> of a rootfs text file, rendered as 'file:line text' (long lines wrapped)."""
        src = open(os.path.join(root, path), encoding="latin1").read().split("\n")
        out = []
        for n in nums:
            txt = src[n - 1]
            if len(path) + 8 + len(txt) <= width:
                out.append(f"{path}:{n}  {txt}")
            else:
                head = len(path) + 8
                out += textwrap.fill(txt, width, initial_indent=f"{path}:{n}  ",
                                     subsequent_indent=" " * head, break_long_words=False).split("\n")
        return out


    # ---------------- 1: image format + web update path ----------------
    L = ["; system_EBW_2.12.22 @ 0x0000 - complete 64-byte uImage header (od -Ax -tx1z -N64)",
         "000000  27 05 19 56 a2 12 07 e7  63 a0 28 85 00 32 33 5e  >'..V....c.(..23^<",
         "000010  20 00 80 00 20 00 80 00  0b 7d db e1 05 02 02 01  > ... ....}......<",
         "000020  52 53 4d 41 4c 4c 5f 4b  65 72 6e 65 6c 00 00 00  >RSMALL_Kernel...<",
         "000030  00 00 00 00 00 00 00 00  00 00 00 00 00 00 00 00  >................<",
         ";   magic 27051956 | hcrc a21207e7 | time | size 0032335e | load | ep | dcrc 0b7ddbe1",
         ";   -> hcrc and dcrc are plain CRC32 (recomputed identical); no signature / MAC field exists",
         ";",
         "; initramfs/lib/libmoros.so - web update handler (cgi_c_update / cgi_c_write_image),",
         "; strings with file offsets (re-extracted from the firmware image with a Python scan):"]
    pats = ["UPDATE_PROCEED$", "md5sum -c /tmp/update/image.md5", "^UPDATE_FAILED$", "MD5 checksum: %s$",
            "^UPDATE_CALCULATION$", "write_flash /tmp/update/image /dev/mtd_initramfs",
            "5; URL=cgi_c_update_progress", "write_flash /tmp/update/image /dev/mtd_cramfs",
            "dd if=/tmp/update/image of=/dev/part_oem",
            "Update failed, file content is wrong",
            "Update failed, file contains firmware for another device"]
    start = len(L) + 1
    L += [pick(static, p) for p in pats]
    hl = [[start + 1, start + 1], [start + 3, start + 3], [start + 5, start + 8]]   # md5sum -c, MD5 shown, writes
    render(report, "1.png", "system image header + lib/libmoros.so: MD5-only check, then write_flash to mtd "
                 "(file offsets)", L, hl)

    # ---------------- 2: auto update over HTTP ----------------
    L2 = ["; initramfs/lib/libmoros.so - auto_update applet (/usr/bin/auto_update -> libmoros.so),",
          "; strings with file offsets:"]
    pats2 = ["Started auto update", "Could not ping update server", "serialnumber=$", "wget -T 120 http://",
             "Downloaded %s.tar.gz", "tar -zxf /tmp/update/file", "md5sum /tmp/update/%s > /tmp/update/md5",
             "^/tmp/update/%s.md5$", "Update failed, MD5 checksum wrong", "^/dev/mtd_initramfs$",
             "Update succeeded, new system image installed", "/sbin/reboot -d1 &",
             "flashcp %s %s;/bin/echo"]  # full command string
    start2 = len(L2) + 1
    L2 += [pick(static, p) for p in pats2]
    hl2 = [[start2 + 3, start2 + 3], [start2 + 6, start2 + 7], [start2 + 10, start2 + 11]]
    L2 += [";", "; initramfs/etc/crontab and usr/bin/daemon_start (auto update wiring), verbatim:"] + \
         vfile("etc/crontab", [1]) + vfile("usr/bin/daemon_start", [781, 782, 783, 784])
    render(report, "2.png", "lib/libmoros.so auto_update: wget over plain HTTP, .md5 taken from the same tarball, "
                 "flashcp (file offsets)", L2, hl2)

    # ---------------- 3: web texts + web server exposure ----------------
    L3 = ["; initramfs/var/web/e (English web texts of the update page), verbatim:"] + \
         vfile("var/web/e", [359, 803, 812]) + \
         [";", "; initramfs/usr/bin/startup_rsmall (etc/rc -> startup_rsmall), verbatim:"] + \
         vfile("usr/bin/startup_rsmall", [36, 37, 77, 78, 79, 80, 81]) + \
         [";", "; initramfs/etc/httpd (thttpd / stunnel wiring), verbatim:"] + \
         vfile("etc/httpd", [1, 5, 7])
    def first(prefix):                        # 1-based line number of the first line starting with prefix
        return 1 + next(i for i, l in enumerate(L3) if l.startswith(prefix))

    hl3 = [[first("var/web/e:803"), first("var/web/e:803") + 2],          # "MD5 checksum should be compared"
           [first("usr/bin/startup_rsmall:36"), first("usr/bin/startup_rsmall:37")],   # update target partitions
           [first("etc/httpd:5"), first("etc/httpd:5")]]                   # HTTP_REMOTE=1
    render(report, "3.png", "var/web/e:359/803, usr/bin/startup_rsmall:36-37,77-81, etc/httpd:1,5,7 - MD5 is a "
                 "manual check; update targets; default htpasswd; HTTP on WAN", L3, hl3)

    if "static" in sys.argv[3:]:       # 'static' = render only the three firmware screenshots
        return

    # ---------------- 4/5: emulation ----------------
    def rd(*parts):
        return open(os.path.join(ev, *parts), encoding="utf-8", errors="replace").read().splitlines()

    def wrap(lines, width=112, indent="      "):
        out = []
        for l in lines:
            l = l.replace("\r", "")
            if len(l) <= width:
                out.append(l)
            else:                       # long lines are continued on the next line (nothing is cut)
                out.append(l[:width])
                rest = l[width:]
                while rest:
                    out.append(indent + rest[:width - len(indent)])
                    rest = rest[width - len(indent):]
        return out

    def uniq(lines):
        seen, out = set(), []
        for l in lines:
            if l not in seen:
                seen.add(l)
                out.append(l)
        return out

    def grab(lines, pattern, n=None):
        r = [l for l in lines if re.search(pattern, l)]
        return r if n is None else r[:n]

    t1 = rd("poc", "run1_web_upload", "transcript.txt")
    A = ["; Full-system QEMU: qemu-system-arm -M virt (Linux 6.1.100 OABI-compat kernel) + vendor EBW 2.12.22",
         "; initramfs, unmodified. Lab transcript poc/poc_run.py, verbatim (run1_web_upload/transcript.txt):",
         "; A. unauthenticated GET /",
         "  " + grab(t1, r"HTTP 401 Unauthorized  \(")[0],
         "; B. system partition /dev/mtd_initramfs BEFORE (guest shell)"]
    pre = grab(t1, r"c53c010cd315fbbcbdd2e1b2843b48b7|27 05 19 56 a2 12 07 e7")
    A += ["  " + pre[0], "  " + pre[1]]
    A += ["; B.1 POST /cgi_c_update, multipart field \"update\" = forged image (3,296,269 bytes, MD5 155e9b5c...)",
          ";     (authenticated session; the device's answer, main pane of the HTML):"]
    i = next(i for i, l in enumerate(t1) if "MD5-Pr&uuml;fsumme" in l)
    A += wrap(["  " + t1[i]])[:3]
    A += ["; C. POST /cgi_c_write_image (form field type=k) -> " + grab(t1, r"HTTP 200 OK  \(3306 bytes\)")[0],
          "; C.2 system partition AFTER the web update (guest shell)"]
    j = next(i for i, l in enumerate(t1) if "C.2 read back" in l)
    post = [l for l in t1[j:] if re.search(r"155e9b5c|e20d8d63|27 05 19 56 c3 8f|20 00 80 00 20 00 80 00  2c", l)
            and "[check]" not in l]
    A += ["  " + l for l in uniq(post)]
    A += ["  " + grab(t1, r"\[check\] flash MD5 equals")[0]]
    hlA = [[len(A) - 5, len(A)]]          # MD5 after, whole-partition MD5, both header lines, check
    render(report, "4_emulation.png", "emulation (QEMU full system): forged system image uploaded through the vendor "
                  "form is written to /dev/mtd_initramfs", A, hlA)

    t2 = rd("poc", "run2_autoupdate", "transcript.txt")
    h2 = rd("poc", "run2_autoupdate", "httpd.log")
    u2 = uniq(rd("poc", "run2_autoupdate", "ttyAMA1.log"))
    B = ["; D. auto update enabled in the vendor form (\"search for updates now\"); update server = fake server",
         "; on the host (192.168.1.2:8000). Fake server request log, verbatim (run2_autoupdate/httpd.log):"]
    gets = [re.sub(r"^(\d\d:\d\d:\d\d) 127\.0\.0\.1:\d+ GET (\S+) Host=(\S+) UA=Wget Auth=.*$", r"\1 GET \2 Host=\3", l)
            for l in h2 if "system.tar.gz" in l and " GET " in l]
    B += ["  " + l for l in gets]
    B += ["; device's own /var/log/auto_update, streamed with tail -f to the lab UART (verbatim, duplicates removed):"]
    B += ["  " + l for l in u2 if re.search(r"\| ", l)]
    B += ["  " + grab(t2, r"\[check\]")[0][:112],
         "  " + grab(t2, r"\[check\] the device rebooted")[0][:112]]
    n = len(B)
    hlB = [[n - 4, n]]                    # attack run: Started / Downloaded / succeeded + both checks
    render(report, "5_emulation.png", "emulation: auto_update installs the attacker's 46.system.tar.gz fetched over "
                  "plain HTTP (MD5 from the same tarball), then reboots", B, hlB)


if __name__ == "__main__":
    main()
