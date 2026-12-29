#!/usr/bin/env python3
"""Build the shot.py specs for the B12-24 report from real evidence files.

Every code block handed to shot.py is copied verbatim from
  * the extracted firmware tree (_work/rootfs/...) or the raw objdump/addr2line output,
  * emulation_evidence/poc-chain-transcript.txt (host-side HTTP transcript of the QEMU run),
  * emulation_evidence/poc-guest-console-extract.txt (guest serial console of the same run).
Lines that are our own annotations / labels start with '#'. Overlong lines are cut with '...'.
"""
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

base = Path(sys.argv[1])
w = base / "_work"
ev = base / "emulation_evidence"
img = base / "image"
specs = w / "shots"
img.mkdir(exist_ok=True)
specs.mkdir(exist_ok=True)
r = w / "rootfs"
elf = r / "kvmapp/server/NanoKVM-Server"
assets = r / "kvmapp/server/web/assets"
MAXW = 168


def cut(s, n=MAXW):
    s = s.rstrip("\r\n")
    tabs = s.count("\t")
    return s if len(s) + tabs * 7 <= n else s[: n - tabs * 7 - 3].rstrip() + "..."


def clip(txt, n=MAXW):
    return "\n".join(cut(l, n) for l in txt.splitlines())


def emit(name, title, code, lang="text", hl=None, start=1):
    sp = {"output": str(img / name), "lang": lang, "start_line": start, "title": title, "code": code}
    if hl:
        sp["hl_lines"] = hl
    (specs / (name.replace(".png", ".json"))).write_text(json.dumps(sp, indent=1))
    print(name, len(code.splitlines()), "lines")


# ---------------------------------------------------------------- 1.png: default password in the server binary
raw = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", "--start-address=0x3a3cc0",
                      "--stop-address=0x3a3d1c", str(elf)], capture_output=True, text=True).stdout.splitlines()
ins = [l for l in raw if re.match(r"\s*[0-9a-f]+:", l)]
ins = [re.sub(r"<NanoKVM-Server/", "<", l) for l in ins]
addrs = [int(re.match(r"\s*([0-9a-f]+):", l).group(1), 16) for l in ins]
a2l = subprocess.run(["go", "tool", "addr2line", str(elf)], input="\n".join(hex(a) for a in addrs),
                     capture_output=True, text=True).stdout.splitlines()
srcs = {}
for k, a in enumerate(addrs):
    fl = a2l[2 * k + 1] if 2 * k + 1 < len(a2l) else "??:0"
    if fl != "??:0":
        srcs[a] = fl.replace("/home/build/NanoKVM/server/", "")
blob = elf.read_bytes()
phoff = struct.unpack_from("<Q", blob, 0x20)[0]
phentsize, phnum = struct.unpack_from("<HH", blob, 0x36)


def v2o(va):
    for i in range(phnum):
        t, fl, off, v, pa, fsz, msz, al = struct.unpack_from("<IIQQQQQQ", blob, phoff + i * phentsize)
        if t == 1 and v <= va < v + fsz:
            return va - v + off
    raise SystemExit("vaddr not mapped")


def at(va, n=24):
    return re.sub(rb"[^\x20-\x7e]", b".", blob[v2o(va):v2o(va) + n]).decode()


t1 = (0x3a3cd0 + (0x5bf << 12)) + 0x85
assert at(t1, 5) == "admin", at(t1, 8)
lines1 = ins[:21]   # 0x3a3cc0 .. 0x3a3d10 (ends right after the bcrypt call and its error branch)
n = len(lines1)
hl1 = [[5, 6], [15, 18]]   # auipc/addi -> "admin"; li a1,0x5 / mv a2,a1 / li a3,0xa / jal bcrypt.GenerateFromPassword
ann = [
    "# --- annotation (verification on the Tsinghua server, go tool addr2line / ELF program headers) ---",
    f"# 0x3a3cd0 {srcs.get(0x3a3cd0)}   0x3a3d04 {srcs.get(0x3a3d04)}   (function authn.defaultDatabase, 0x3a3cb0)",
    f"# auipc t1,0x5bf ; addi t1,t1,0x85  => t1 = 0x{t1:x} ; bytes at 0x{t1:x}: {at(t1, 12)!r}",
    '# "admin" is copied to the stack buffer, then bcrypt.GenerateFromPassword(pw="admin", len=5, cost=10)',
    "# caller: authn.(*Store).loadLocked 0x3a3690 (authn/store.go) -> defaultDatabase() + saveLocked() when no account file exists",
    "# => factory web account admin/admin is compiled into the firmware's server binary",
]
emit("1.png", "/kvmapp/server/NanoKVM-Server: authn.defaultDatabase 0x3a3cc0-0x3a3d10 (authn/store.go:539) - default password literal \"admin\" hashed with bcrypt",
     clip("\n".join(lines1) + "\n" + "\n".join(ann)), hl=hl1)

# ---------------------------------------------------------------- 2.png: vendor web UI confirms the defaults
def snip(path, start_pat, length):
    d = (assets / path).read_text(encoding="utf-8", errors="replace")
    i = d.index(start_pat)
    return i, d[i:i + length]


parts = []
d = (assets / "login-DP50xx1F.js").read_text(encoding="utf-8", errors="replace")
i0 = d.index("e(`auth.tips.reset3`)"); i1 = d.index("`root/root`") + len("`root/root`")
parts += [f"// kvmapp/server/web/assets/login-DP50xx1F.js  (minified, byte offset 0x{i0:x}) - the login page itself prints the accounts:", d[i0:i1]]
o, s = snip("index-D0qehOoP.js", "reset3:`Web default account:`", 52)
parts += ["", f"// kvmapp/server/web/assets/index-D0qehOoP.js  byte offset 0x{o:x} - English i18n strings auth.tips.reset3 / reset4:", s]
o, s = snip("auth-DDoUn759.js", "function t(t,n){let r={username:t,password:n}", 68)
parts += ["", f"// kvmapp/server/web/assets/auth-DDoUn759.js  byte offset 0x{o:x} - login request:", s]
o, s = snip("encrypt-DZrGFrb4.js", "Jt=`nanokvm-sipeed-2024`", 99)
parts += ["", f"// kvmapp/server/web/assets/encrypt-DZrGFrb4.js  byte offset 0x{o:x} - hardcoded AES passphrase used for the password field:", s]
code2 = "\n".join(parts)
hl2 = [[2, 2], [10, 10]]
emit("2.png", "Firmware web UI (/kvmapp/server/web/assets): default accounts admin/admin + root/root, /api/auth/login, hardcoded AES key",
     clip(code2, 230), lang="javascript", hl=hl2)

# ---------------------------------------------------------------- 3.png: offline update - checksum comes from the uploader
app = (w / "dis_app.txt").read_text().splitlines()


def fn(name):
    out, on = [], False
    for l in app:
        if l.startswith(f"==== NanoKVM-Server/service/application.{name} "):
            on = True
            continue
        if on and l.startswith("===="):
            break
        if on:
            out.append(l)
    return out


def pick(lines, needles):
    res = []
    for l in lines:
        if any(nd in l for nd in needles):
            res.append(l)
    return res


def tidy(l):
    l = re.sub(r"/home/build/NanoKVM/server/", "", l)
    l = l.replace("NanoKVM-Server/", "").replace("github.com/gin-gonic/gin.", "gin.")
    l = re.sub(r'\s+-tramp\d+', '', l)
    lit = {0x9769fb: 17, 0x96b648: 7, 0x98b5a1: 32}   # exact length of the Go string literal at that rodata address
    def note(m):
        a = int(m.group(2), 16)
        return m.group(1) + m.group(3)[:lit.get(a, 26)] + '"'
    l = re.sub(r'([^;]*; @(0x[0-9a-f]+) ")([^"]*)"', note, l)
    l = l.replace("\t", "  ")
    l = re.sub(r"\s+-> .*$", "", l)
    l = l.replace("/home/build/go/pkg/mod/github.com/sirupsen/logrus@v1.9.3/", "logrus@v1.9.3/")
    return re.sub(r" {2,}", "  ", cut(l.strip(), 150))


sel = pick(fn("offlineUpdate"), ["@0x9769fb", "net/textproto.MIMEHeader.Get", "application.parseSHA256Checksum",
                                "net/http.(*Request).MultipartReader", "service/application.processUpload",
                                "service/application.inspectUpdateArchive", "service/application.extractUpdateArchive",
                                "service/application.validateExtractedPackage", "service/application.installPreparedPackage"])
sel = [tidy(l) for l in sel]
rs = pick(fn("restartServices"), ["@0x96b648", "@0x98b5a1", "os/exec.Command"])
rs = [tidy(l) for l in rs]
m = re.search(rb"\^nanokvm_\[0-9\]\+\\\.\[0-9\]\+\\\.\[0-9\]\+\\\.tar\\\.gz\$", blob)
name_re = m.group(0).decode()
code3 = "\n".join([
    "# NanoKVM-Server (Go 1.25, unstripped) - llvm-objdump + go tool addr2line; string/call sites only",
    "# service/application.offlineUpdate  0x4e5858-0x4e6128   (handler of POST /api/application/update/offline)",
] + sel + [
    "",
    "# service/application.restartServices  0x4e4720-0x4e47e0",
] + rs + [
    "",
    f"# rodata file offset 0x{m.start():x}: package-name regex accepted by the server: {name_re}",
    "# no signature verification function exists in the binary: only service/application.verifySHA256Checksum (sha256 of the",
    "# uploaded file) is compared against the value parsed from the client-supplied X-SHA256-Checksum header",
])
n3 = len(code3.splitlines())
hl3 = [[3, 4]]
for i, l in enumerate(code3.splitlines(), 1):
    if l.startswith("#"):
        continue
    if "verifySHA256" in l or "processUpload" in l or "installPreparedPackage" in l or "os/exec.Command" in l:
        hl3.append(i)
emit("3.png", "NanoKVM-Server service/application.offlineUpdate (update_offline.go:43) - integrity value taken from the client header X-SHA256-Checksum; no signature",
     code3, hl=hl3)

# ---------------------------------------------------------------- 4_emulation.png: default credential login on the QEMU guest
con = (ev / "poc-guest-console-extract.txt").read_text(errors="replace").splitlines()
tr = (ev / "poc-chain-transcript.txt").read_text(errors="replace").splitlines()
head = [l for l in con if re.search(r"Linux version|\] Copy no-video|Entering runlevel|\] WEB_READY|NanoKVM-Server pid=623|81685c41.*  /tmp/server|SSH does not start|LISTEN.*:80", l)]
head = [re.sub(r"^\d+:", "", l) for l in head]
seen = set(); head = [h for h in head if not (h in seen or seen.add(h))]
head = [re.sub(r"\(debian-kernel@lists\.debian\.org\) \(riscv64-linux-gnu-gcc-14 \(Debian 14\.2\.0-19\) 14\.2\.0, GNU ld \(GNU Binutils for Debian\) 2\.44\)", "(Debian 14.2.0 gcc, binutils 2.44)", l) for l in head]
body = []
on = False
for l in tr:
    if l.startswith("target "):
        on = True
    if on:
        body.append(l)
    if l.startswith("< {\"code\":0,\"msg\":\"success\",\"data\":{\"users\""):
        break
code4 = "\n".join([
    "# QEMU full-system guest: nanokvm-20261217-2.5.4.img.xz (riscv64), factory state, serial console (poc-console-run3.log):",
] + head + [
    "",
    "# host -> http://127.0.0.1:46324 (QEMU hostfwd to guest 10.0.2.15:80), poc/nanokvm_chain_poc.py (poc-chain-transcript.txt):",
] + body)
n4 = len(code4.splitlines())
hl4 = []
for i, l in enumerate(code4.splitlines(), 1):
    if l.startswith(("< {\"code\":0,\"msg\":\"success\",\"data\":null", "[+] default", "< Set-Cookie: nano-kvm-token", "< {\"code\":0,\"msg\":\"success\",\"data\":{\"isUpdated\"")):
        hl4.append(i)
emit("4_emulation.png", "Emulation (QEMU riscv64, NanoKVM 2.5.4 factory image): admin/admin login accepted, isUpdated:false, admin permissions incl. update/terminal",
     clip(code4, 236), hl=hl4)

# ---------------------------------------------------------------- 5_emulation.png: unsigned update accepted, root hook executed
k0 = next(k for k, l in enumerate(tr) if l.startswith("$ POST /api/application/update/offline"))
up = [l for l in tr[k0:] if l.startswith(("$ POST /api/application/update/offline", "< {\"code\":-1,\"msg\":\"update failed: sha256", "< {\"code\":0,\"msg\":\"success\""))]
srv = [re.sub(r"^\d+:", "", l) for l in con if re.search(r"user logged in: admin|failed to verify install package", l)]
aft = [re.sub(r"^\d+:", "", l) for l in con if re.search(r"^PoC hook executed|^uid=0\(|^marker written|^installed version file|^/root/old:|^kvm +kvm_system|^/root/\.kvmcache|^-rwxr-xr.* /(kvmapp|root/old)/version|NanoKVM-Server pid=748|^\[B12\] AFTER_UPDATE_(BEGIN|END)", l)]
seen5 = set(); aft = [h for h in aft if not (h in seen5 or seen5.add(h))]
code5 = "\n".join(up + ["", "# guest serial console of the same run:"] + srv + aft[:1] + aft[9:12] + [aft[-7], aft[-6], aft[-5], aft[-4], aft[-3]])
seen5 = set(); aft = [h for h in aft if not (h in seen5 or seen5.add(h))]
code5 = "\n".join(up + ["", "# guest serial console of the same run (server log lines, then the root reporter's post-install view):"] + srv + aft)
n5 = len(code5.splitlines())
hl5 = [1, 1, 4, 4]
for i, l in enumerate(code5.splitlines(), 1):
    if l.startswith(("PoC hook executed", "uid=0(", "marker written", "installed version file")):
        hl5.append(i)
emit("5_emulation.png", "Emulation: attacker-built update accepted with its own SHA-256 (no signature), installed, hook executed as uid=0 by S95nanokvm restart",
     clip(code5, 180), hl=hl5)
