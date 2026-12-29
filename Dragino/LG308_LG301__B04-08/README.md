# Dragino LG308/LG301 — Factory-default `dragino` password for two UID-0 accounts exposes root-level web and SSH access, including the unsigned firmware flash path

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1391 (Use of Weak Credentials); CWE-1188 (Initialization of a Resource with an Insecure Default) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `dragino-lgw--v5.4.1773647212-squashfs-sysupgrade.bin` (lgw-5.4.1773647212, "Dragino-v2", OpenWrt 18.06-SNAPSHOT r22-3055016, ar71xx/generic, build 2026-03-16) |
| SHA-256 | `668bd83aa2b66dc9293f486103f11f8cd26d3a6d6b957e48c5d26bac4b298300` |
| Vendor | Dragino |
| Firmware ID | B04-08 |
| Report date | 2026-12-29 |

## Summary
The firmware ships the same password `dragino` for the two system accounts `root` and `admin` (`/etc/shadow:1-2`), and
both accounts have UID 0 (`/etc/passwd:1-2`). uhttpd protects every page under `/cgi-bin` (the whole web UI,
including the firmware upgrade page) with HTTP Basic authentication against exactly these system passwords
(`/etc/config/http.conf:1-2`), and dropbear accepts password logins of root (`/etc/config/dropbear:2-3`).
Nothing forces a password change: the defaults survive until an administrator changes them by hand
(`www/cgi-bin/system-general.has:12-17`). An attacker on the same L2 segment (the Ethernet LAN, or the
factory WiFi AP whose WPA2 key `dragino+dragino` is also hard-coded, `etc/config/wireless:23-24`) therefore
gets root on the gateway over SSH and root-level CGI execution over HTTP without any prior privilege.
The update path behind that web login performs no signature verification, so the default password alone
allows flashing an arbitrary image.

## Vulnerability Details
**Root cause - shipped credentials.** The SquashFS (offset `0x160000`, xz, big-endian MIPS32r2/musl userland)
contains `/etc/shadow` with MD5-crypt hashes for `root` and `admin`. Re-computing MD5-crypt with the salts found in
the file reproduces both hashes for the password `dragino`; a different guess does not. `admin` is not a
restricted account: it has `uid=0 gid=0` and the shell `/bin/ash`.

![image](image/1_default_credentials.png)

**Where the credentials are enforced.** uhttpd is started by `etc/rc.d/S50uhttpd` with
`-c /etc/config/http.conf -x /cgi-bin` (command line seen in the emulated guest, image 5). Its old-format
rules `<prefix>:<login>:$p$<account>` tell uhttpd to verify the password of `<login>` against the system
password of `<account>`, i.e. `/etc/shadow`. dropbear (`etc/rc.d/S50dropbear`) has `PasswordAuth` and
`RootPasswordAuth` enabled. Both listen on all interfaces (`0.0.0.0:80`, port 22).

![image](image/2_auth_services.png)

**Attacker model.** The stock configuration (`etc/config/network:7-17`, `etc/config/firewall:8-21`) puts `eth0`
and the WiFi AP `wlan0` (`etc/config/wireless:18`) in the `lan` zone with `input ACCEPT` (10.130.1.1/24) and
`eth1` in the `wan` zone with `input REJECT`; uhttpd also sets `rfc1918_filter '1'` (`etc/config/uhttpd:9`).
Reaching the web UI or SSH therefore requires a presence on a directly connected network: the LAN segment or,
because the AP key is `dragino+dragino`, the gateway's own WiFi. This is modelled as `AV:A`.

**What the default session reaches.** All CGI pages are haserl scripts running as root. The firmware page
copies an uploaded file to `/tmp/flash.bin` (`system-firmware.has:11`) and, on "Proceed", runs `sysupgrade`
(`:117/119/125/127`). The only image checks are `fwtool_check_image` (unsigned metadata; returns 0 when the
image has none, `lib/upgrade/fwtool.sh:10-17`) and `platform_check_image` (uImage magic `2705` only,
`lib/upgrade/platform.sh:210-215`). No signature tool is called anywhere in the chain.

![image](image/3_update_path.png)

## Proof of Concept
All paths are relative to this report directory; `<fw>` is the firmware file, `<work>` a scratch directory
(about 300 MB, delete afterwards).

```sh
# 1) full-system emulation with the PoC requests (about 3 minutes, one QEMU VM). <work> must not exist yet;
#    it receives the extracted rootfs (<work>/rootfs) and the initramfs. Raw responses land in
#    poc/logs/emu/run/ (transcript.txt, *.stdout, console.log, observer.log, run.json).
poc/emu/reproduce.sh <fw> <work> poc/logs/emu

# 2) static evidence: numbered excerpts of the vendor files and the same-salt MD5-crypt recomputation
poc/verify_static.sh <fw> <work>/rootfs > poc/logs/verify_static.txt

# 3) excerpt files of image/4 and image/5 (shot.py specs are written to <specdir>)
poc/emu/make_excerpts.py --logs poc/logs --shots <specdir>
```

Equivalent requests against a gateway at `10.130.1.1` (not sent to any real device; the same requests were
sent to the emulated gateway in QEMU, see `poc/logs/emu/run/transcript.txt`):

```sh
curl -i http://10.130.1.1/cgi-bin/home.has                                  # 401 + WWW-Authenticate: Basic realm="dragino-"
curl -i -u root:dragino  http://10.130.1.1/cgi-bin/home.has                 # 200, status page incl. "Firmware: lgw-5.4.1773647212"
curl -i -u admin:dragino http://10.130.1.1/cgi-bin/system-firmware.has      # 200, "Firmware Update" page
ssh -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa root@10.130.1.1 id   # password dragino -> uid=0(root)
```

In the emulation the SSH password was supplied through `SSH_ASKPASS` (no `sshpass` on the server). The
`HostKeyAlgorithms`/`PubkeyAcceptedAlgorithms` options are only needed because this dropbear build (2017.75)
offers nothing but an RSA host key with SHA-1 signatures.

## Emulation Verification
**Level: full-system QEMU (confirmed).** The generic harness (`tools/emu/emu_boot_probe.py`) cannot boot this
image - it aborts before starting QEMU with `ValueError: UCI package name 'http.conf' is not addressable on
the uci bus` (`emulation_evidence/boot.log`). The boot recipe of the earlier Codex pass was therefore reused
and scripted in `poc/emu/`: the unmodified vendor rootfs (plus the matching kernel modules and three lab
hooks, see `poc/emu/prepare.py`) is booted as initramfs with the server's Debian MIPS kernel; the vendor
procd runs the vendor boot scripts, and uhttpd/dropbear are started by their own init scripts.

```sh
qemu-system-mips -name B04-08-poc -M malta -cpu 24Kf -m 256M -smp 1 -accel tcg -nodefaults -display none \
  -monitor none -no-reboot -serial file:<out>/run/console.log -serial file:<out>/run/observer.log \
  -kernel ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd <work>/emu/guest.cpio \
  -append 'console=ttyS0,115200 rdinit=/lab/start rootfstype=ramfs loglevel=7 panic=0' \
  -nic user,model=pcnet,restrict=on,ipv6=off,net=10.130.1.0/24,host=10.130.1.2,hostfwd=tcp:127.0.0.1:40147-10.130.1.1:80,hostfwd=tcp:127.0.0.1:59649-10.130.1.1:22 \
  -nic user,model=pcnet,restrict=on,ipv6=off,net=10.0.3.0/24 -pidfile <work>/emu/vm.pid
```

Evidence of this run is in `poc/logs/emu/` (produced by `poc/emu/reproduce.sh`, 2026-12-28 19:39:36-19:40:43 UTC,
QEMU 10.2.1, uhttpd answered after 46.9 s, QEMU exited with code 0, no process left). Observed:

| # | Request to the live guest | Observed | vs. static analysis |
|---|---|---|---|
| 1 | `GET /cgi-bin/home.has`, no credentials | `HTTP/1.1 401 Authorization Required`, `WWW-Authenticate: Basic realm="dragino-"` | matches `http.conf` |
| 2 | same, `Authorization: Basic` for `root:dragino` | `HTTP/1.1 200 OK`; page contains `Firmware Upgrade` link, `Logout`, `Firmware: lgw-5.4.1773647212` | matches `/etc/shadow:1` |
| 3 | `GET /cgi-bin/system-firmware.has` as `admin:dragino` | `HTTP/1.1 200 OK`; form with `type=file name=uploadfile`, buttons `Upload` / `Proceed` | matches `/etc/shadow:2` |
| 4 | same page, POST multipart `BUTTON=Upload` with a 74-byte dummy file | `200 OK`, "You uploaded a file named poc-dummy-upload.bin ... The file is 74 bytes long", MD5 `95b712b4d53ec6b42a48025491d5ad41` = MD5 of the sent file, i.e. it was staged as `/tmp/flash.bin` | matches `system-firmware.has:11` |
| 5 | control: `root:not-the-password` | `HTTP/1.1 401 Authorization Required` | - |
| 6 | SSH as `root`, password `dragino` (via `SSH_ASKPASS`) | `Authenticated to 127.0.0.1 ([127.0.0.1]:59649) using "password".`, `id` = `uid=0(root) gid=0(root)` | matches `dropbear:2-3` |
| 7 | control: SSH as `root`, wrong password | `Permission denied (publickey,password).`, exit 255 | - |

![image](image/4_emulation_http.png)

![image](image/5_emulation_ssh.png)

The earlier Codex run (`emulation_evidence/`, four boot rounds) had reached the same point without submitting
credentials: `GET /cgi-bin/home.has` returned `HTTP/1.1 401 Authorization Required` (`04-runtime/landing.txt`),
uhttpd on TCP 80 and dropbear on TCP 22 listening (`netstat.txt`), `procd: - init complete -` (`logread.txt:417`).
Its output was used here as corroboration; the credential tests above are new.

Not verified in emulation: the actual flash (`Proceed`/`sysupgrade` was never sent), anything depending on the
board hardware (flash MTDs, WiFi, LoRa), and SSH as `admin`. Limits of the setup: the userland runs under a
substitute 4.19 Malta kernel instead of the AR71xx 4.9.109 board kernel; guest networking is `restrict=on`, so the
firmware's boot-time `S99opkg-update` cannot download (`Failed to establish connection`) and `S99auto_update`
finds no `/dev/mtd6` and removes `/var` (`emulation_evidence/logread.txt:391,404-415`; in this run the lab hook
re-created the `/var -> tmp` symlink on the console); the dropbear build
offers only an `ssh-rsa` host key, so current OpenSSH clients need `-o HostKeyAlgorithms=+ssh-rsa
-o PubkeyAcceptedAlgorithms=+ssh-rsa`. uhttpd listens on TCP 80 only - the configured HTTPS listener
(`etc/config/uhttpd:5-6`) never starts because `px5g`/`openssl` are absent from the image
(`emulation_evidence/file-checks.txt`, `netstat.txt`: 80, 22 and dnsmasq's 53 only), so the Basic credentials
travel in clear text as well.

## Impact
An on-link attacker (LAN side, or anyone within WiFi range who knows the default AP key) authenticates as a
UID-0 account on both management interfaces of every unmodified gateway and obtains:
- a root shell over SSH (`dropbear`), i.e. full control of the Linux system: its configuration, whatever
  credentials and keys are stored on it, and a persistent foothold;
- root-level CGI execution through the web UI, including the firmware upgrade page, whose `sysupgrade` path
  verifies no signature - a custom image can be flashed, which makes the compromise persistent across
  reboots and survives a later password change.

Confidentiality, integrity and availability of the device are all fully compromised (C:H/I:H/A:H).

## Suggested Remediation
1. Do not ship a shared password: give every device a unique `root`/`admin` password (and WiFi PSK), e.g.
   derived from the per-device secret already stored in flash, and print it on the device label.
2. Force a password change at first web login and before any firmware upload or configuration change; keep
   SSH password login and root login disabled until the administrator sets a password.
3. Sign firmware images (`usign` + fwtool metadata with `REQUIRE_IMAGE_METADATA=1`) and verify them in
   `sysupgrade`, so that a leaked credential can no longer be turned into persistent code execution.

## Verification notes
Re-verified against the firmware (SHA-256 matches the queue entry) on 2026-12-29 by extracting the SquashFS
(`unsquashfs -offset 1441792`, 2248 files / 429 symlinks) and reading the files directly:
- Confirmed unchanged: `/etc/shadow:1-2` and both MD5-crypt hashes (`openssl passwd -1 -salt` with the salts
  `MAkVl34c`, `LUZRGIy6`); `/etc/config/http.conf:1-2`; `/www/cgi-bin/system-firmware.has:11,52,54,117-127`;
  `sbin/sysupgrade:191`; `lib/upgrade/platform.sh:177-178,211`; `lib/upgrade/fwtool.sh:10-16`;
  `lib/upgrade/common.sh:218-223`; no `usign`/`ucert`/`openssl` call in the update chain.
- Line-range precision: the original cites `platform.sh:133-213` for `platform_check_image` and
  `sbin/sysupgrade:278-283` for the `--force` branch. The function starts at 133 but continues past 216 with
  other boards; what applies to this product is the shared case at lines 210-216 (`dragino2` is listed at
  177-178; magic check 211-214, `return 0` at 215). The `--force` message (line 281) sits inside the
  `for check` loop at lines 278-288. The quoted line numbers themselves are correct.
- New facts not in the original report: `admin` is UID 0 with a shell (`/etc/passwd:2`); the default WiFi AP
  uses WPA2 with the hard-coded key `dragino+dragino` on the `lan` network (`etc/config/wireless:18,23-24`);
  the WAN zone rejects input by default (`etc/config/firewall:21`), which limits reachability to adjacent
  networks (hence `AV:A`); no code forces a password change; HTTPS never starts for lack of `px5g`/`openssl`.
- Dynamic confirmation (new): the original analysis verified the hashes offline and the Codex pass reached only
  the `401` challenge; this run authenticated with `root:dragino`, `admin:dragino` and `root`/`dragino` over SSH
  (table above), each with a negative control.
- Context: the vendor documents `root/dragino` and `admin/dragino` (and the AP key `dragino+dragino`) in its
  gateway manual, which says `admin` is limited to the web UI; the firmware gives it UID 0 (SSH as `admin`
  was not tested). The defect is the world-wide identical, never-expired credential on root-level services
  combined with an unsigned update path. A quick web search found no existing CVE for these defaults
  (not exhaustive).
- The other findings of the original report (plain-HTTP `opkg` update at boot, unauthenticated MQTT
  `auto_update` trigger, provisioning key) are out of scope of this report and were not re-tested.

## References
- Firmware URL: https://www.dragino.com/downloads/index.php?dir=LoRa_Gateway/LG308-LG301/Firmware/Release/old_release/lgw--build-v5.4.1773647212-20260316-1553/&file=dragino-lgw--v5.4.1773647212-squashfs-sysupgrade.bin
- Firmware ID: B04-08
- Vendor manual documenting the default logins (LG308N, same lgw firmware family): https://docs.dragino.com/docs/LoRaWAN-Gateway/indoor-gateways/lg308n (sections 2.2, 5.6.2, 7.1)
- Original analysis: `analysis_batch_04/runs/B04-08/report.md` (verdict `NO_VERIFY`, issue 2 = default password)
- Raw evidence: `poc/logs/` (this report), `emulation_evidence/` (Codex boot rounds)
