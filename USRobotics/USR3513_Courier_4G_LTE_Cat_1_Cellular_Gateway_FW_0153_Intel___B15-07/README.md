# USRobotics USR3513 (Courier 4G LTE Cat 1 Cellular Gateway) — Firmware update installs unsigned packages (CWE-494) and is reachable with the factory default `admin` / `password`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); chained: CWE-1392 (Use of Default Credentials) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (LAN attacker, factory default credentials; 9.8 with AV:N if remote web access is enabled) |
| Affected firmware | `USR3513-0153-1640326108.zip` (firmware 0153, `version.conf` = `01.53 [1640326108]`) |
| SHA-256 | `8830b1364f14585f99bf648a400aba1ae9583f96579b50a66aeff9f38a727471` |
| Vendor | USRobotics (USR) |
| Firmware ID | B15-07 |
| Report date | 2026-12-29 |

## Summary
The web firmware upgrade of the USR3513 cellular gateway (Intel Quark X1000, Yocto, kernel 3.14.28,
lighttpd 1.4.35 + Python 2 CGI) accepts any ZIP whose five expected member names exist with a declared
minimum size. Neither the upload CGI, nor the root upgrade monitor, nor the writer script verifies a
signature or a hash; the package is unzipped onto the SD card that GRUB boots from, and the device
reboots into it. The web interface is guarded only by HTTP Basic auth with the shipped default
credentials `admin` / `password`, so a LAN-adjacent attacker who never touched the device can replace
kernel and rootfs and obtain persistent code execution as root. This was confirmed in full-system QEMU
with the unmodified vendor kernel, initramfs and rootfs: default login 200, crafted package accepted,
vendor updater installed it, and a unit planted in the crafted rootfs ran as root on the next boot.

## Vulnerability Details
**Platform.** The package holds `bzImage`, `core-image-minimal-initramfs-quark.cpio.gz` (loop-mounts
`image-lspeed-quark.ext3` from the SD card), the 300 MiB ext3 rootfs and `modules-quark.tgz`. GRUB
(`boot/grub/grub.conf`, entry `default 2`) loads all of them from the FAT partition `/dev/mmcblk0p1`
(`/media/realroot`) with no password and no trust anchor.

**1. Upload CGI** `/www/pages/cgi-bin/upload.py` (Python 2, form of `/config/upgrade.shtml:74`):
the request body is written verbatim to `/var/volatile/lte57xfw.zip` (line 50). The only checks
(lines 52-79) call `zipfile.getinfo()` for five member names and compare the *declared* `file_size`
against attacker-controlled minima (grub.conf ≥ 512 B, ext3 ≥ 80 MiB, initramfs ≥ 2 MiB,
modules ≥ 1 MiB, bzImage ≥ 2 MiB). No content is inspected.

![image](image/1.png)

**2. Root upgrade monitor** `/etc/custscripts/firmup_mon.sh`, started by `upgradefw.service`
(`WantedBy=multi-user.target`). Every ~2.5 s (5 × `usleep 500000`) it tests for the file and, when
present, runs `sh /etc/custscripts/writefw.sh` (lines 7-11, 40-44). There is no verification call of
any kind; the `kill -USR1` in upload.py:130 targets a pid file that nothing in the image writes.

![image](image/2.png)

**3. Writer** `/etc/custscripts/writefw.sh`: `unzip` into `/media/realroot/tmp_fw` (line 79, ZIP CRC
is the only integrity property), then the four boot files are copied over the backup slot
`/media/realroot/bootp1` and the main slot `/media/realroot` (lines 82-93, originals deleted first),
`grub.conf` is switched `default 2→3→2`, `dosfsck` runs (line 100) and the device reboots (line 105).
No hash, signature or certificate is checked anywhere: `grep -i "sha256|sha1|md5|gpg|signature|verify|
rsa|openssl|pubkey|certificate|chksum"` over the seven update scripts (`upload.py`, `upfwspi.py`,
`firmup_modem.py`, `firmup_mon.sh`, `writefw.sh`, `upspifw.sh`, `firmup_modem.sh`) returns nothing.

![image](image/3.png)

**4. Factory default credentials guarding the upload.** `/etc/default_nvram.ini:3-4` ships
`username=admin` / `password=password`; `/usr/sbin/mobile.sh:7` copies it to the SD card as
`nvram.ini` on a fresh device (`factory.py:10` deletes `nvram.ini`, so a factory reset returns to it).
At every boot `mobile.sh:82` runs `/etc/custscripts/web_server_auth.sh`, which falls back to
`admin`/`password` (lines 13, 21) and (re)generates the lighttpd auth through
`/www/pages/scripts/set_mod_auth.sh` (lines 38-41: `openssl passwd -crypt`, lines 48-50, 53:
`auth.backend = "htpasswd"`, `auth.require = ( "/" => ... "valid-user" )`). The shipped
`/etc/lighttpd.d/.syspasswd` is `admin:FZPWOZi.fVjaY` = DES-crypt of `password` (salt `FZ`).
Nothing in the boot scripts forces a password change.

**Related, not part of the proven chain.** The SPI/EFI capsule path (`upfwspi.py:29-41` →
`upspifw.sh:10-22` → `/sys/firmware/efi_capsule/capsule_update`) is equally unverified on the host
side, but the EDKII firmware that would flash it is not in the package. `firmup_mon.sh:31-38` also
executes the content of `/var/volatile/runproc` as root, and `mobile.sh:88-93` configures a writable
anonymous FTP on `/var/volatile`, but no in-image writer of `runproc` and no unit starting `inetd`
were found, so both stay unconfirmed.

## Proof of Concept
Scripts are in `poc/` (`poc/README.md` has the full steps); `poc/build_poc_fw.py` builds the package,
`poc/poc_upload.py` is the attacker-side client (Python 3 stdlib only).

1. **Craft the package** — the genuine vendor ZIP with one systemd unit (`b1507-poc-marker.service`
   plus its enable symlink) added to a scratch copy of `image-lspeed-quark.ext3` with `debugfs -w`;
   `bzImage`, initramfs, modules and `grub.conf` stay byte-identical to the vendor members:
   `python3 build_poc_fw.py USR3513-0153-1640326108.zip b1507-poc-marker.service <work> poc_fw.zip`
   → `poc_fw.zip`, 62,614,158 bytes; crafted image SHA-256 `76e1949fd2ed…ec393a` (vendor image
   `d1108d97e642…a8c0`). It passes the client-side size test of `upgrade.shtml:26-35` (8-80 MiB).
2. **Authenticate with the defaults and upload** (HTTPS 443 on a real device, authorized lab only):
   `python3 poc_upload.py --host 192.168.10.250 --https --insecure --firmware poc_fw.zip`
   sends `GET /config/index.shtml` without, with a wrong, and with the default password, then a
   multipart `POST /cgi-bin/upload.py` with field `file`.
3. **Wait for the upgrade** (vendor page: "more than 6 minutes"; ~12 minutes in the emulator): the
   root monitor picks up `/var/volatile/lte57xfw.zip`, `writefw.sh` installs the package and the
   device reboots into the attacker's rootfs.

Observed in emulation (below): `401 / 401 / 200` for the three GETs, `HTTP 200` for the POST with
the client verdict "the device accepted the crafted package" (its check looks for the success text
that `upload.py:122` prints), updater log `Start upgrade firmware ... Upgraded image-lspeed-quark.ext3`,
and on the next boot the planted unit had written `/media/realroot/POC_MARKER.txt` as root.

![image](image/4_emulation.png)

## Emulation Verification
- **Level: full-system QEMU** (`full_system`, status `confirmed`, arch `i686`). `emu_boot_probe.py`
  reports `UnsupportedArch` for this x86 firmware (only 32-bit MIPS/ARM are supported), so QEMU was
  driven directly with the unmodified vendor kernel and rootfs:
  `qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 1024 -smp 1 -no-reboot -kernel bzImage
  -initrd <vendor initramfs + lab observer unit> -append "root=/dev/ram0 console=tty0 ...
  LABEL=boot rootimage=image-lspeed-quark.ext3" -drive if=none,id=card,file=sd-fat.img,format=raw
  -device sdhci-pci -device sd-card,drive=card -usb -netdev user,id=lab,restrict=on,
  net=192.168.10.0/24,hostfwd=tcp:127.0.0.1:18057-192.168.10.250:80 -device usb-net,netdev=lab`
  (QEMU 10.2.1; guest `Linux lte570 3.14.28-ltsi-yocto-standard i686`, systemd 216, PID 1 systemd).
  Full commands and raw logs: `poc/emu/reproduce.sh`, `emulation_evidence/poc_run/`.
- **Stage 1 (2026-12-28 16:53-17:08 UTC), stock device + PoC.** Boot reached multi-user at 36.9 s;
  lighttpd listened on 192.168.10.250:80/443 and `upgradefw.service` was active. Pre-attack state read
  from the guest: `/etc/lighttpd.d/.syspasswd = admin:rV8Yri9SGklak`, `lighttpd_auth.conf` with the
  `htpasswd` backend, `nvram.ini [System] username=admin password=password`. PoC output (image 4):
  no credentials → `401`, wrong password → `401`, `admin:password` → `200` (10,905-byte index page);
  POST of the 62,614,158-byte package in 69.9 s → `200`. Guest console: the ZIP reached its final
  size at 158.6 s, the vendor writer started at 159.7 s, `reboot: Restarting system` at 889.4 s.
  Read back from the SD card on the host after the reboot: `/media/realroot/image-lspeed-quark.ext3`
  SHA-256 `76e1949fd2ed…ec393a` (= crafted image, ≠ vendor `d1108d97…`), `grub.conf` back on
  `default 2`, and the vendor log `/media/realroot/upgradefw.log` shown in image 5.
- **Stage 2 (17:09-17:12 UTC), first boot of the updated card** with kernel and initramfs taken from
  the card (what GRUB's `default 2` entry loads): systemd started `b1507-poc-marker.service`
  (`Result=success ExecMainStatus=0`) and `/media/realroot/POC_MARKER.txt` reads
  `B15-07 POC MARKER: attacker-supplied firmware booted on Mon Dec 28 17:09:55 UTC 2026`.
- **End-to-end rerun** with the shipped `poc/emu/reproduce.sh` (17:16-17:35 UTC, exit 0, one command):
  same results — `401 / 401 / 200`, upload `200` (62,614,159 bytes), SD image hash `3903ddf6…af130`
  equal to that run's crafted image, `Result=success ExecMainStatus=0`, marker written 17:32:07 UTC
  (`emulation_evidence/poc_run/rerun/`). The first run was driven in two steps on the same booted VM:
  the in-driver client attempt failed with `400` (duplicate `Host` header in the first client version)
  and the corrected client was then started by hand.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Shipped default `admin`/`password` opens the web UI | `401` without / wrong credentials, `200` with the defaults |
| `upload.py` checks member names and declared sizes only | Crafted package (image differs) accepted, HTTP 200 |
| Monitor installs any `/var/volatile/lte57xfw.zip` | Writer started about 1 s after the file was complete; no other trigger needed |
| Boot files overwritten, reboot into new rootfs | SD image hash = crafted image; planted unit ran as root on next boot |

Not covered by the emulation: GRUB/EDKII were not executed (QEMU loads the files itself), the
`bootp1` backup-slot copy failed silently on a card built from the stock layout because the directory
does not exist and `writefw.sh` neither creates it nor checks `cp`, the Quark GPIO/modem services
fail in the PC machine model (no effect on the update path), HTTP port 80 was used instead of HTTPS
443 (same lighttpd/auth/CGI configuration), and no real device or WAN exposure was tested.

## Impact
An attacker on the LAN side (or on the WAN side when the optional remote web access, `defp_web=1`,
port 1800, is enabled) replaces the kernel and the whole rootfs of the gateway without any credential
of their own. The implant runs as root at boot, survives reboots and factory resets, and can use the
device's cellular uplink: persisted access to all traffic routed through it, the LTE modem and any
VPN/IPsec tunnel credentials, and a stepping stone into the network behind it. A corrupt or truncated
package also bricks the device, because the originals are deleted before the copies are made.

## Suggested Remediation
1. Sign firmware packages (e.g. a detached signature over a manifest of the five files, verified
   with a public key stored in the boot firmware/rootfs) and refuse to install or to boot anything
   that does not verify; bind the check to the extracted files, not to ZIP metadata.
2. Force a unique administrator password at first setup and do not ship or fall back to
   `admin`/`password` (`default_nvram.ini`, `web_server_auth.sh`).
3. Stage the new files in a spare slot and switch `grub.conf` only after a successful check, so a
   failed update cannot leave the device unbootable.

## Verification notes
Everything below was re-checked on 2026-12-29 against the real ZIP (hash above) and its ext3 image
(`image-lspeed-quark.ext3`, SHA-256 `d1108d97e642…a8c0`, dumped with `debugfs`). Differences from
`analysis_batch_15/runs/B15-07/report.md`: (1) the outer ZIP members are Deflate-compressed (method
8), not stored; (2) the monitor trigger is `firmup_mon.sh:40-44` (`firmware_up` at 7-11), not 38-41;
(3) the size checks are `upload.py:52-79` (not 52-84), and the `kill -USR1` at line 130 is a no-op;
(4) `writefw.sh`: unzip 79, backup slot 82-88, main slot 90-93, `dosfsck` 100, `reboot` 105;
(5) `firmup_modem.sh` calls `lxfp` at line 14, not 11; (6) the default credential mechanism was
refined: the image ships `auth.backend = "plain"`, but every boot regenerates an `htpasswd` backend
via `set_mod_auth.sh` (`openssl passwd -crypt password`), which is the configuration in which
`admin`/`password` was confirmed live. The conclusions of the original report (no verification,
default credentials, CVE-worthy) are confirmed.

## References
- Firmware URL: https://support.usr.com/support/3513/3513-files/USR3513-0153-1640326108.zip
- Firmware ID: B15-07
- Vendor code: `/www/pages/cgi-bin/upload.py`, `/etc/custscripts/firmup_mon.sh`,
  `/etc/custscripts/writefw.sh`, `/etc/custscripts/web_server_auth.sh`, `/www/pages/scripts/set_mod_auth.sh`
