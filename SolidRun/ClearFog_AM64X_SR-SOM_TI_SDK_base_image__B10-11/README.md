# SolidRun ClearFog AM64X SR-SOM (tisdk-base-image) — Blank root password with telnetd and dropbear enabled by default gives unauthenticated remote root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1391 (Use of Weak Credentials); CWE-287 (Improper Authentication); CWE-1188 (Initialization of a Resource with an Insecure Default) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `tisdk-base-image-am64xx-sr-som.rootfs.wic.xz` (Arago 2023.10 / Yocto scarthgap, `scarthgap-tisdk-10`, build `2025-01-27_a6e64a8`) |
| SHA-256 | `3cc420b4952a7ea6f5745a48c90b47f47a9ee47fa6595ceb8d29e7ff366f44a4` |
| Vendor | SolidRun (image built with the TI Processor SDK layer `meta-solidrun-arm-am64`) |
| Firmware ID | B10-11 |
| Report date | 2026-12-28 |

## Summary
The firmware image that SolidRun publishes for the ClearFog AM64X SR-SOM ships the `root` account with an **empty
password**, and enables two remote login services by default on all interfaces: **telnetd (TCP 23)** and
**dropbear SSH (TCP 22)**, with an empty iptables ruleset. Anyone who can reach either port obtains a root shell
without any credential: over telnet it is enough to type `root` at the login prompt, and over SSH the client is
authenticated through the "none" method because dropbear is started with `-B`. Root control of the device is
full control of its firmware (root filesystem, kernel, device tree, boot partition), so no update or
authorization mechanism on the device can restrict such an attacker. The finding was confirmed dynamically by
booting the unmodified image in full-system QEMU.

## Vulnerability Details
**Image layout.** The `.wic.xz` decompresses to a 903,060,480-byte MBR disk image: partition 1 (LBA 2048,
262,144 sectors, type 0x0c, formatted FAT16, label `boot`) holds `tiboot3*.bin`, `tispl.bin`, `u-boot.img`,
`uEnv.txt`; partition 2 (LBA 264,192, 1,499,598 sectors, ext4, label `root`) is the Arago 2023.10 root
filesystem (aarch64, kernel `6.6.58-ti-01497-ga7758da17c28-dirty`, dropbear 2022.83, busybox 1.36.1,
systemd, hostname `am64xx-sr-som`). Paths below are inside partition 2.

**1. Empty root password hash.** `/etc/shadow`, line 1: `root::15069:0:99999:7:::` — the password field is
empty. It is the only unlocked account (the other 26 entries are `*` or `!`).

**2. PAM accepts the empty password (`nullok`).** `/etc/pam.d/common-auth`, line 11:
`auth [success=1 default=ignore] pam_unix.so nullok`. This stack is included by `/etc/pam.d/login:37`
(used by `/usr/bin/login.shadow`, the PAM build of login that busybox `telnetd` execs — string `/bin/login`
at offset `0x900d8` of `/usr/bin/busybox.nosuid`) and by `/etc/pam.d/dropbear:3` (dropbear is built with PAM
and uses it for password authentication). `/etc/securetty` lists `pts/0`–`pts/4` (9 entries), so root may log in
on remote pseudo-terminals.

**3. dropbear is started with `-B`.** `/etc/default/dropbear`, line 1: `DROPBEAR_EXTRA_ARGS=" -B"`.
`/usr/lib/systemd/system/dropbear@.service`, line 9:
`ExecStart=-/usr/sbin/dropbear -i -r ${DROPBEAR_RSAKEY_DIR}/dropbear_rsa_host_key $DROPBEAR_EXTRA_ARGS`
— neither `-w` nor `-g` is given. With `-B` ("Allow blank password logins") and an empty hash, dropbear accepts
the client's initial `none` authentication request; the corresponding log string
`Auth succeeded with blank password for '%s' from %s` is at offset `0x3cdf0` of `/usr/sbin/dropbearmulti`.

![image](image/1_root_cause.png)

**4. Both services are enabled and exposed by default.** `dropbear.socket` (`ListenStream=22`, `Accept=yes`) is
linked in `sockets.target.wants`; `telnetd.service` (`ExecStart=/usr/sbin/telnetd`, a link to
`busybox.nosuid`) is linked in `multi-user.target.wants`; `/etc/init.d/telnetd:27` starts it without options.
`/etc/iptables/iptables.rules` is empty (0 bytes) although the `iptables` service is enabled, and
`/etc/systemd/network/15-eth.network` configures DHCP on every `eth*` interface.

![image](image/2_services_enabled.png)

**Attacker model / preconditions.** The device runs the vendor image as published and the attacker can reach
TCP 23 or TCP 22 of the device (e.g. from the same LAN). No credentials, no user interaction and no prior
access are required.

**Related weaknesses (not scored here).** The same image has no signed software path: the opkg feeds in
`/etc/opkg/base-feeds.conf` are 11 plain-HTTP URLs, `opkg.conf:21-22` keeps `check_signature` commented out and
`/usr/bin/opkg` contains no signature/GPG support; the U-Boot FIT images `u-boot.img` and `tispl.bin` carry no
`signature` node (`tispl.bin` has no hash nodes at all); the U-Boot default environment contains
`bootcmd_pxe`/`bootcmd_dhcp` and `boot_targets=... pxe dhcp`. An attacker with the root shell described above
can therefore replace any part of the firmware without any control noticing.

## Proof of Concept
Static reproduction (read-only, on the server):
1. `python3 poc/unpack_wic.py table <firmware>.xz-decompressed.wic` — prints the partition table; `carve` writes
   `p1_vfat.img` and `p2_ext4.img`.
2. `debugfs -R "rdump / <rootfs>" p2_ext4.img` (keeps symlinks; `7z x p1_vfat.img` for the boot partition).
3. `bash poc/verify_static.sh <rootfs> <boot>` — prints everything shown in image 1 and 2.

On the running device (or the emulated one, see next section):
```sh
telnet <device>            # "am64xx-sr-som login:" -> type "root" + Enter -> shell, no password asked
ssh root@<device>          # logs in without any prompt (dropbear accepts the "none" auth request)
```
The scripted version (`poc/emu/login_poc.py`, standard library only) does exactly this against the emulated
device and captures the transcript:

![image](image/3_emulation.png)

## Emulation Verification
- **Level: full-system QEMU** (`full_system`), hand-rolled `qemu-system-aarch64 -M virt`. The generic harness
  (`tools/emu/emu_boot_probe.py`) has no aarch64 kernel, but the vendor kernel has `VIRTIO_BLK`, `VIRTIO_NET`,
  `VIRTIO_MMIO` and `EXT4_FS` built in, so the **unmodified** `.wic` image boots when passed with `-kernel`
  and attached as a virtio disk through a throw-away qcow2 overlay (rootfs, systemd units, `/etc/shadow`,
  dropbear and telnetd run exactly as shipped). QEMU 10.2.1, TCG (`-accel tcg,thread=multi -cpu cortex-a53`,
  the server's QEMU has no aarch64 KVM), 2 GB RAM, user-mode networking with `restrict=on` and only
  `127.0.0.1:22312->22` / `127.0.0.1:23312->23` forwarded.
- **Commands** (full command lines in `poc/logs/vm_launch_r2.txt` and `poc/logs/login_poc_r2.log`):
```sh
poc/emu/vm_launch.sh /tmp/b10-11/r2 <rootfs>/boot/Image-6.6.58-ti-01497-ga7758da17c28-dirty <image.wic> 22312 23312
poc/emu/wait_services.py 127.0.0.1 23312 22312 150          # telnetd and dropbear answered ~75 s after launch
python3 poc/emu/login_poc.py --telnet-port 23312 --ssh-port 22312 --out-dir <dir>
python3 poc/emu/control_poc.py --telnet-port 23312 --out-dir <dir>
poc/emu/vm_quit.sh /tmp/b10-11/r2
```
- **Observed — telnet.** After sending only `root<CR>` at `am64xx-sr-som login:` the prompt
  `root@am64xx-sr-som:~#` appears; `whoami` → `root`, `id` → `uid=0(root) gid=0(root) groups=0(root)`,
  `who am i` → `root pts/0 ...`, `head -n 1 /etc/shadow` → `root::15069:0:99999:7:::`,
  `cat /etc/default/dropbear` → `DROPBEAR_EXTRA_ARGS=" -B"`, `systemctl is-enabled dropbear.socket
  telnetd.service` → `enabled` / `enabled`, `netstat -ltn` → `:::22` and `:::23` LISTEN (image 3).
- **Observed — SSH.** The host's OpenSSH 10.2 client reports `Authenticated to 127.0.0.1 ([127.0.0.1]:22312)
  using "none".` without ever showing a password prompt, and the command output is `uid=0(root)`. The guest
  journal shows `dropbear[448]: Auth succeeded with blank password for 'root' from ::ffff:10.0.2.2:37116`,
  `login[432]: pam_unix(login:auth): user [root] has blank password; authenticated without it` and
  `login[441]: ROOT LOGIN  on '/dev/pts/0' from '[::ffff:10.0.2.2]:58488'`; the live per-connection process is
  `/usr/sbin/dropbear -i -r /etc/dropbear/dropbear_rsa_host_key -B`.

![image](image/4_emulation_ssh.png)

- **Negative controls** (`poc/emu/control_poc.py`, same binary, same host key, same empty root password, started
  from the telnet root shell and tested with the image's own `dbclient`, password prompt answered with an empty
  line). A: dropbear **without `-B`** — the client is prompted, the empty password is **still accepted**
  (`uid=0(root)`, journal `PAM password auth succeeded for 'root'`). B: dropbear `-B -w` — ten empty passwords
  are rejected (`Remote closed the connection`, exit 1, journal `root login rejected`, `Max auth tries reached`).
  **Impact step.** The unauthenticated telnet shell mounts the boot partition `/dev/vda1` and creates
  `B10-11-POC.TXT` next to `tiboot3*.bin`, `tispl.bin`, `u-boot.img` and `uEnv.txt`.

![image](image/5_emulation_control.png)

| Static claim | Dynamic result |
|---|---|
| `/etc/shadow:1` empty root hash + `pam_unix.so nullok` → password-less root login | Confirmed: telnet root shell with no password; PAM logs "has blank password; authenticated without it" |
| `dropbear -B` → blank-password SSH login | Confirmed, and stronger: "none" auth accepted, client never prompts |
| dropbear.socket / telnetd.service enabled, listening on 22 / 23 | Confirmed: `enabled` x2, `:::22`/`:::23` LISTEN, reachable through the forwarded ports |
| `-B` is what enables the SSH login | **Refuted** (control A): without `-B` the empty password is still accepted via PAM; `-w` does block it (control B) |
| Root shell allows rewriting firmware | Confirmed for the boot partition (file created on `/dev/vda1`); a reboot with modified boot files was not attempted |

**Not verified / limits.** The vendor kernel has no PL011 driver (`CONFIG_SERIAL_AMBA_PL011 is not set`), so
the QEMU `virt` serial console stays silent and boot evidence comes from the guest journal (whose clock is not
synchronised — the "Oct 09" timestamps are the emulated RTC). The SoC boot ROM / R5 SPL / U-Boot chain is not
emulated (QEMU loads the kernel directly). No physical hardware was used.

## Impact
An unauthenticated network attacker gets a root shell and with it full confidentiality, integrity and
availability of the device: all data and configuration, plus the ability to replace the root filesystem, kernel,
device tree and boot loaders (the boot partition is writable from the obtained shell), to install persistent
malware, or to use the device as a foothold. Because the image has no signed update path, nothing on the device
detects or prevents such a replacement.

## Suggested Remediation
1. Do not ship an empty root password: set a strong per-device password at first boot or lock the account
   (`root:*:...` in `/etc/shadow`), and drop `nullok` from `/etc/pam.d/common-auth`. Removing `-B` alone is
   **not** sufficient (control A).
2. For SSH remove `-B` from `/etc/default/dropbear`, add `-g` (no root password login) or `-w` (no root login)
   and prefer public-key authentication (control B shows `-w` is effective).
3. Disable telnetd (`systemctl disable telnetd.service`), remove the `pts/*` entries from `/etc/securetty`, and
   bind management services to a management interface or VLAN. In the Yocto build, drop the `debug-tweaks`
   features (`empty-root-password`, `allow-empty-password`) from release images.

## Verification notes
Everything below was re-checked against the firmware file (SHA-256 matches the queue entry) on 2026-12-28.
- **Confirmed** from the original analysis: partition table, `/etc/shadow:1`, `/etc/default/dropbear:1`,
  `dropbear@.service:9`, `dropbear.socket:5-6`, `telnetd.service:26`, `/etc/init.d/telnetd:27`, the 9 `pts/*`
  entries of `/etc/securetty`, dropbear 2022.83 and its blank-password string, opkg configuration, absence of
  `signature` nodes in both FIT images, and the U-Boot `pxe`/`dhcp` boot commands.
- **Correction 1 (root cause of the SSH path).** The original report attributes the blank-password SSH login to
  dropbear `-B`. The emulation shows that `-B` only makes the prompt-less "none" method succeed; an empty
  password is also accepted through the normal password method without `-B`, because dropbear and `login`
  both authenticate through PAM with `pam_unix.so nullok`. The primary defect is the empty root password.
- **Correction 2 (omitted mechanism).** The original report does not mention the PAM stack
  (`/etc/pam.d/common-auth:11`, `/etc/pam.d/login:37`, `/etc/pam.d/dropbear:3`) that implements `nullok`.
- **Precision notes.** Partition 1 has type ID 0x0c but is formatted FAT16 (not FAT32). In `u-boot.img` only
  the `uboot`, `fdt-0` and `fdt-2` images have `hash` subnodes (`fdt-1` and `fdt-3` have none). The binary also
  contains a second default, `boot_targets=ti_mmc mmc0 mmc1 usb0 pxe dhcp` (offset `0xc1b84`), besides the
  `boot_targets=mmc1 mmc0 usb pxe dhcp` quoted in the original report (`0xc04ce`).
- **Not re-verified:** the claim that the GP `tiboot3` variant carries no certificate, and which of the two
  `boot_targets` strings is the effective default.
- **Context.** This is a TI SDK base image (`tisdk-base-image`) whose behaviour matches Yocto's `debug-tweaks`
  features. Whether SolidRun documents these default credentials, or ships this image on production units, was
  not checked.

## References
- Firmware URL: https://solid-run-images.sos-de-fra-1.exo.io/AM64X/meta-solidrun-arm-am64/scarthgap-tisdk-10/2025-01-27_a6e64a8/tisdk-base-image-am64xx-sr-som.rootfs.wic.xz
- Firmware ID: B10-11
- dropbear(8) manual — `-B` "Allow blank password logins", `-w`, `-g`: https://manpages.ubuntu.com/manpages/noble/man8/dropbear.8.html
- Yocto Project reference manual, IMAGE_FEATURES `debug-tweaks` / `allow-empty-password` / `empty-root-password`: https://docs.yoctoproject.org/ref-manual/features.html
- CWE-1391: https://cwe.mitre.org/data/definitions/1391.html ; CWE-287: https://cwe.mitre.org/data/definitions/287.html ; CWE-1188: https://cwe.mitre.org/data/definitions/1188.html
- Evidence and scripts: `poc/` (`verify_static.sh`, `fit_nodes.py`, `unpack_wic.py`, `emu/*.py|sh`, raw logs in `poc/logs/`)
