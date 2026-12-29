# LevelOne WAP-8123 V2 — Hard-coded root password is re-applied at every boot and opens a root telnet shell and the unsigned firmware update path

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials); secondary: CWE-347 (Improper Verification of Cryptographic Signature), CWE-306 (Missing Authentication for a Critical Function) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (8.8 with AV:N where tcp/23 is reachable beyond the local segment) |
| Affected firmware | `WAP-8123-V2-S-Build20230824175049-EN.zip` → `WAP-8123-V2-S-Build20230824175049-EN.ubin` (QSDK `QCA9558.LN`, Linux 4.4.60, BusyBox 1.28.3, MIPS32r2 big-endian) |
| SHA-256 | zip `73b2cb5148c75b40d952a1883f17928c2dd2735081595afb022d7b9c0b579ebe`; .ubin `0cb5d8c25fd9f30cd7024486423921d46871ac83bea29a73f5c718a73d352d02` |
| Vendor | LevelOne |
| Firmware ID | B10-24 |
| Report date | 2026-12-29 |

## CVE Submission Summary

LevelOne WAP-8123 V2 firmware sets a vendor-wide hard-coded root password on every boot while Telnet is enabled by default, giving adjacent unauthenticated attackers immediate root access. Full-system QEMU execution with the unmodified vendor userland confirmed login with the hard-coded credential and its restoration after an administrator password change and reboot.

- **Affected Product & Firmware:** LevelOne WAP-8123 V2, `WAP-8123-V2-S-Build20230824175049-EN.zip` / `.ubin` (QSDK `QCA9558.LN`, Linux 4.4.60, MIPS32r2 big-endian).
- **Vulnerability Type & CWE:** CWE-798 (Use of Hard-coded Credentials); secondary CWE-347 (Improper Verification of Cryptographic Signature) and CWE-306 (Missing Authentication for a Critical Function).
- **Vulnerable Component / Function:** `etc/init.d/configinit` (`S98configinit`, line 35) invoking `usr/sbin/chpasswd.sh`; `usr/sbin/systemconf` starting `telnetd`; `sbin/sysupgrade` / `platform_check_image_ioe`.
- **Attack Vector & Preconditions:** Adjacent network reachability to TCP/23 (LAN segment or associated Wi-Fi client); no privileges or user interaction required (`8.8 CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Confirmed Impact:** Root shell (`uid=0`), password reset on every reboot that defeats administrator changes, and access to a firmware update chain with no signature verification.

## Summary

The boot script `etc/init.d/configinit` (started as `S98configinit`) sets the password of the Linux
`root` account to the hard-coded string `476t*_f0%g09y` every time the device boots. The same boot
starts BusyBox `telnetd` on all interfaces (`:::23`) and Telnet is enabled in the factory-default
configuration, so any host on the LAN segment or any associated Wi-Fi client can log in as root
without user interaction. Because the password is written on every boot, an administrator cannot
keep a different root password. Root access also reaches a firmware update path without any
signature verification. All of this was reproduced in full-system QEMU with the unmodified vendor rootfs.

## Vulnerability Details

### 1. Hard-coded root password, re-applied on every boot (CWE-798)

`etc/init.d/configinit:35` runs unconditionally inside `start()`, before any branch of the script:

![image](image/1.png)

`usr/sbin/chpasswd.sh` (lines 18-20) writes `root:<password>` to `/tmp/tmpchpw` and pipes it into
BusyBox `chpasswd`, which stores an MD5-crypt hash in `/etc/shadow`. The shadow file shipped in the
image has an **empty** root password (`etc/shadow:1` = `root::0:0:99999:7:::`), but that state never
survives a boot: the running device always carries the vendor-wide hard-coded credential.

![image](image/2.png)

### 2. Network exposure: telnetd enabled by default

`configinit:66` starts `systemconf init`. The command strings of `usr/sbin/systemconf` include
`telnetd` launch strings at file offsets 0x7ae8, 0x7b0c (`telnetd >/dev/null 2>&1 &`, vaddr 0x407b0c)
and 0x7d8c (`telnetd &`), and the default configuration has `enable_telnet="1"`
(`etc_ro/defconfig/def_misc.conf:14`, same in the factory config). No iptables rule for tcp/23 exists:
the only firewall commands in the image are the `iptables` strings of `systemconf` (WAN web access,
ping, port forwarding, VPN passthrough). The web UI has a "Telnet" switch
(`www/desktop/views/system/dev_manage.html:71-80`) that is on by default.

### 3. An administrator cannot keep a changed root password

Line 35 is executed by `S98configinit` on every start: after any reboot or power loss the root
account is back to `476t*_f0%g09y`, even if the administrator had changed it with `passwd`/`chpasswd`
(the web UI's password dialog changes the web account `sys_user.userpwd`; `chpasswd` is referenced by
nothing but `configinit` and `chpasswd.sh`). "Emulation Verification" shows this with a real guest reboot.

### 4. Secondary: root shell without any login on the invalid-MAC branch (CWE-306)

If the board MAC data (`/dev/mtdblock5`, read by `macmanage get`) is missing or a placeholder,
`configinit:42-58` runs `killall telnetd; telnetd -l /bin/sh &` (lines 52-53) — a root shell with no
password prompt — and blocks in `checkmac_agent 192.168.0.255`. The condition depends on the device's
calibration data and was not found to be triggerable remotely (reported as a hardening issue).

### 5. What the root shell reaches: an update chain without any signature check (CWE-347)

Every update entry point ends in `sbin/sysupgrade` (`--force` parsed at line 36; upgrade flow at
lines 186-195) → `platform_check_image` (`lib/upgrade/platform.sh:491`, `ap143` case at lines 483-493;
`platform_do_upgrade()` at line 513, `ap143` case 570-579, call at 578) → `platform_check_image_ioe`,
which only compares the file size with the `firmware` partition size (`lib/upgrade/ioe.sh:76-87`),
and then `get_image "$1" | mtd -j "$CONF_TAR" write - $fw` (`ioe.sh:214`) writes the whole file to flash.
No component verifies a signature: no
`usign`/`signify`/`ucert`/`fwtool`/`RSA_verify` reference exists in `etc`, `lib/upgrade`, `sbin`,
`bin` or `www`. The web upload handler `www/cgi-bin/parentcgi` stores the file and runs
`/sbin/sysupgrade %s /tmp/upgrade_sw.bin >/dev/null 2>&1 &` (file offset 0x6f6c). With the
hard-coded root password an attacker can therefore flash persistent malicious firmware.

![image](image/3.png)

## Proof of Concept

**A. On a device you own** (default LAN address `192.168.188.253`, `etc_ro/defconfig/def_lan.conf:6`):

```sh
telnet 192.168.188.253 23
WAP-8123 login: root
Password: 476t*_f0%g09y
root@WAP-8123:~# id                               # uid=0(root) gid=0(root) groups=0(root)
root@WAP-8123:~# sysupgrade /tmp/any-image.ubin    # only a size check precedes the flash
```

**B. Reproduce in full-system QEMU on the analysis host** (from this directory, ~5 min; needs `7z`, `unsquashfs`, `qemu-system-mips`, `~/datasets/kernels/mipseb`):

```sh
bash poc/emu/run_emulation.sh mac            # unpack, build initramfs, boot, run stage "mac" (~3.5 min)
REUSE=1 bash poc/emu/run_emulation.sh nomac   # second boot without board MAC data      (~45 s)
bash poc/static_evidence.sh _work/rootfs > poc/static_evidence.txt
python3 poc/emu/make_evidence.py _work/run poc/emu/evidence <sha256-of-the-zip>
python3 poc/make_shots.py . _work/rootfs
```

| Step | Sent to the guest | Result (`poc/emu/evidence/*/transcript.txt`) |
|---|---|---|
| 1 | `root` / `476t*_f0%g09y` on tcp/23 | root shell, `uid=0(root)` |
| 2 | `root` / `476t*_f0%g09yx` (control) | `Login incorrect` |
| 3 | as root: `echo 'root:B10-24-Admin-Set-Pw-2026' \| chpasswd` | hash changed; new password logs in, hard-coded one rejected |
| 4 | as root: `reboot -f`, wait for the second boot | hard-coded password logs in again, admin password rejected |
| 5 | boot without MAC data, connect to tcp/23 | `BusyBox v1.28.3 … / # ` and `uid=0(root)` with no login |

The shadow hashes captured in the guest were recomputed offline (`poc/emu/evidence/hash_check.txt`).

## Impact

An unauthenticated attacker on the same LAN segment — a wired host, or any Wi-Fi client allowed to
associate — gets a root shell on the access point: reconfiguration at will, stored credentials and
keys, interception of all client traffic and, since the update path has no signature check,
persistent malicious firmware via `sysupgrade`. The password cannot be removed by configuration: it
returns after every reboot. Devices with invalid calibration data expose the same shell with no password.

## Suggested Remediation

1. Remove `configinit:35` and do not ship a system password: keep `root` locked in `/etc/shadow` and
   let the administrator set one explicitly.
2. Do not start `telnetd` by default; use SSH with keys or per-device passwords where a remote shell
   is required. Remove the `telnetd -l /bin/sh` recovery branch.
3. Verify a vendor signature over every firmware image before `mtd write` (e.g. `usign`/`fwtool`
   metadata with the public key kept outside the replaceable partition) and add anti-rollback.

## Emulation Verification

**Full-system QEMU setup.** `qemu-system-mips` 10.2.1, machine `malta`, CPU `24Kf`, TCG, 256 MiB.
The unmodified vendor SquashFS tree is packed as a newc initramfs with an observer init script
(`/lab/init`) and PCnet drivers, booted with the Debian `vmlinux-4.19.0-21-4kc-malta` kernel. Vendor
`/sbin/init` (procd), `S98configinit`, `systemconf`, `lighttpd` and `telnetd` run unchanged. For the
Malta platform, `/dev/mtdblock5` is provided as a 64 KiB file holding the virtual NIC's MAC (created
about 18 s after boot), and `eth0` is assigned the firmware's default LAN address (`192.168.188.253`).
Networking uses `restrict=on` with `hostfwd` rules to 127.0.0.1 for tcp/80 and tcp/23. The PoC driver
(`python3 poc/emu/poc_vm.py --work _work --out _work/run --stage mac|nomac --kernel $KERN`) uses a
standard-library Telnet client; its QEMU command (`poc/emu/evidence/mac/qemu.cmd`, abbreviated) is:

```
qemu-system-mips -name B10-24-mac -machine malta -cpu 24Kf -accel tcg -m 256 -smp 1 -kernel $KERN \
  -initrd $WORK/system.cpio.gz -serial file:console.log -serial file:observer.log \
  -append 'console=ttyS0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=7 b10mode=mac' \
  -netdev user,id=n0,restrict=on,ipv6=off,net=192.168.188.0/24,host=192.168.188.1,\
hostfwd=tcp:127.0.0.1:32863-192.168.188.253:80,hostfwd=tcp:127.0.0.1:47651-192.168.188.253:23 \
  -device pcnet,netdev=n0,mac=52:54:00:10:24:01
```

**Observed, stage `mac` (2026-12-29 12:02–12:06 host time, qemu pid 516681).** The guest reached the
vendor services 63.5 s after start (`GET /` → `200`, 3288 bytes; `telnetd` pid 1293 on `:::23`;
`lighttpd` pid 1351 on `0.0.0.0:80`). Logging in on tcp/23 with the hard-coded password gives a root shell:

![image](image/4_emulation.png)

The rest of the session chain (verbatim transcript lines; prompt-only and `rc=` lines omitted):

![image](image/5_emulation.png)

| Claim | Static evidence | Dynamic evidence | Status |
|---|---|---|---|
| Line 35 sets the root password | `configinit:35`, `chpasswd.sh:18-20` | live `/etc/shadow` = `root:$1$eDo7eq1r$…`, hash reproduced offline from `476t*_f0%g09y` | confirmed |
| telnetd on by default, password is enough for root | `systemconf` strings 0x7b0c/0x7d8c, `enable_telnet="1"`, BusyBox `login` | `:::23 LISTEN 1293/telnetd`; `uid=0(root) gid=0(root) groups=0(root)`; wrong password → `Login incorrect` | confirmed |
| Re-applied at every boot | `S98configinit` → `start()` | admin `chpasswd` accepted before reboot, rejected after it; hard-coded one accepted again (new salt `$1$pXFhwHgD$…`, matches offline) | confirmed |
| Invalid-MAC branch: no-login shell | `configinit:42-58` | stage `nomac` (38.5 s): `telnetd -l /bin/sh` pid 803, `uid=0(root)` after sending only `id` | confirmed in emulation |

A separate boot of the same rootfs (13 files byte-identical by hash in `emulation_evidence/boot-context.txt`)
reached `procd: - init complete -` and exposed tcp/80 (`lighttpd` 1.4.45), tcp/23 (`telnetd`), udp/12225
(WTP) and udp/8090 (`pctools`), independently confirming default service reachability.

## References

- Firmware URL: https://download.level1.info/Project/Firmware/WAP-8123-V2-S-Build20230824175049-EN.zip
- Firmware ID: B10-24
- PoC and evidence: `poc/emu/` (scripts), `poc/emu/evidence/` (captured transcripts, hash check), `poc/static_evidence.txt`
- Boot reachability record: `emulation_evidence/README_run.md`
