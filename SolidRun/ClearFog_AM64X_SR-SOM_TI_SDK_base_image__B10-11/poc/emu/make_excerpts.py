#!/usr/bin/env python3
"""make_excerpts.py — build the screenshot texts (and shot.py specs) from the RAW emulation transcripts.

usage: make_excerpts.py <poc/logs dir> <report_dir> <spec_out_dir>

Every line of an excerpt is copied verbatim from a file in <logs dir> (1-based line ranges are given below,
`cat -n` numbering). Only noise is removed, and only by these mechanical rules:
  * blank lines and the end-of-command marker lines ("EOC<digits>") are dropped;
  * the "; echo EOC<digits>$?" suffix is cut from echoed command lines;
  * the duplicated tty echo of a command (the same text echoed once by the tty and once by readline) is dropped;
  * repeated identical prompt/answer pairs are collapsed with an explicit "[... n identical lines omitted ...]" note.
The result is written next to the raw files as excerpt_*.txt so that each screenshot can be re-checked by hand.
"""
import json
import os
import re
import sys

LOGS, RD, SPEC_OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(SPEC_OUT, exist_ok=True)


def load(name):
    return open(os.path.join(LOGS, name), encoding="utf-8", errors="replace").read().split("\n")


def take(lines, ranges):
    out = []
    for a, b in ranges:
        out.extend(lines[a - 1:b])
    return out


def denoise(lines, collapse_after=2):
    out = []
    for ln in lines:
        if not ln.strip() or re.fullmatch(r"EOC\d+\d*", ln.strip()):
            continue
        ln = re.sub(r"; echo EOC\d+\$\?", "", ln)
        out.append(ln.rstrip())
    # drop the duplicated tty echo of a command when the next line is the prompt + the same text
    res = []
    for i, ln in enumerate(out):
        nxt = out[i + 1] if i + 1 < len(out) else ""
        if not ln.startswith("[PoC") and not ln.startswith("root@") and nxt.startswith("root@") and nxt.endswith(ln) \
                and len(ln) > 8:
            continue
        res.append(ln)
    if collapse_after is not None:
        # collapse runs of the same line (e.g. repeated "root@127.0.0.1's password:"), keeping context lines
        final = []
        i = 0
        while i < len(res):
            j = i
            while j + 1 < len(res) and res[j + 1] == res[i]:
                j += 1
            n = j - i + 1
            final.extend([res[i]] * min(n, collapse_after))
            if n > collapse_after:
                final.append("[... %d identical lines omitted ...]" % (n - collapse_after))
            i = j + 1
        res = final
    return res


def find(lines, needle):
    hits = [i + 1 for i, ln in enumerate(lines) if needle in ln]
    if not hits:
        raise SystemExit("needle %r matched no line" % needle)
    return hits


def emit(key, title, header, body, must):
    text = [h for h in header if h] + [""] + body
    path = os.path.join(LOGS, "excerpt_%s.txt" % key)
    open(path, "w", encoding="utf-8").write("\n".join(text) + "\n")
    hl = sorted({n for m in must for n in find(text, m)})
    spec = {"output": os.path.join(RD, "image", key + ".png"), "lang": "text", "start_line": 1,
            "hl_lines": hl, "title": title, "code": "\n".join(text) + "\n"}
    json.dump(spec, open(os.path.join(SPEC_OUT, key + ".json"), "w"), indent=1)
    print("%-28s %3d lines, hl=%s" % (key, len(text), hl))


tel = load("telnet_session.txt")
ssh = load("ssh_session.txt")
ctl = load("control_session.txt")
lan = load("vm_launch_r2.txt")
# ssh_session.txt lines are selected by content (the file is full of debug1: noise)
SSH_RX = [r"debug1: Local version string .*", r"debug1: Remote protocol version 2\.0, remote software version dropbear_2022\.83",
          r"debug1: Authenticating to 127\.0\.0\.1:22312 as 'root'", r"debug1: SSH2_MSG_SERVICE_ACCEPT received",
          r'Authenticated to 127\.0\.0\.1 .* using "none"\.', r"debug1: Sending command: .*",
          r"uid=0\(root\) gid=0\(root\) groups=0\(root\)", r"am64xx-sr-som", r"root::15069:0:99999:7:::"]
ssh_lines = [ln.rstrip() for ln in ssh if any(re.fullmatch(rx, ln.rstrip()) for rx in SSH_RX)]
assert len(ssh_lines) == 9, ssh_lines

Q = "# QEMU (full system, TCG): qemu-system-aarch64 -M virt -m 2048 -accel tcg,thread=multi -cpu cortex-a53 -smp 4 -kernel <vendor /boot/Image>"
Q2 = "#   -append 'console=ttyAMA0,115200 root=/dev/vda2 rootwait rw' -drive <the .wic through a qcow2 overlay> -device virtio-blk-device"
Q3 = "#   -netdev user,restrict=on,hostfwd=tcp:127.0.0.1:22312-:22,hostfwd=tcp:127.0.0.1:23312-:23 -device virtio-net-device,netdev=n0   (full cmd: poc/logs/vm_launch_r2.txt)"
SRC_T = "# source: poc/logs/telnet_session.txt  (host 127.0.0.1:23312 -> emulated device telnetd :23, captured %s)" % tel[12][5:20].replace(" SENT]", "")
SRC_S = "# source: poc/logs/ssh_session.txt   (OpenSSH 10.2 client under a pty, host 127.0.0.1:22312 -> emulated device dropbear :22)"

# ---- 3: telnet, unauthenticated root ---------------------------------------------------------------
emit("3_emulation", "Full-system QEMU — telnetd (23): root shell with NO password (real transcript)",
     [lan[2].strip(), Q, Q2, Q3, SRC_T],
     denoise(take(tel, [(8, 19), (26, 29), (37, 65)]), collapse_after=None),
     ["login:", "SENT] 'root", "whoami", "uid=0(root)", "root            pts/0", "root::15069",
      "DROPBEAR_EXTRA_ARGS", ":::23", ":::22"])

# ---- 4: ssh, blank password via "none" ------------------------------------------------------------
emit("4_emulation_ssh", "Full-system QEMU — dropbear (22) with -B: OpenSSH client authenticated via \"none\", no password prompt",
     [lan[2].strip(), Q, Q2, Q3, SRC_S],
     ssh_lines
     + ["# --- from the telnet root shell (poc/logs/telnet_session.txt) ---"]
     + denoise(take(tel, [(68, 69), (82, 88), (92, 97)]), collapse_after=None),
     ["dropbear_2022.83", "using \"none\"", "uid=0(root)", "dropbear_rsa_host_key -B",
      "Auth succeeded with blank password", "blank password; authenticated", "ROOT LOGIN"])

# ---- 5: negative controls + write to the boot partition --------------------------------------------
ctl_b = take(ctl, [(60, 69)]) + ["[... 8 identical prompt / empty-answer pairs omitted ...]"] + take(ctl, [(92, 97)])
HDR5 = [lan[2].strip(), Q, Q2, Q3,
       "# source: poc/logs/control_session.txt + telnet_session.txt (all commands run in the unauthenticated telnet root shell)"]
body5 = ["# --- control A: dropbear WITHOUT -B on 127.0.0.1:2222, image's own dbclient, empty password ---"] \
    + denoise(take(ctl, [(41, 42), (47, 57)]), collapse_after=None) \
    + ["", "# --- control B: dropbear -B -w (root logins disallowed) on 127.0.0.1:2223 ---"] \
    + denoise(ctl_b, collapse_after=None) \
    + denoise(take(ctl, [(112, 115)]), collapse_after=None) \
    + ["", "# --- impact: the unauthenticated root shell mounts the boot partition (/dev/vda1) and creates a file ---"] \
    + denoise(take(tel, [(101, 105), (110, 111)]), collapse_after=None)
emit("5_emulation_control", "Full-system QEMU - negative controls (same binary, same blank root password) + write to the boot partition",
     HDR5, body5,
     ["uid=0(root)", "CTLA_LOGIN_OK", "CTLB_RC=1", "Remote closed the connection", "PAM password auth succeeded",
      "root login rejected", "B10-11-POC.TXT", "u-boot.img"])

# ---- 1 + 2: static evidence (output of poc/verify_static.sh) ---------------------------------------
st = load("verify_static.txt") if os.path.exists(os.path.join(LOGS, "verify_static.txt")) else []
if st:
    st = [ln.replace(RD + "/_work/", "$W/") for ln in st]
    cut = [i for i, ln in enumerate(st) if ln.startswith("$ ls -l $R/etc/systemd/system/sockets.target.wants")][0]
    emit("1_root_cause", "rootfs partition p2 (ext4) — /etc/shadow:1, /etc/pam.d/common-auth:11, /etc/default/dropbear:1, dropbear@.service:9",
         ["# output of poc/verify_static.sh <rootfs> <boot>  (R = extracted rootfs, read-only)"],
         denoise(st[:cut], collapse_after=None),
         ["1:root::", "empty password field: root", "nullok", 'DROPBEAR_EXTRA_ARGS=" -B"', "9:ExecStart",
          "3cdf0 Auth succeeded", "3dc8d -B"])
    end = [i for i, ln in enumerate(st) if ln.startswith('$ grep -n "" $R/etc/opkg/opkg.conf')][0]
    emit("2_services_enabled", "rootfs partition p2 (ext4) — dropbear.socket and telnetd.service enabled by default, no firewall rules",
         ["# output of poc/verify_static.sh <rootfs> <boot>  (R = extracted rootfs, read-only)"],
         denoise(st[cut:end], collapse_after=None),
         ["dropbear.socket ->", "telnetd.service ->", "5:ListenStream=22", "26:ExecStart=/usr/sbin/telnetd",
          "usr/sbin/telnetd ->", "900d8 /bin/login", "9", "0 etc/iptables/iptables.rules"])
print("done")
