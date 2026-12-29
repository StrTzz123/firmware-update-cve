# Olimex i.MX8M Plus (Buildroot image) — Factory-Fixed root Password `olimex` with Unrestricted Root SSH Login

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-1392 (Use of Default Credentials); secondary CWE-798 (Use of Hard-coded Credentials) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `buildroot-20261118-ddr3600_odt60_dbi.img.gz` (Buildroot 2022.11-git, Linux 5.10.9, BusyBox 1.35.0, Dropbear 2022.82) |
| SHA-256 | `52eb040103bf6a7eeb87d0c8cbfb005892ea4aa4587e7c1792ef03df7e0047fa` |
| Vendor | Olimex |
| Firmware ID | B12-20 |
| Report date | 2026-12-28 |

## Summary
The official SD-card image for the Olimex i.MX8M Plus ships one fixed, shared root password, `olimex`,
stored as a SHA-256-crypt hash in `/etc/shadow` of the root partition. The same image starts the
Dropbear SSH server on every boot without any restriction on root password log-ins, brings up `eth0`
via DHCP, has no firewall and mounts its root filesystem read-write. Anyone who can reach TCP port 22
of a device running this image with factory settings gets a root shell without authentication
(attacker model: unauthenticated, adjacent network segment), and with it the ability to modify the
root filesystem and the boot partition permanently.

## Vulnerability Details

**1. Fixed default credential.** Partition 2 (ext4, label `rootfs`) of the 192 MiB disk image,
`/etc/shadow` line 1 (inode mode 0600, owner uid 0):

```
root:$5$basiA.kc$NKTc3HlV2mH0fsC8yoXal8QVlYmdmJvRHPBZWfuZJl7:::::::
```

`$5$` is SHA-256-crypt with the static salt `basiA.kc`, so the hash is the same on every unit
flashed with this image. `crypt('olimex', hash)` and `openssl passwd -5 -salt basiA.kc olimex` both
reproduce the stored value, while the other candidates do not. `root` is the only account with a
usable password (`/etc/passwd:1`, shell `/bin/sh`; every other `/etc/shadow` entry is `*`), and no
script under `/etc` rewrites `shadow`/`passwd` at first boot, i.e. the password is never randomised.

![image](image/1.png)

**2. SSH daemon started without restriction.** `/etc/init.d/rcS:7,23` runs every `S??*` script with
`start`; `/etc/inittab:29` calls `rcS` at boot. `S50dropbear` starts the server with `-R` only. The
Dropbear binary documents `-w` (disallow root log-ins), `-g` (disable password log-ins for root) and
`-s` (disable password log-ins); none is used, and no `/etc/default/dropbear` overlay exists.

![image](image/2.png)

**3. Network exposure and writable root.** `/etc/network/interfaces:6-7` (`auto eth0` /
`iface eth0 inet dhcp`) configures the only Ethernet port automatically. The image contains no
firewall (no `iptables`, `nft`, `fail2ban` or `tcpd`), `/etc/inittab:18` remounts `/` read-write,
and the running system listens on `0.0.0.0:22` (shown in the emulation below).

![image](image/3.png)

**4. Nothing blocks persistence.** The boot chain has no signature verification, re-checked from the
image (`poc/emu/logs/bootchain_check.txt`): the SPL IVT at offset `0x8000` has
`csf = 0x009467C0`, which points to image offset `0x2E800` filled with zeros, and
`boot_data.flags = 0` (HAB signed boot not used); U-Boot 2020.04 carries no FIT-signature strings
and its default `mmcboot` runs `booti ${loadaddr} - ${fdt_addr}` on the raw `Image` of the FAT boot
partition. A root shell can therefore replace `Image` / `imx8mp-olimex.dtb` or any rootfs file.

## Proof of Concept
Against a device running the untouched image, from any host that can route to its SSH port:

```bash
ssh root@<device-ip>     # password: olimex
id                        # uid=0(root) gid=0(root) groups=0(root),10(wheel)
```

Automated reproduction against the emulated device (scripts in `poc/emu/`, logs in `poc/emu/logs/`):

```bash
bash poc/emu/extract.sh buildroot-20261118-ddr3600_odt60_dbi.img.gz   # gzip, dd, 7z, debugfs -> _work/
bash poc/emu/verify_static.sh                                        # hash check (image 1)
python3 -I poc/emu/run_ssh_poc.py --work "$PWD/_work" --out "$PWD/_work/run"
```

`run_ssh_poc.py` boots the image once and, without changing anything in the guest, (a) logs in over
SSH as `root` with the password `olimex` supplied through `SSH_ASKPASS`, (b) repeats the log-in with
a wrong password as a control, (c) writes into the root filesystem and the boot partition from that
session, (d) logs in on the serial console with the same credentials, then powers the guest off.
The client call of step (a), abridged to the decisive remote commands; the exact `argv` is in
`poc/emu/logs/run2-ssh_default_password.log` (the host port is chosen per run, and the recorded
call additionally passes `-o LogLevel=INFO -o ConnectTimeout=30` and prints the OS release, the
process list, the listening sockets and the mounts):

```bash
ssh -p 56053 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o GlobalKnownHostsFile=/dev/null \
    -o PreferredAuthentications=password,keyboard-interactive -o PubkeyAuthentication=no \
    root@127.0.0.1 -- 'whoami; id; uname -a; head -1 /etc/shadow'
```

## Emulation Verification
- **Level:** full-system QEMU 10.2.1 (TCG, `qemu-system-aarch64 -M imx8mp-evk`, aarch64). The
  harness named in the guide, `tools/emu/emu_boot_probe.py`, answers `UnsupportedArch` for this
  aarch64 rootfs (`poc/emu/logs/emu_boot_probe.json`), so the image was booted directly with the
  method recorded in `emulation_evidence/`. That earlier pass had already reached the log-in prompt
  with Dropbear listening, but had not tested any credential; the DTB and disk I re-derived are
  byte-identical to the hashes recorded there.
- **What runs:** the vendor's own Linux 5.10.9 `Image` and its unmodified ext4 root filesystem
  (partition 2, `snapshot=on`, no file injected, unlike the diagnostic run in
  `emulation_evidence/` which added `S99observe`). init, `rcS`, `S50dropbear`, getty/`login`,
  `/etc/shadow` and the Dropbear 2022.82 binary are all the vendor's.
- **Board adaptation and its limits:** QEMU has no model of the Olimex board. The device tree was
  re-derived for NXP's EVK model with 18 property changes (`poc/emu/adapt_dtb.py`, diff in
  `poc/emu/logs/dtb-changes.txt`: peripherals QEMU lacks are disabled, SDHC compatible string and
  FEC PHY address adapted), the disk was padded to 256 MiB, and the kernel was started directly
  (SPL/U-Boot skipped) with a command line that mirrors U-Boot's built-in `mmcargs`
  (`console=ttymxc1,115200`, `root=... rootwait rw`); U-Boot uses `/dev/mmcblk1p2`, QEMU puts the
  card on bus 2. The boot ROM/SPL/U-Boot stage and real-board peripherals are not emulated.

```bash
qemu-system-aarch64 -M imx8mp-evk -accel tcg -smp 4 -m 3G -nodefaults -display none -monitor none \
  -no-reboot -serial null -serial stdio -kernel _work/boot/Image -dtb _work/evk.dtb \
  -append 'console=ttymxc1,115200 earlycon root=/dev/mmcblk2p2 rootwait rw rootfstype=ext4 loglevel=7 panic=0' \
  -drive file=_work/evk.img,if=sd,bus=2,format=raw,id=mmcblk2,snapshot=on \
  -nic user,model=imx.enet,restrict=on,mac=52:54:00:12:34:56,hostfwd=tcp:127.0.0.1:56053-10.0.2.15:22
```

Three runs on 2026-12-28 gave identical results (22:26 and 22:27 +08:00, and 22:38 after a fresh
`extract.sh` unpack); run 2 is shown below (`poc/emu/logs/run2-*`, `run3-run.json`).

| Step | Observed |
|---|---|
| Boot to `buildroot login:` | 7.3 s after start (runs 1 and 3: 7.4 s and 7.1 s) |
| SSH banner from the guest | `SSH-2.0-dropbear_2022.82`, 10.6 s after start |
| `ssh root@127.0.0.1 -p 56053`, password `olimex` | exit 0; `uid=0(root) gid=0(root) groups=0(root),10(wheel)`; `Linux buildroot 5.10.9 ... aarch64`; `/etc/shadow` line 1 = the hash above; `dropbear -R` (PID 228) on `0.0.0.0:22`; `/ ext4 rw` |
| Control: same log-in, wrong password | `Permission denied, please try again.` twice, then `root@127.0.0.1: Permission denied (publickey,password).`, exit 255 |
| Writes from the SSH session | `/etc/poc_b12_20` and `/root/.poc_b12_20` created; `/dev/mmcblk2p1` (boot partition) mounted `rw`, `POC_MARKER` created beside `Image` and `imx8mp-olimex.dtb` |
| Serial console, `root` / `olimex` | vendor getty and BusyBox `login` accept the password: `# id` returns `uid=0(root)` |
| Shut-down | guest `poweroff`, `reboot: Power down`, QEMU exit 0; no QEMU process of this report remains |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Static finding | Dynamic result |
|---|---|
| `/etc/shadow:1` equals crypt of `olimex` | accepted by the vendor's Dropbear over SSH and by BusyBox `login` on the serial console |
| `S50dropbear:10` runs dropbear with `-R` only | server up 10.6 s after boot, root password log-in allowed |
| rootfs writable (`inittab:18`), FAT boot partition, `CONFIG_VFAT_FS=y` | files created in `/etc`, `/root` and on `/dev/mmcblk2p1` |

Not verified in emulation: a physical board, the SPL/U-Boot stage, and whether other Olimex images
carry the same credential.

### Verification notes
- Re-checked read-only against the firmware (SHA-256 matches): `/etc/shadow:1`, `S50dropbear`,
  `rcS`, `inittab`, `network/interfaces`, `fstab`, the `init.d` listing, the HAB IVT/CSF pointer and
  the U-Boot default-environment strings. They agree with the original analysis report
  (`analysis_batch_12/runs/B12-20/report.md`).
- The commands under Proof of Concept were executed once more from an empty `_work/` (unpack,
  three static checks, one emulation run); the static logs were byte-identical to `poc/emu/logs/`
  and the emulation run passed again. The firmware file's SHA-256 is unchanged.
- Added by this report: exact lines of `S50dropbear` (10 and 32-33; the original quotes the line
  without a number), the Dropbear version (2022.82), the absence of `/etc/default/dropbear` and of
  any firewall, the absence of first-boot password randomisation, and the dynamic confirmation
  (the original report lists the PoC as outstanding).
- Corrections to the original report: `/etc/init.d` also contains `rcS` and `rcK` besides the six
  `S??*` scripts; the rootfs has 1074 regular files (1772 directory entries) rather than "1467
  files", a counting difference only. The original report leaves the vendor's documentation on the
  default password as an open point; see References.

## Impact
An unauthenticated attacker who can reach the SSH port of a device running this image with factory
settings obtains a root shell: full control over the device's data, configuration and availability.
Because the root filesystem is writable and nothing in the boot chain is verified, the attacker can
persist across reboots (init scripts, or kernel and DTB on the boot partition) and use the device as
a foothold on its network. The credential is identical on every unit of this image, so one published
password compromises all of them. The vector above assumes the default deployment (DHCP address on
the local segment, AV:A); where port 22 is reachable across a routed network or the Internet the
vector becomes AV:N with a score of 9.8.

## Suggested Remediation
1. Do not ship a usable shared root password: lock the account (`root:*:...` in `/etc/shadow`) and
   require the password to be set on the serial console at first boot, or generate a per-device
   random password.
2. Restrict Dropbear in `S50dropbear`: add `-g` (or `-w`) so root cannot log in with a password over
   the network, prefer public-key authentication, and do not start the server before the device is
   configured.
3. Defence in depth: read-only root filesystem with a separate data partition, and signed boot
   (HAB for SPL/U-Boot, FIT signature for the kernel) so that a leaked credential cannot be turned
   into a permanent firmware modification.

## References
- Firmware URL: http://images.olimex.com/release/imx8mp/buildroot/buildroot-20261118-ddr3600_odt60_dbi.img.gz
- Firmware ID: B12-20
- Original analysis: `analysis_batch_12/runs/B12-20/report.md` (verdict NO_VERIFY; this credential
  finding is its issue 2)
- Vendor documentation context (other Olimex boards, not verified for this image): an Olimex manual
  quoted in the forum says "You should login as user olimex with password olimex over SSH. For
  security reasons you can't login as user root over the network."
  (https://www.olimex.com/forum/index.php?topic=8968.0); this image has no `olimex` user and does
  allow root log-ins. Older guidance gives `root` / `olimex` for A20 images
  (https://www.olimex.com/forum/index.php?topic=7707.0).
- Dropbear SSH server options `-w`, `-g`, `-s`, `-R`: https://matt.ucc.asn.au/dropbear/dropbear.html
