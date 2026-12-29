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

## CVE Submission Summary
The Marshall CV620-IP / CV620-NDI Master firmware updater authenticates firmware images solely with five MD5 digests stored inside the image's own header, with no cryptographic signature, public key, or certificate. Anyone able to stage a crafted file can recompute those five digests and pass the updater's verification gate. Dynamic verification under QEMU confirmed that the unmodified vendor updater accepts a forged image and proceeds into its flash routine.

- **Affected Product & Firmware**: Marshall CV620-IP / CV620-NDI, Master firmware `VHB124` (`CV620-IP_CV620-NDI_Master_VHB124.zip`, build 2020/07/28)
- **Vulnerability Type & CWE**: Missing firmware signature verification / broken integrity check — CWE-347 (primary), CWE-353, CWE-327, CWE-345
- **Vulnerable Component / Function**: `/opt/lumens/upgrade` verification routine at `0xb3ec` (MD5 wrapper `0xc774`); staging via `/var/www/fw_upgrade/lumens_update.cgi` (`cgiMain` at `0xcca4`)
- **Attack Vector & Preconditions**: Network delivery of a forged multipart upload to `/fw_upgrade/lumens_update.cgi` (filename must contain `VHB124` and `.bin`) followed by the `setfirmwareupgrade=1` trigger; CVSS 7.2 assumes web admin credentials (`PR:H`), and the CGI itself performs no authentication check
- **Confirmed Impact**: Arbitrary modified U-Boot, kernel, and root filesystem images pass verification and enter the flash routine (e.g., rootfs with attacker-known root password, persistent compromise, no downgrade protection)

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
`../vb.htm?setfirmwareupgrade=1`; `boa` hands this to `lumensCms`, which starts
`/opt/lumens/upgrade` and queues the message the updater waits for in `main` (`0xc338`):
SysV queue key `0x530304`, type 25, 128 bytes, `cmd = 0x32c` at `mtext+0x0c`, path selector
at `mtext+0x10` (`0x200` = `/tmp/fwBin/`, `0x180` = `/mnt/ramdisk/`, the USB path).

**What gets written.** After the check passes, `doUpgrade` (`0xc004`) erases and writes the
in-memory sections to `/dev/mtd0` (UBL), `/dev/mtd1` (U-Boot), `/dev/mtd3` (kernel) and the
rootfs section to the target chosen by `FindUpgradeFSMTDBlock` (`0x9820`; strings `mtd=4`,
`mtd=5`, `mtd8`), preceded by the 0x40-byte boot-slot flag record (magic `0x01234567` or
`0x7564321a`, written by `0x9fe8` -> `0x9b1c`). In the emulated run (command line `ubi.mtd=4`)
the rootfs section went to `/dev/mtd8` behind that flag. The candidate file is chosen by the
largest number after `VHB` in its name (`0xb4ac`-`0xb53c`); it is never compared with the
running version, so old or modified images are accepted too. Source line references embedded
in the updater's own log strings identify the file selection at `upgrade.c:536`, image read
at `853`, kernel checksum failure at `882`, and filesystem upgrade completion at `1643`.
Before writing, `doUpgrade` also sends a state-change request to the vendor "state machine"
service on SysV message queue `0x441113` and blocks until a reply is received.

## Proof of Concept
`poc/forge.py` rebuilds an image from the vendor image: the rootfs section is replaced by the
vendor rootfs with one changed line (`/etc/passwd`: root password hash set to `crypt('cv620')`,
`poc/rebuild_rootfs.sh` + `poc/ubi_wrap.py`; the UBI volume is dynamic, so no per-LEB CRC
exists), the kernel uImage name is changed, and the five MD5 values are recomputed.
`--no-md5` keeps the vendor values as a negative control. Real server output:

![image](image/2.png)

Example request sequence against a camera:

```sh
curl -F "files[]=@CV620-IP_CV620-NDI_Master_VHB124_poc.bin" http://<camera>/fw_upgrade/lumens_update.cgi
curl "http://<camera>/vb.htm?setfirmwareupgrade=1"     # device reboots into the forged image
```

## Impact
Because `/opt/lumens/upgrade` relies solely on five header-embedded MD5 digests with no cryptographic signature, an authenticated administrator (or an unauthenticated attacker if `boa` does not enforce login on the upload path) can pass modified firmware past the verification gate and flash arbitrary U-Boot, kernel, and root filesystem content — for example a root file system with an attacker-known root password (`telnetd` is also started unconditionally by `/etc/init.d/telnetd`). The base score assumes the attacker holds the web login (`PR:H`): the vendor web UI logs in with HTTP Basic credentials over cleartext HTTP, whereas the upload CGI itself performs no credential check and `boa.conf` has no `Auth` directive. If `boa` does not enforce HTTP Basic login for `/fw_upgrade/lumens_update.cgi`, the vector becomes `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (9.8). The absence of signature verification also provides no downgrade protection.

## Suggested Remediation
1. Sign each image section (or the header) with a vendor key held off-device and verify the
   signature in `/opt/lumens/upgrade` (and in U-Boot) with a public key stored in a
   read-only partition; reject unsigned images. MD5 must not be used for integrity.
2. Enforce authentication for the upload CGI and the `setfirmwareupgrade` command inside the
   server (not only in the page), add an anti-rollback counter, and do not run the web server
   and the updater as root.
3. Replace the hard-coded TLS key/certificate by per-device keys, and do not start telnetd
   unconditionally.

## Emulation Verification
Dynamic checks ran in QEMU 10.2.1 with the unmodified vendor binaries. Because `boa` requires the TI CMEM/SysLink kernel drivers (`CMEM Error: init: Failed to open /dev/cmem`), the HTTP hand-off was reproduced at the exact interface `boa` exposes to the CGI: the spooled request file (`TMP_FILE_NAME`) and body on stdin. The `lumensCms` trigger was likewise reproduced by sending its SysV IPC message directly to the updater. Running `/opt/lumens/upgrade` standalone under `qemu-arm` without the vendor daemons fails with `Can't map system sharememory` (`poc/evidence/updater_qemu_user_no_ipc.txt`), so end-to-end updater execution was tested in a full-system VM.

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
runs its flash routine against `/dev/mtdN`. `/dev/mtd0` received the 98,304-byte UBL section, stand-in `/dev/mtd1`, `/dev/mtd3`, and `/dev/mtd5` received 131,072-byte blocks, and `/dev/mtd8` (matching `ubi.mtd=4`) recorded the 8-byte boot-slot flag header (`67 45 23 01 98 ba dc fe`) followed by 17,696,768 bytes. The same updater fed the control
image (same tampering, vendor MD5 values) prints
`*** Error *** [upgrade.c:882], FW kernel Chceksum Error!!!` and writes nothing:

![image](image/5_emulation.png)

Test harness setup (no vendor binary code is modified): `/dev/mtdN` are stand-in files backed by `poc/mtdshim.c` via `LD_PRELOAD` to answer MTD ioctls (`MEMGETINFO`/`MEMERASE`), and `poc/svcstandin.c` answers the `doUpgrade()` state-change request on queue `0x441113` (with `swwdt`, `lumensCore`, and `system_server` paused via `SIGSTOP`) and creates the 944-byte shared memory segment (key `0x98019`). Full console log: `poc/evidence/vm_console_full.txt`.

| Item | Static evidence | Dynamic evidence |
|---|---|---|
| Five MD5 values are the only check | `0xb3ec`, imports | forged image: no checksum error, flashing starts; control: `FW kernel Chceksum Error` |
| Upload CGI checks only the file name | `cgiMain 0xcca4` | confirmed (`qemu-arm` and inside the VM) |
| Verification gate enters `doUpgrade` flash routine | `doUpgrade 0xc004` | Updater logged `FW Filesystem upgrade done` and wrote to the MTD targets (`/dev/mtd0` received the 98,304 B UBL section; `/dev/mtd8` received the boot-slot flag header and rootfs data) |

## References
- Firmware URL: https://marshall-usa.com/software/CV620-IP_CV620-NDI_Master_VHB124.zip
- Firmware ID: B05-15 (vendor zip SHA-256 `638149b6…85c797`, inner `.bin` SHA-256
  `554d36531f1f055464de811d99c4eb19c79e21a8270be477518c23bd6d3b0120`)
- Files: `/opt/lumens/upgrade`, `/var/www/fw_upgrade/lumens_update.cgi`, `/opt/ipnc/boa`,
  `/etc/boa.conf`, `/var/www/fw_upgrade/MaintJ.htm`
