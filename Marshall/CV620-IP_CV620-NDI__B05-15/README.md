# Marshall CV620-IP / CV620-NDI — Firmware update verification relies solely on five header-embedded MD5 digests (no signature; forged header passes verification gate)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (also CWE-353 Missing Integrity Check, CWE-327 Use of a Broken Cryptographic Algorithm) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (see Impact for the `PR:N` case) |
| Affected firmware | `CV620-IP_CV620-NDI_Master_VHB124.zip` (Master Version VHB124, build date 2020/07/28) |
| SHA-256 | `638149b68cfa3fa35325ff2543a21d91118a62915730e793a2b7a9836f85c797` |
| Vendor | Marshall (Lumens design, TI DM8127 IPNC platform, ARMv7 / Angstrom, eglibc 2.12) |
| Firmware ID | B05-15 |
| Report date | 2026-12-29 |

## Summary
The "Master" firmware image of the Marshall CV620 camera (same image for CV620-IP and
CV620-NDI) is a 0x78-byte header followed by four sections: UBL (uboot-min), U-Boot,
kernel uImage and a UBI/SquashFS root file system. The vendor updater
`/opt/lumens/upgrade` accepts an image when the MD5 of the header and the MD5 of each
section equal five MD5 values that are stored **in that same header**. No key, signature
or certificate is involved anywhere in the chain (the only crypto the updater, `lumensCore`
and `lumensCms` import is `MD5_Init/Update/Final`). An attacker who can get a file into the
upload staging directory `/tmp/fwBin` (web upload through `/fw_upgrade/lumens_update.cgi`, whose
only check is that the file name contains `VHB124` and `.bin`, or the USB mass-storage path)
can therefore recompute the five MD5 values and flash arbitrary U-Boot, kernel and rootfs
content — for example a root file system with a known root password.

## Vulnerability Details

**Image format and check.** Header: `0x00` MD5(header with bytes 0x00-0x0f zeroed), `0x10`
`VHB124`, `0x17` build date, then four records `{MD5[16], size u32}` at `0x28/0x38`,
`0x3c/0x4c`, `0x50/0x60`, `0x64/0x74` for the sections at file offsets `0x78` (0x18000),
`0x18078` (0x25800), `0x3d878` (0x257800) and `0x295078` (0x1660000). The verify function of
`/opt/lumens/upgrade` (stripped ARM binary; function `0xb3ec`) reads the header, keeps a copy
of its first 16 bytes, zeroes them, hashes the 0x78 bytes with the wrapper at `0xc774`
(`MD5_Init`/`MD5_Update`/`MD5_Final` at `0xc794`-`0xc7b0`) and compares it with the copy
(`memcmp` at `0xb620`); it then hashes each section and compares it with the MD5 in the record
(`memcmp` at `0xb710`, `0xb74c`, `0xb78c`, `0xb7d4`); five equal comparisons return 1
(`0xb7e8`). For uploads from `/tmp/fwBin` (argument `0x200`) the header is first located
inside the staged multipart body (`0xb8c8`-`0xb914`).

![image](image/1.png)

`readelf -sW` on every binary of the chain: `upgrade`, `lumensCore`, `lumensCms` import only
`MD5_Init/MD5_Update/MD5_Final`; `boa` imports `SSL_*` for its HTTPS listener and nothing
else. No `RSA*`, `EVP*`, `X509*`, `PEM*`, `SHA*` symbol and no public key exists in the root
file system (`/etc/ssl_key.pem` + `/etc/ssl_cert.pem` are a hard-coded private key with a
self-signed certificate that expired on 2016-01-14, used for HTTPS only). The next boot stage
adds nothing: U-Boot 2010.06 only checks the uImage CRC32 (`nboot ... ; bootm`).

**How an image reaches the updater.** `boa` (`User root`, `Group root`, port 80, no `Auth`
directive in `/etc/boa.conf`) spools the body of `POST /fw_upgrade/lumens_update.cgi` to a
temporary file and passes its name in `TMP_FILE_NAME` (strings `%s/boa-temp.XXXXXX`,
`TMP_FILE_NAME` in `boa`). The unmodified CGI (`cgiMain` at `0xcca4`) reads the first 256
bytes of that file, looks for `filename="` (`0xcd84`), requires `VHB124` (`0xcdc0`) and
`.bin` (`0xcdd4`) in the name and renames the spooled file to `/tmp/fwBin/<name>`
(`rename` at `0xcecc`). It never looks at `HTTP_AUTHORIZATION`, `HTTP_COOKIE` or
`REMOTE_USER`. The page `/fw_upgrade/MaintJ.htm` then requests
`../vb.htm?setfirmwareupgrade=1`; `boa` hands this to `lumensCms` (taken from the original
analysis, not re-verified), which starts `/opt/lumens/upgrade` and queues the message the
updater waits for in `main` (`0xc338`):
SysV queue key `0x530304`, type 25, 128 bytes, `cmd = 0x32c` at `mtext+0x0c`, path selector
at `mtext+0x10` (`0x200` = `/tmp/fwBin/`, `0x180` = `/mnt/ramdisk/`, the USB path).

**What gets written.** After the check passes, `doUpgrade` (`0xc004`) erases and writes the
in-memory sections to `/dev/mtd0` (UBL), `/dev/mtd1` (U-Boot), `/dev/mtd3` (kernel) and the
rootfs section to the target chosen by `FindUpgradeFSMTDBlock` (`0x9820`; strings `mtd=4`,
`mtd=5`, `mtd8`), preceded by the 0x40-byte boot-slot flag record (magic `0x01234567` or
`0x7564321a`, written by `0x9fe8` -> `0x9b1c`). In the emulated run (command line `ubi.mtd=4`)
the rootfs section went to `/dev/mtd8` behind that flag. The candidate file is chosen by the
largest number after `VHB` in its name (`0xb4ac`-`0xb53c`); it is never compared with the
running version, so old or modified images are accepted too.

## Proof of Concept
`poc/forge.py` rebuilds an image from the vendor image: the rootfs section is replaced by the
vendor rootfs with one changed line (`/etc/passwd`: root password hash set to `crypt('cv620')`,
`poc/rebuild_rootfs.sh` + `poc/ubi_wrap.py`; the UBI volume is dynamic, so no per-LEB CRC
exists), the kernel uImage name is changed, and the five MD5 values are recomputed.
`--no-md5` keeps the vendor values as a negative control. Real server output:

![image](image/2.png)

Steps on a camera (not executed against a real device; the HTTP layer was not emulated, see below):

```sh
curl -F "files[]=@CV620-IP_CV620-NDI_Master_VHB124_poc.bin" http://<camera>/fw_upgrade/lumens_update.cgi
curl "http://<camera>/vb.htm?setfirmwareupgrade=1"     # device reboots into the forged image
```

## Emulation Verification
All dynamic checks ran in QEMU 10.2.1 on the server with the unmodified vendor binaries. The
vendor web server `boa` does not start in emulation (it exits with `CMEM Error: init: Failed
to open /dev/cmem`; it needs the TI CMEM/SysLink drivers of the vendor kernel), so the HTTP
layer itself was not emulated — everything behind it was. A plain `qemu-arm` run of
`/opt/lumens/upgrade` is not possible either (`Can't map system sharememory`: it needs the
SysV objects of the vendor daemons, `poc/evidence/updater_qemu_user_no_ipc.txt`).

**Level 2 - `qemu-arm` user mode, unmodified vendor upload CGI** (`poc/emu_cgi.sh`). The CGI
runs in a bwrap jail with the vendor rootfs read-only and only the CGI variables of a
`POST /fw_upgrade/lumens_update.cgi` (no `HTTP_AUTHORIZATION`, `HTTP_COOKIE`, `REMOTE_USER`),
invoked the way `boa` invokes it (`TMP_FILE_NAME` plus the spooled body on stdin). With the
forged file name it moves the 26,161,655-byte body into `/tmp/fwBin/`; with a name lacking
`VHB124` it answers `"FileName":"incorrect"` and stages nothing.

![image](image/3_emulation.png)

**Level 1 - full system** (`qemu-system-arm -M virt`, TCG, Cortex-A15, 768 MB, Debian armmp
kernel 6.1.0-50-armmp, vendor rootfs packed as initramfs by `poc/mkinitramfs.py`; driver
`poc/emu_vm.sh`, guest part `poc/guest_poc.sh`). The vendor `/sbin/init` reaches runlevel 5
and starts the vendor daemons (`swwdt`, `lumensCore`, `system_server`, `telnetd`), which
create the SysV IPC objects the updater uses. In the guest: (1) the unmodified vendor CGI is
run with the same `TMP_FILE_NAME` contract on a 26,161,655-byte body containing the forged
image, without any credential - it stages the body as
`/tmp/fwBin/CV620-IP_CV620-NDI_Master_VHB124_poc.bin` (`cmp`: byte-identical); (2) the
unmodified `/opt/lumens/upgrade` is started and given the message `lumensCms` sends (queue
`0x530304`, type 25, `cmd 0x32c`, arg `0x200`) by `/lab/launch`.

![image](image/4_emulation.png)

Observed with the forged image (MD5 values recomputed): the updater picks the staged file,
reports no checksum error, logs `[ INFO ] [upgrade.c:1643] FW Filesystem upgrade done` and
runs its flash routine on the stand-in `/dev/mtdN` (plain files; the kernel MTD ioctls are
answered by `poc/mtdshim.c` through `LD_PRELOAD`). `/dev/mtd0` received the 98,304-byte UBL section, while synthetic stand-in files `/dev/mtd1`, `/dev/mtd3`, and `/dev/mtd5` held 131,072-byte blocks differing from the raw sections and `/dev/mtd8` recorded the 8-byte boot-slot flag header (`67 45 23 01 98 ba dc fe`) and 17,696,768 bytes (payload content not byte-compared due to synthetic MTD ioctl shim limits). The same updater fed the control
image (same tampering, vendor MD5 values) prints
`*** Error *** [upgrade.c:882], FW kernel Chceksum Error!!!` and writes nothing:

![image](image/5_emulation.png)

Lab adaptations (no vendor code is changed): `boa` is replaced by the spooled request file it
would hand to the CGI; `/dev/mtdN` are stand-in files; `doUpgrade()` first asks the vendor
"state machine" service (queue `0x441113`) for a state change and blocks until it is answered,
and that service never answers in the VM (it waits for the missing TI hardware) - so `swwdt`,
`lumensCore` and `system_server` are suspended (`SIGSTOP`) and `poc/svcstandin.c` queues the
replies (it also creates the 944-byte shared memory segment, key `0x98019`). Open points: the
updater logged `fread failed! (Reserve total:1)` because the PoC body ends with CRLF after
the closing boundary; `/dev/mtd1` and `/dev/mtd3` received only one 131,072-byte erase block
each before the routine moved on (cause not analysed; an effect of the stand-in
`MEMGETINFO`/`MEMERASE` answers is possible); the rootfs write was cut short by the PoC.

| Item | Static evidence | Dynamic evidence |
|---|---|---|
| Five MD5 values are the only check | `0xb3ec`, imports | forged image: no checksum error, flashing starts; control: `FW kernel Chceksum Error` |
| Upload CGI checks only the file name | `cgiMain 0xcca4` | confirmed (`qemu-arm` and inside the VM) |
| Verification gate enters `doUpgrade` flash routine | `doUpgrade 0xc004` | Updater logged `FW Filesystem upgrade done` on synthetic MTD files (`/dev/mtd0` matched; `/dev/mtd1,3,5` held 131,072 B differing from raw sections; `/dev/mtd8` content not byte-compared; hardware NAND flash/boot not verified) |

Not verified dynamically: the HTTP layer (`boa` authentication, the
`vb.htm?setfirmwareupgrade=1` trigger and `lumensCms`; its message was replayed), a complete
flash with reboot, and the vendor kernel/U-Boot (the vendor kernel does not boot on any QEMU
machine). Full console log: `poc/evidence/vm_console_full.txt`.

## Impact
Because `/opt/lumens/upgrade` relies solely on five header-embedded MD5 digests with no cryptographic signature, an authenticated administrator (or an attacker on an unauthenticated `boa` deployment, if applicable) can pass modified firmware past the verification gate; full persistent execution on real hardware depends on physical NAND partition flashing (telnetd is started unconditionally by
`/etc/init.d/telnetd`), and U-Boot/kernel can be replaced as well. The score assumes the
attacker holds the web login (`PR:H`): the vendor web UI logs in with HTTP Basic
credentials over cleartext HTTP, and the upload CGI itself needs no credential. If the vendor
`boa` does not enforce the login for `/fw_upgrade/lumens_update.cgi` — the CGI does not, and
`boa.conf` has no `Auth` directive — the vector becomes
`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (9.8); this could not be established from
the stripped `boa` binary (see Verification notes). The same lack of a signature means there
is also no downgrade protection.

## Suggested Remediation
1. Sign each image section (or the header) with a vendor key held off-device and verify the
   signature in `/opt/lumens/upgrade` (and in U-Boot) with a public key stored in a
   read-only partition; reject unsigned images. MD5 must not be used for integrity.
2. Enforce authentication for the upload CGI and the `setfirmwareupgrade` command inside the
   server (not only in the page), add an anti-rollback counter, and do not run the web server
   and the updater as root.
3. Replace the hard-coded TLS key/certificate by per-device keys, and do not start telnetd
   unconditionally.

## References
- Firmware URL: https://marshall-usa.com/software/CV620-IP_CV620-NDI_Master_VHB124.zip
- Firmware ID: B05-15 (vendor zip SHA-256 `638149b6…85c797`, inner `.bin` SHA-256
  `554d36531f1f055464de811d99c4eb19c79e21a8270be477518c23bd6d3b0120`)
- Files: `/opt/lumens/upgrade`, `/var/www/fw_upgrade/lumens_update.cgi`, `/opt/ipnc/boa`,
  `/etc/boa.conf`, `/var/www/fw_upgrade/MaintJ.htm`

## Verification notes
- Re-verified on the real firmware: the five MD5 values of the shipped image were recomputed
  and match (header `9de38292…`, UBL `ab5b083b…`, U-Boot `f9dd1d2b…`, kernel `775706ce…`,
  rootfs `9e7427ba…`); the disassembly of `0xb3ec`, `0xc774`, `main` and the multipart
  handling was re-read from the binary and matches the original report.
- Corrections to the original analysis: (1) the CGI does not create `/tmp/cgicXXXXXX` and copy
  the file part — `boa` spools the whole POST body to `boa-temp.XXXXXX` and the CGI only
  renames it, so `/tmp/fwBin/<name>` is the complete multipart body; the updater locates the
  image header inside it. (2) The trigger message layout is `cmd` at `mtext+0x0c` and the path
  selector at `mtext+0x10` (not part of the original report's description). (3) Before
  checking the image, `doUpgrade` sends a request to the vendor "state machine" service
  (queue `0x441113`) and blocks until it is answered. (4) In the emulation the rootfs section
  was written to `/dev/mtd8` behind the boot-slot flag, not to `/dev/mtd4`/`/dev/mtd5` as the
  original report assumed for `ubi.mtd=4`. (5) Source lines of the updater, from its own
  messages: `upgrade.c:536` (file selection), `853` (read), `882` (kernel checksum error),
  `1643` (filesystem done).
- Not verified: whether `boa` requires HTTP Basic credentials for the upload path and the
  trigger command; `boa` does not start in emulation (it needs the TI CMEM driver).
