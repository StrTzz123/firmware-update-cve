#!/usr/bin/env python3
"""Assemble the two B14-04 emulation transcripts from the REAL captured logs of the jail runs and write the
shot.py specs.  Every line that is not marked as an annotation ('### ' section titles, '# [note]' lines, the
'# [emu]' header block, '... (N lines omitted...)' markers) is copied verbatim from <work>/l2/<case>.out|.err.

usage: make_transcript.py <work> <report_dir>
"""
import json
import os
import sys

W, RD = sys.argv[1], sys.argv[2]
L2 = os.path.join(W, "l2")


def rd(name):
    with open(os.path.join(L2, name), encoding="utf-8", errors="replace") as f:
        return f.read().split("\n")


def idx(lines, prefix, start=0):
    for i in range(start, len(lines)):
        if lines[i].startswith(prefix):
            return i
    raise SystemExit(f"marker {prefix!r} not found")


def fidx(lines, needle, start=0):
    for i in range(start, len(lines)):
        if needle in lines[i]:
            return i
    raise SystemExit(f"marker {needle!r} not found")


def omit(n, what=""):
    return f"... ({n} lines omitted{': ' + what if what else ''})"


def sha_short(h):
    return h[:12] + "..." + h[-4:]


OUT, ERR, SHA = {}, {}, {}
for n in ("official", "attack", "tampered"):
    OUT[n] = rd(f"{n}.out")
    ERR[n] = [l for l in rd(f"{n}.err") if l != ""]
    o = OUT[n]
    i = idx(o, f"$ openssl dgst -sha256 -r /emu/images/{n}.bin")
    SHA[n] = o[i + 1].split(" ")[0]

# ------------------------------------------------------------------ image 6
A, T = OUT["attack"], OUT["tampered"]
s6 = [
    "# [emu] B14-04 emulation, Level 2 = qemu-arm 10.2.1 user mode. Jail = the firmware's own rootfs (nand-rootfs.tgz,",
    "# [emu] 7.3.14r29337) in a chroot, uid 0 inside private user/mount/pid/net namespaces. The vendor updater runs",
    "# [emu] unmodified: /sbin/fw_upgrade, /lib/fw_upgrade/*.sh, busybox 1.14.2, openssl 1.0.0p, /etc/fw_key.pem.",
    "# [emu] Non-vendor helpers in the jail (forced by the unprivileged container): qemu-arm; a static x86-64 trampoline",
    "# [emu] in front of every vendor executable (the container has no binfmt_misc); a `mount` shim that replaces",
    "# [emu] `mount -o loop <image>` by a bind mount of the host unsquashfs extraction of the same image file (loop",
    "# [emu] devices are denied). All other lines are captured output of the jail run; '###', '# [note]' and '# [emu]' lines are annotations.",
]
s6 += A[idx(A, "# guest identity:"):idx(A, "# guest identity:") + 3]
s6 += [
    "",
    f"### [2] attack.bin (sha256 {SHA['attack']}) - signature.lst := ./signed.bin (the genuine signed byte stream),",
    "###     genuine signature.bin kept, unsigned install + unsigned nand-rootfs.tgz added",
]
i = idx(A, "$ openssl dgst -sha256 -r /emu/images/attack.bin")
s6 += A[i:i + 2]
s6 += A[idx(A, "$ /sbin/fw_upgrade"):]
while s6 and s6[-1] == "":
    s6.pop()
s6 += ["# [emu] ---- stderr of the run ----"] + ERR["attack"]
s6 += [
    "",
    "# [note] fw_upgrade exits 1 on every successful --no-reboot run, including the official image (image 7):",
    "# [note] upgrade_execute() sets error=0 in the same shell, so `[ -z \"$error\" ]` at sbin/fw_upgrade:236 is false.",
    "# [note] The web UI reads /data/upgrade.status instead.",
    "",
    f"### [3] control: tampered.bin (sha256 {SHA['tampered']}) - official layout, the listed file install modified",
]
i = idx(T, "$ openssl dgst -sha256 -r /emu/images/tampered.bin")
s6 += T[i:i + 2]
s6 += T[idx(T, "$ /sbin/fw_upgrade"):]
while s6 and s6[-1] == "":
    s6.pop()
s6 += ["# [emu] ---- stderr of the run ----"] + ERR["tampered"]


def hl(lines, wanted):
    out = []
    for i, l in enumerate(lines, 1):
        if any(l.startswith(w) for w in wanted):
            out.append(i)
    return out


hl6 = hl(s6, [
    "ATTACKER install: executed by the vendor updater as uid=0(root)",
    "ATTACKER install: unsigned nand-rootfs.tgz staged",
    "PWNED-B14-04",
    "Firmware image signature invalid!",
    "ERROR: Firmware not signed!",
    "ls: /data/upgrade: No such file or directory",
])

# ------------------------------------------------------------------ image 7
O = OUT["official"]
VERIFY = "$ cat $(cat signature.lst) | openssl dgst -sha256 -signature signature.bin -verify /etc/fw_key.pem"
CAT = "$ cat $(cat signature.lst) | openssl dgst -sha256 -r"
s7 = [
    "# [emu] B14-04 emulation, Level 2 (same jail as image 6). The device-side verification command line of",
    "# [emu] upgrade.sh:233-234, run on each image with the vendor openssl 1.0.0p and /etc/fw_key.pem: selected commands",
    "# [emu] and their verbatim output. '###', '# [note]' / '# [emu]' and '... (N lines omitted...)' lines are annotations.",
    "",
    f"### [1] official.bin = the vendor release file, unchanged (sha256 {SHA['official']})",
]
i = idx(O, "$ openssl dgst -sha256 -r /emu/images/official.bin")
s7 += O[i:i + 2]
i = idx(O, "$ mkdir -p /emu/chk")
s7 += O[i:i + 4]
a, b = idx(O, "$ cat signature.lst"), idx(O, "$ openssl dgst -sha256 -r signature.bin")
lst = O[a + 1:b]
s7 += [O[a]] + lst[:4] + [omit(len(lst) - 5)] + [lst[-1]]
s7 += [omit(17, "openssl dgst -sha256 -r signature.bin -> 85a7e420...; openssl dgst -sha256 -r $(cat signature.lst): 15 per-file digests")]
i = idx(O, CAT)
s7 += O[i:i + 2]
i = idx(O, VERIFY)
s7 += O[i:i + 3]
s7 += [
    "",
    f"### [2] attack.bin (sha256 {SHA['attack']}) - signature.lst replaced by ./signed.bin, unsigned install + unsigned",
    "###     nand-rootfs.tgz added",
]
i = idx(A, "$ openssl dgst -sha256 -r /emu/images/attack.bin")
s7 += A[i:i + 2]
a, b = idx(A, "$ ls -l"), idx(A, "$ cat signature.lst")
s7 += A[a:b]
a, b = idx(A, "$ cat signature.lst"), idx(A, "$ openssl dgst -sha256 -r signature.bin")
s7 += A[a:b]
s7 += A[b:b + 2]
s7 += [omit(2, "openssl dgst -sha256 -r $(cat signature.lst) -> the same digest for ./signed.bin")]
i = idx(A, CAT)
s7 += A[i:i + 2]
i = idx(A, VERIFY)
s7 += A[i:i + 3]
s7 += [
    "",
    f"### [3] tampered.bin (sha256 {SHA['tampered']}) - control: official layout, the listed file install modified",
]
i = idx(T, "$ openssl dgst -sha256 -r /emu/images/tampered.bin")
s7 += T[i:i + 2]
b = idx(T, "$ openssl dgst -sha256 -r signature.bin")
s7 += T[b:b + 2]
a, c = idx(T, "$ openssl dgst -sha256 -r $(cat signature.lst)"), idx(T, CAT)
pf = T[a + 1:c]
k = [j for j, l in enumerate(pf) if l.endswith("*./install")][0]
s7 += [T[a]] + [omit(k)] + [pf[k]] + [omit(len(pf) - k - 1)]
i = idx(T, CAT)
s7 += T[i:i + 2]
i = idx(T, VERIFY)
s7 += T[i:i + 3]
s7 += [
    "",
    "### [1] official.bin through the unmodified vendor updater (baseline for image 6, same command line)",
]
f0 = idx(O, "$ /sbin/fw_upgrade")
u = idx(O, "[xh mount shim] umount /tmp/upgrade")
s7 += O[f0:f0 + 4] + [omit(u - f0 - 4, "the vendor install restarts httpd/tdcontrol in the jail; md5sum -c checksums: 5 files OK")]
lg = idx(O, "# ---- /data/upgrade.log ----")
cv = idx(O, "Current Version:", lg)
fi = idx(O, "Firmware preparation finished...", lg)
du = idx(O, "# ---- /data/upgrade ----", fi)
s7 += O[u:lg + 6] + [omit(cv - lg - 6, "the installer status file is appended to the log (repeats the three status lines)")]
s7 += O[cv:fi + 1]
ee = idx(O, "== End of installer log ==", fi)
s7 += [omit(ee - fi - 1)] + O[ee:du + 1]
while O and O[-1] == "":
    O.pop()
s7 += [omit(len(O) - du - 1, "listing and SHA-256 of the 17 staged official files")]
E = ERR["official"]
s7 += ["# [emu] ---- stderr of the run ----", E[0], omit(len(E) - 2, "logger echoes of the installer; tar errors of upgrade_save_files (no settings daemon in the jail)"), E[-1]]
s7 += [
    "",
    "# [note] Same exit code 1 as the attack run (vendor quirk, see image 6); the difference between accepted and rejected",
    "# [note] images is the log ('Installing firmware image' vs 'ERROR: Firmware not signed!') and /data/upgrade.status.",
]

# ------------------------------------------------------------------ Level 1 attempt (real console logs)
def console(name):
    with open(os.path.join(W, "l1", name), encoding="utf-8", errors="replace") as f:
        return [l.rstrip() for l in f.read().split("\n")]


C = console("l1_probe.log")             # IotAgentQemu harness boot probe
P = console("l1_probe_kernel.log")     # static syscall probe as PID 1
M = console(os.path.join("min", "console.log"))   # vendor dynamic busybox as PID 1
s7 += [
    "",
    "### Level 1 attempt - full-system QEMU boot of the vendor rootfs with the IotAgentQemu harness (kernel vmlinuz-6.1.0-50-armmp)",
    '# [emu] $ emu_boot_probe.py --rootfs <vendor rootfs, nand-rootfs.tgz> --probe "GET /"     [qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512]',
]
a = fidx(C, "Freeing unused kernel image")
b = fidx(C, "Hardware name: Generic DT based system", a)
e = fidx(C, "---[ end Kernel panic", b)
s7 += C[a:b + 1] + [omit(e - b, "panic backtrace")]
s7 += [
    '# [emu] $ qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 256 -kernel vmlinuz-6.1.0-50-armmp -initrd probe.cpio.gz -append "console=ttyAMA0 rdinit=/init"',
    "# [emu]   /init = a 1 KB static ARM stub that issues single syscalls and prints the result with EABI write(2):",
]
r = fidx(P, "Run /init as init process")
k = fidx(P, "Kernel panic", r)
s7 += [omit(r, "kernel boot messages")] + P[r:k + 1]
s7 += [
    "# [emu] $ qemu-system-arm ... -initrd min.cpio.gz -d int     [/init = the vendor's dynamically linked bin/busybox with its lib/*.so, nothing else]",
]
r = fidx(M, "Run /init as init process")
k = fidx(M, "Kernel panic", r)
s7 += [omit(r, "kernel boot messages")] + M[r:k + 1]
s7 += [
    "# [note] 0xfffffffc = -ENOSYS. The harness kernel is EABI-only (config-6.1.0-50-armmp: CONFIG_AEABI=y, CONFIG_OABI_COMPAT is not set) and",
    "# [note] ignores the syscall number encoded in `svc #0x9xxxxx`. The vendor loader ld-uClibc.so.0 (uClibc 0.9.29) uses that legacy",
    "# [note] OABI encoding at all 15 of its call sites, so PID 1 dies in the loader before main() (0x0b = SIGSEGV, no BusyBox banner).",
    "# [note] No kernel with OABI support (removed in Linux 4.20) is available on the server -> Level 2 (qemu-arm user mode) was used.",
]

hl7 = hl(s7, [
    "cb5b7b715ff717399794b205f4b86c9e51e5b47aa02e50ba7f2cd0abf282c6ba *stdin",
    "Verified OK",
    "Verification Failure",
    "51a3b06cb026b8579e1a9b47c6fb55acefe8455e1f5341dba23032938eb4e8c2 *./install",
    "Installing firmware image ... ",
])


def ranges(nums):
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append([start, prev] if start != prev else start)
            start = prev = n
    if start is not None:
        out.append([start, prev] if start != prev else start)
    return out


for name, lines, hlines, title in (
    ("6", s6, hl6, "B14-04 Emulation Verification (Level 2, qemu-arm user mode): unmodified vendor /sbin/fw_upgrade on the attack image and on the tampered control"),
    ("7", s7, hl7, "B14-04 Emulation Verification (Level 2): vendor verification command line on official / attack / tampered images; official baseline"),
):
    txt = os.path.join(L2, f"shot{name}.txt")
    with open(txt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    spec = {
        "output": os.path.join(RD, "image", f"{name}_emulation.png"),
        "lang": "text", "start_line": 1, "hl_lines": ranges(hlines), "title": title, "code_file": txt,
    }
    with open(os.path.join(L2, f"shot{name}.json"), "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=1)
    print(f"image {name}: {len(lines)} lines, max width {max(len(l) for l in lines)}, highlighted lines {ranges(hlines)}")
print("image sha256:", {k: v for k, v in SHA.items()})
