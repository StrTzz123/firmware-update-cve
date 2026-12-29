# LevelOne A1D-504 — Unsigned firmware update: repackaged firmware is flashed and its install script runs as root; the online-upgrade index is fetched over HTTP and sourced

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); secondary: CWE-345 (Insufficient Verification of Data Authenticity), CWE-94 / CWE-78 (shell lines of the HTTP index are executed) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` — credential-free online-upgrade path (on-path attacker; an administrator opens the firmware page). Upload path without credentials, as observed in emulation: 9.8 `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`; if a provisioned camera requires the administrator account for it: 7.7 `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `A1D-504-S1.06.18-AC.upg` (LevelOne A1D-504 IP camera, ACTi firmware, HiSilicon Hi3516A; bootloader V01.05, Linux 3.4.35) |
| SHA-256 | `5eaa21b3a057852f58dc2eafe35b6b63d53b6e01bfa109dfd298eacf28d27f1e` (57,291,590 bytes) |
| Vendor | LevelOne (firmware built by ACTi) |
| Firmware ID | B15-09 |
| Report date | 2026-12-29 |

## CVE Submission Summary

LevelOne A1D-504 IP cameras running ACTi firmware `A1D-504-S1.06.18-AC` perform no cryptographic signature or integrity verification on firmware updates, and their online-upgrade mechanism downloads a shell index over plain HTTP and dot-sources it as root. Full-system emulation under QEMU confirmed root command execution and firmware flashing via both the web upload endpoint (processed without credentials in the tested state) and the HTTP online-upgrade chain.

- **Affected Product & Firmware:** LevelOne A1D-504 IP camera, ACTi firmware `A1D-504-S1.06.18-AC` (SHA-256 `5eaa21b3a057852f58dc2eafe35b6b63d53b6e01bfa109dfd298eacf28d27f1e`), HiSilicon Hi3516A, Linux 3.4.35.
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); secondary CWE-345, CWE-94/CWE-78. CVSS 3.1: 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`.
- **Vulnerable Component / Function:** Updater `/etc/init.d/firmware` and online-upgrade scripts `auto_check_new_fw` / `fw_auto_upgrade`; web daemon `aistreamer` endpoint `/cgi-bin/cmd/update?FIRMWARE_SAVE` (command string at 0x2648b5).
- **Attack Vector & Preconditions:** On-path network attacker modifying plain-HTTP index/image responses when an administrator opens the firmware page (CVSS 7.1 vector), or a client able to reach the upload endpoint (unauthenticated in testing; credential enforcement on provisioned units is deployment-dependent).
- **Confirmed Impact:** Immediate root shell execution from sourced HTTP index lines and from package-supplied `fw_upg_patch.sh`, plus persistent installation of arbitrary kernel and rootfs (and optional U-Boot) images.

## Summary

The firmware update chain of the LevelOne A1D-504 camera never establishes who produced an update.
A `.upg` file is a gzip-compressed tar archive (kernel uImage, UBI rootfs image, optional U-Boot, two
text version files and a post-install shell script); the camera's updater `/etc/init.d/firmware`
only tests that the archive is a valid gzip stream, erases the inactive kernel/rootfs NAND
partitions, pipes the archive members straight into `nandwrite`, switches the boot partition and
finally executes the archive's own `fw_upg_patch/fw_upg_patch.sh` as root. No signature, MAC or
hash is checked by the package, the updater, the web daemon `aistreamer` or U-Boot. Two ways reach
the updater: the web upload `POST /cgi-bin/cmd/update?FIRMWARE_SAVE` (accepted without credentials
on the emulated camera), and the online upgrade, whose "firmware index" and image are fetched over
plain HTTP from `download.acti.com` and whose index is dot-sourced by a root shell. An on-path
attacker therefore gets root code execution as soon as an administrator opens the firmware page,
and anyone who can deliver a file to the upload endpoint installs persistent firmware.

## Vulnerability Details

**1. Package: nothing binds it to the vendor.** `gzip -dc A1D-504-S1.06.18-AC.upg | tar tvf -` lists
`uImage_hi3516a` (legacy uImage, header CRC32 only), `rootfs_hi3516a_2k_128k_64M.img` (UBI/UBIFS),
`version.conf`, `fw_upg_patch/fw_upg_patch.sh`, `u-boot-hi3516a.bin`, `uboot_version.conf`. The
rootfs contains no script that hashes or verifies an update (`openssl dgst`, `sha256sum`, `gpg`
are never applied to firmware), and `u-boot-hi3516a.bin` only knows the uImage CRC32 checks
(`Bad Header Checksum`, `Bad Data CRC`). There is no verification key anywhere in the image.

![image](image/3.png)

**2. Updater `/etc/init.d/firmware` (127 lines, rootfs).** The only gates are: the file exists
(`:42-44`), `zcat download.tgz > /dev/null` (`:48-51`, gzip CRC), and — only when the caller passes
`0` as the second argument — a comparison of three fixed-offset substrings of `version.conf`
(`:20-39`, `:53-62`). Everything else is taken from the archive: the package's own
`uboot_version.conf` decides whether U-Boot is rewritten (`:67-78` → `/etc/init.d/bootloader:6-8`
`flash_eraseall /dev/mtd0; nandwrite -p /dev/mtd0 $2`), the raw tar members are streamed into the
inactive kernel and rootfs partitions (`:84-86`, `:91`, `:95`), the boot partition is switched
(`:101`) and `fw_upg_patch/fw_upg_patch.sh` from the archive is made executable and run as root
(`:108-112`).

![image](image/1.png)

**3. Entry points.** `usr/sbin/aistreamer` (stripped ARM; virtual address = file offset + 0x8000)
contains the form field `URL_FIRMWARE_IMAGE` (0x2647fc), the upload directory `/var/www/images/tmp`
(0x29d330, `%s/u%06u` at 0x29d324) and the command `/etc/init.d/firmware save %d %s %d` (0x2648b5);
the vendor page `WebUI/setup/setup_maintain_firmware-file_frame.html` posts that multipart form to
`/cgi-bin/cmd/update?FIRMWARE_SAVE` (`WebUI/js/js.js:229-262`). The hidden CGI
`80503736?BOOTLOADER_SAVE` (0x2678ce) is followed in the binary by the command
`/etc/init.d/bootloader save %s` (0x267896), which writes the supplied file straight to `/dev/mtd0`.
Additional `aistreamer` strings are `CHECK_NEW_FIRMWARE` (0x267538), `FIRMWARE_NETWORK` (0x26754b),
and the form-name table entries `FIRMWARE` (0x2b747c) and `FIRMWARE_SAVE` (0x2b7494). In testing,
the web upload invoked `/etc/init.d/firmware save 1 <file> 0`, so it also skips the `version.conf`
comparison and leaves only the gzip test. `usr/sbin/flash_eraseall` is a vendor wrapper around
`flash_erase`.

**4. Online upgrade chain (plain HTTP, sourced index).** `etc/default/default.conf:1195` sets
`FW_INDEX_URL='http://download.acti.com/nocache/id=5927'`. For the browser's `CHECK_NEW_FIRMWARE`
request (`WebUI/setup/setup_maintain_firmware-upgrade.html:103`) `aistreamer` runs
`/etc/init.d/auto_check_new_fw %s %d` (0x2673bf): the script downloads the index with `wget`
(`auto_check_new_fw:13`) and then **dot-sources the downloaded file** (`:38`), so every line an
HTTP server answers is executed by a root shell; the `HREF`/`AH1_FW_*` variables it defines decide
what is installed next (`:48-50`). `FIRMWARE_NETWORK` (`setup_maintain_firmware-file_frame_download.html:161`)
runs `/etc/init.d/fw_auto_upgrade ENCODER` (0x267484), which sources the result file
(`fw_auto_upgrade:7`), downloads `$HREF$FWLINK` over HTTP again (`:16`) and runs
`/etc/init.d/firmware save 1 /tmp/new_fw.bin 0` (`:18`) — argument `1` skips even the version
string comparison.

![image](image/2.png)

**5. Boot.** U-Boot boots the kernel with `bootm` (uImage CRC32 only) and never verifies the rootfs,
so a flashed image persists across reboots; nothing in the chain offers a trust anchor.

## Proof of Concept

Scripts and logs are in `poc/` (no real device or live server was contacted).

1. Repack the vendor package — `python3 -I poc/build_poc.py A1D-504-S1.06.18-AC.upg <out>`.
   The output `A1D-504-S1.06.18-AC-pwned.upg` (SHA-256 `e0f15bbccb66ab2c03cb199149edf26497535bea7e13dd7843df75d5e8c11e65`)
   is the vendor archive in which only `fw_upg_patch/fw_upg_patch.sh` differs: the genuine script
   plus three attacker lines in front of its final `exit 0` (print `uid`, write
   `/var/run/PWNED_HTTP_UPLOAD`). All other members are byte-identical
   (`poc/emu/logs/package_diff.txt`). The script also builds `evil_index.txt` (the four expected
   variables plus two shell lines) and a 663-byte attacker-built `evil_auto.upg`.
2. Upload path: `POST /cgi-bin/cmd/update?FIRMWARE_SAVE`, multipart field `URL_FIRMWARE_IMAGE`,
   no credentials — the camera answers `200 OK`, flashes the package and runs the script as root.
3. Online path: answer the camera's `GET /nocache/id=5927` (HTTP) with `evil_index.txt`; its shell
   lines run as root immediately, and `evil_auto.upg` is downloaded and flashed when the
   administrator clicks Apply.

Both were executed against the firmware running in QEMU (see Emulation Verification).

## Impact

An attacker who can deliver an update file — an on-path attacker during an administrator's firmware
check, or a client of the upload endpoint — installs an arbitrary kernel, rootfs and U-Boot and
executes arbitrary commands as root before the reboot (`fw_upg_patch.sh`). This is persistent,
full control of the camera (video, credentials, network position) with no way for the device or the
owner to notice; the sourced index alone already gives immediate root code execution. As an
additional unauthenticated side effect, an empty multipart POST to `FIRMWARE_SAVE` stopped services
and triggered a reboot (`tuggle rebooting by CgiHandleFwSaveCmd`).

## Suggested Remediation

1. Sign every package (e.g. a manifest of SHA-256 digests covered by an Ed25519/RSA signature) and
   verify it with a public key stored on the device in `/etc/init.d/firmware` before the first
   `flash_eraseall`, and enable U-Boot verified boot (signed FIT) so an unsigned image never boots.
2. Deliver index and image over HTTPS with certificate validation and parse the index as data
   instead of sourcing it; bind the downloaded image to the index by its digest.
3. Enforce administrator authentication and CSRF protection on every update endpoint (upload,
   `80503736`, `CHECK_NEW_FIRMWARE`, `FIRMWARE_NETWORK`) and reject firmware older than the
   installed version.

## Emulation Verification

- **Level: full_system.** QEMU 10.2.1, `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -accel tcg
  -m 768M -smp 1`, Debian kernel `vmlinuz-6.1.0-50-armmp`, the vendor UBIFS rootfs as initramfs
  (1,262 entries with their UBIFS modes) and the unmodified vendor boot chain `/sbin/init` →
  `rcS` → `service` → `streaming` → `aistreamer` (`httpd started on 80`, `GET /` = 200, 77,244
  bytes). Arch armel (glibc 2.16). Baseline boot logs are in `emulation_evidence/`.
- **Command:** `unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu/run_vm_poc.py poc <out> poc.cpio.gz'`
  (image built with `poc/emu/build_initramfs.py`; exact QEMU command line: `poc/emu/logs/qemu.cmd`).
  The VM runs in a route-less network namespace whose only reachable peer is a stand-in HTTP server
  (127.0.0.1:80) acting as the on-path attacker; `/etc/hosts` maps `download.acti.com` to it.
- **Flash recording & test harness:** `nandwrite` and `flash_eraseall` in the guest were instrumented
  to log target partition, byte count and SHA-256 while all vendor scripts and `aistreamer` ran
  unmodified. Because the `CHECK_NEW_FIRMWARE` CGI returned 401 (`ERROR: 401, authentication settings
  are not set`, including for `admin` with an empty password), PoC 1 invoked directly from the serial
  console the exact commands `aistreamer` issues for that request.

| Step | Observed (real output, `poc/emu/logs/`) |
|---|---|
| HTTP entry probes | `GET /cgi-bin/update?USER=admin&PWD=&CHECK_NEW_FIRMWARE` → `HTTP/1.1 401 Unauthorized` (no credentials, HTTP Digest and HTTP Basic with `admin` / empty password) |
| PoC 1 — index | stand-in server: `GET /nocache/id=5927 HTTP/1.1`, `Host: download.acti.com`, `User-Agent: Wget`; console: `[PAYLOAD-B15-09] shell lines inside the index fetched over plain HTTP executed: uid=0` |
| PoC 1 — image | `GET /Project/Firmware/evil_auto.upg`; `Erase mtd_bootp2`, `[STUB nandwrite] dev=/dev/mtd3 … bytes=74`, `/dev/mtd5 … bytes=74`, `[PAYLOAD-B15-09] fw_upg_patch.sh … executing: uid=0 euid=0`, parent `/bin/sh /etc/init.d/firmware save 1 /tmp/new_fw.bin 0` |
| PoC 2 — upload | `POST /cgi-bin/cmd/update?FIRMWARE_SAVE` (57,265,454-byte body, no credentials) → `HTTP/1.1 200 OK` / `OK`; console: `HttpFormParser: file:A1D-504-S1.06.18-AC-pwned.upg(57265259)`, `HandleFwSaveCmd` |
| PoC 2 — flash | `[STUB nandwrite] dev=/dev/mtd3 source=stdin bytes=3232776 sha256=07268d287c2bb3a1…` and `dev=/dev/mtd5 … bytes=69074944 sha256=bbf7c3d1b005837f…` — the unchanged vendor kernel and rootfs members |
| PoC 2 — payload | `[PAYLOAD-B15-09] fw_upg_patch.sh from the attacker package is executing: uid=0 euid=0`, parent `/bin/sh /etc/init.d/firmware save 1 /var/www/images/tmp/u300313 0`; marker `/var/run/PWNED_HTTP_UPLOAD = 'owned'`; then `received SAVE_REBOOT command` and the camera reboots |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

Both attack paths were confirmed end to end: index lines fetched over plain HTTP executed with
`uid=0`, both update flows streamed image data to `nandwrite` and executed the package's
`fw_upg_patch.sh` with `uid=0 euid=0`, and the upload endpoint returned `200 OK` without
credentials. PoC 1 reproduced in four full runs and PoC 2 in three with identical results.

## References

- Firmware URL: https://download.level1.info/Project/Firmware/A1D-504-S1.06.18-AC.upg
- Firmware ID: B15-09
- PoC scripts and emulation logs: `poc/` and `poc/emu/logs/`; baseline boot records: `emulation_evidence/`
