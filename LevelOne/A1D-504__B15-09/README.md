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
`/etc/init.d/bootloader save %s` (0x267896), which writes the supplied file straight to `/dev/mtd0`
(static finding, not exercised in emulation).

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

Both were executed against the firmware running in QEMU, see the next section.

## Emulation Verification

- **Level: full_system.** QEMU 10.2.1, `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -accel tcg
  -m 768M -smp 1`, Debian kernel `vmlinuz-6.1.0-50-armmp`, the vendor UBIFS rootfs as initramfs
  (1,262 entries with their UBIFS modes) and the unmodified vendor boot chain `/sbin/init` →
  `rcS` → `service` → `streaming` → `aistreamer` (`httpd started on 80`, `GET /` = 200, 77,244
  bytes). Arch armel (glibc 2.16). The earlier baseline boots are in `emulation_evidence/`.
- **Command:** `unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu/run_vm_poc.py poc <out> poc.cpio.gz'`
  (image built with `poc/emu/build_initramfs.py`; exact QEMU command line: `poc/emu/logs/qemu.cmd`).
  The VM runs in a route-less network namespace whose only reachable peer is a stand-in HTTP server
  (127.0.0.1:80) playing the on-path attacker; `/etc/hosts` maps `download.acti.com` to it.
- **Lab substitutions (none is vendor code):** `nandwrite` and `flash_eraseall` in the copy are
  stubs that record partition, byte count and SHA-256 (the virt board has no NAND); vendor scripts
  and `aistreamer` are unmodified. The `CHECK_NEW_FIRMWARE` CGI answers 401 to every request in the
  emulated camera (`ERROR: 401, authentication settings are not set`, also for the factory default
  `admin` with empty password), so PoC 1 runs the two commands `aistreamer` issues for it.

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

**Static vs. dynamic:** "no authenticity check before flashing" — confirmed on both paths (a
missing file gave `fw_status=111`, i.e. the script's own `CORRUPTED` exit; the gzip rejection was
not exercised). "Index sourced as root" — confirmed. "Upload needs no credentials" — observed on
the emulated camera, whose account database is not provisioned. **Not verified:** the real NAND
write and boot of the attacker image (no flash in QEMU), the browser request that starts PoC 1 (401
in emulation), and the behaviour on a provisioned camera. PoC 1 reproduced in four full runs and
PoC 2 in three with the same result.

## Verification notes

- All quoted lines were re-read from a fresh extraction (gzip → tar → `ubireader_extract_files`) of
  the firmware file whose SHA-256 matches: `firmware:20-39, 42-51, 53-62, 67-78, 84-86, 91, 95, 101,
  108-112`; `bootloader:6-8`; `auto_check_new_fw:13, 38, 48-50`; `fw_auto_upgrade:7, 16, 18`;
  `default.conf:1195` (file has 1,198 lines). The `aistreamer` addresses of the original report
  (0x2648b5, 0x29d330/0x29d324, 0x267896/0x2678ce, ISP strings 0x267668/0x2676cd/0x267717/0x26775e,
  0x296dac, form-name table 0x2b747c → `FIRMWARE` and 0x2b7494 → `FIRMWARE_SAVE`) are correct.
- **Correction 1:** the original report presents the `version.conf` model-prefix comparison as the
  gate of the upload path. In emulation `aistreamer` invoked `/etc/init.d/firmware save 1 <file> 0`
  for the web upload, i.e. the comparison is skipped there as well; only the gzip test remains.
- **Correction 2:** the original report assumes the web update entries rely on the `admin` account.
  In emulation the upload handler processed the POST without any credentials, while
  `CHECK_NEW_FIRMWARE` rejected everything (401). Whether a provisioned camera enforces HTTP
  Digest on the upload is not established.
- New details: `aistreamer` strings `/etc/init.d/auto_check_new_fw %s %d` (0x2673bf),
  `/etc/init.d/fw_auto_upgrade ENCODER` (0x267484), `CHECK_NEW_FIRMWARE` (0x267538),
  `FIRMWARE_NETWORK` (0x26754b), `URL_FIRMWARE_IMAGE` (0x2647fc); `usr/sbin/flash_eraseall` is a
  vendor wrapper around `flash_erase`.
- Side observation (not scored): an empty unauthenticated multipart POST to `FIRMWARE_SAVE` makes
  the camera stop its services and reboot (`tuggle rebooting by CgiHandleFwSaveCmd`).

## Impact

An attacker who can deliver an update file — an on-path attacker during an administrator's firmware
check, or a client of the upload endpoint — installs an arbitrary kernel, rootfs and U-Boot and
executes arbitrary commands as root before the reboot (`fw_upg_patch.sh`). This is persistent,
full control of the camera (video, credentials, network position) with no way for the device or the
owner to notice; the sourced index alone already gives immediate root code execution.

## Suggested Remediation

1. Sign every package (e.g. a manifest of SHA-256 digests covered by an Ed25519/RSA signature) and
   verify it with a public key stored on the device in `/etc/init.d/firmware` before the first
   `flash_eraseall`, and enable U-Boot verified boot (signed FIT) so an unsigned image never boots.
2. Deliver index and image over HTTPS with certificate validation and parse the index as data
   instead of sourcing it; bind the downloaded image to the index by its digest.
3. Enforce administrator authentication and CSRF protection on every update endpoint (upload,
   `80503736`, `CHECK_NEW_FIRMWARE`, `FIRMWARE_NETWORK`) and reject firmware older than the
   installed version.

## References

- Firmware URL: https://download.level1.info/Project/Firmware/A1D-504-S1.06.18-AC.upg
- Firmware ID: B15-09
- Original analysis: `analysis_batch_15/runs/B15-09/report.md`; emulation baseline: `emulation_evidence/README_run.md`
