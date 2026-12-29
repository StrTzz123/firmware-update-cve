# LevelOne WAP-8131 — Firmware update is never authenticated: attacker-controlled rootfs (and boot loader on the fail-open path) is installed as supplied; FIT CRC32 values are not even compared

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check); CWE-354 (Improper Validation of Integrity Check Value) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` — unauthenticated attacker on the delivery path of the cloud (plain HTTP) / TFTP update. The web-upload variant needs the admin session (`AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` = 7.2). |
| Affected firmware | `WAP-8131-V1-S-Build20221116092728-EN.zip` → `WAP-8131-V1-S-Build20221116092728-EN (2).ubin` (OpenWrt Chaos Calmer 15.05.1 / Qualcomm QSDK, Linux 4.4.60, IPQ6018, aarch64) |
| SHA-256 | zip `5c2353c62c076dd88e841ab1a4a49fe38875ef69b4c9215086e861f3301debe8`; .ubin `a2c65e152a4fa7b052e726af2221fe6576a63f2dde97e9963e5042e8dd1a586a` |
| Vendor | LevelOne |
| Firmware ID | B02-03 |
| Report date | 2026-12-29 |

## CVE Submission Summary

LevelOne WAP-8131 firmware updates are never cryptographically authenticated: the U-Boot FIT container carries only CRC32 values, and the device-side update chain performs structure checks and a `dumpimage -c` check that exits 0 ("passed") whenever secure-boot sysfs gates are absent or read `0`. An attacker able to deliver an update file installs an arbitrary rootfs and boot loader with persistent control of the device; full-system and user-mode emulation confirmed that forged images pass the unmodified vendor CGI, `sysupgrade`, and `dumpimage -c` chain.

- **Affected Product & Firmware**: LevelOne WAP-8131 (V1), firmware `WAP-8131-V1-S-Build20221116092728-EN` (Qualcomm IPQ6018, aarch64 musl, OpenWrt Chaos Calmer 15.05.1 / QSDK 2016.01, Linux 4.4.60).
- **Vulnerability Type & CWE**: CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-494 (Download of Code Without Integrity Check) and CWE-354 (Improper Validation of Integrity Check Value). CVSS 3.1: 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`.
- **Vulnerable Component / Function**: `parentcgi` `sys_mamage` handler (`0x4200` / `upgrade()` `0x40ec`) → `/sbin/sysupgrade` `platform_check_image` (`lib/upgrade/platform.sh:269-330`) → `usr/bin/dumpimage -c` (`0x10878` / `0xe3a0` / `0xe428` fail-open gate) → `flash_section` (`platform.sh:219-254`).
- **Attack Vector & Preconditions**: Unauthenticated on the delivery path of plain-HTTP cloud (`cloud-client`) or TFTP/FTP CAPWAP (`WTP`) updates (CVSS 8.1, AC:H); unauthenticated web upload in the MAC-error state (`macmanage authmac` ≠ `OK`); otherwise requires an authenticated admin session (`stork` cookie).
- **Confirmed Impact**: Persistent installation of attacker-controlled rootfs/kernel and U-Boot boot loader surviving factory resets, giving complete firmware-level control (backdoors, credential theft, traffic interception/redirection).

## Summary
The WAP-8131 firmware update file is a U-Boot FIT image whose 17 sections carry only CRC32 values and no cryptographic signature of any kind. The device-side update chain (web CGI → `sbin/sysupgrade` → `lib/upgrade/platform.sh`) verifies no vendor signature of the update before writing it to flash: it checks the FIT structure, extracts the sections and runs `dumpimage -c`, a "board upgrade check" that exits 0 whenever the Qualcomm secure-boot sysfs interfaces are absent or read `0`. The FIT CRC32 values themselves are never compared, and the rootfs is not covered in the other two states of that tool either: the TrustZone path only forwards boot-chain sections (`u-boot` and the kernel), and the QFPROM/OpenSSL path checks only those. Dynamic verification with the unmodified vendor CGI, `sysupgrade` scripts, and `dumpimage` binary confirmed that forged images — both CRC32-restamped and with stale CRC32 values — pass the entire check chain and deliver attacker-controlled boot loader and rootfs sections to the flash utilities. An attacker who can supply an update file — on the path of the plain-HTTP cloud update or the TFTP fetch, in the MAC-error state without any login, or as an authenticated admin — therefore installs an attacker-controlled rootfs (and, on the fail-open path, boot loader) with full and persistent control of the device.

## Vulnerability Details

### 1. Update container: CRC32 only
`*.ubin` (32,808,528 B) is an FDT v17 FIT ("Flashing nor 100 10000") with images `script`, `sbl1-*`, `mibib-*`, `bootconfig-*`, `bootconfig1-*`, `tz-*`, `devcfg-*`, `rpm-*`, 7 × `ddr-*`, `u-boot-*`, `ubi-*`. Every image has exactly one hash node `hash@1` with `algo = "crc32"`; there is no `signature`/`signature@` node and no `configurations` node (checked by parsing the structure block; all 17 stored CRC32 values match the data, e.g. `ubi` = `0xdbe8d5aa`).

### 2. Web entry point: the request body is stored unverified and handed to sysupgrade
`etc/lighttpd/lighttpd.conf:224` routes `cgi-bin/sys_mamage` to `/var/www/cgi-bin/sys_mamage`, a symlink to `www/cgi-bin/parentcgi`; the browser page `www/desktop/views/system/dev_upgrade.html:106` posts the file to `/cgi-bin/sys_mamage?opcode=5&reset=<0|1>` (its only validation is the `.ubin` extension, lines 110-112). `parentcgi` dispatches on `argv[0]` through a table at `.data 0x1f008` (`sys_mamage` → handler `0x4200`).
![image](image/1.png)
* `0x4280-0x42b4`: the session-token check (`get_token("stork=")` + `auth_token(REMOTE_ADDR, token)`) is executed **only** when `Dev_OP_Check_Mac()` returns 1 — i.e. when `macmanage authmac` prints `OK` (`libdev_op_api.so 0x6000`: `popen("macmanage authmac")`; the vendor helper checks the device MAC against the `<first MAC> <count>` ranges listed in `usr/sbin/bindmac.conf`). Otherwise the request proceeds unauthenticated. The handler reads the query parameter `reset` (`0x434c`); the separate `UPGRADE_RESET` parameter and `rm -f /var/dataconfig/product.conf` belong to the legacy `sys_dev` handler (`0x7a14`, branch `0x7e70-0x7ef4`, a commented-out URL in `dev_upgrade.html:105`).
* `upgrade()` `0x40ec`: deletes `/tmp/upgrade_sw.bin`, stores the POST body there via `save_queue_for_upload()` (`libcomm_api.so 0x8ac0`: `CONTENT_LENGTH` → `fopen("wb+")` → 1 KiB `fread`/`fwrite` loop; the multipart part headers are skipped, the file content is never inspected), then `sc_do_system("/sbin/sysupgrade %s /tmp/upgrade_sw.bin >/dev/null 2>&1 &")` with `"-n"` when `reset > 0`.

### 3. The "image check": structure only
`sbin/sysupgrade:186-196` calls `platform_check_image` (`lib/upgrade/platform.sh:269-330`): `image_is_FIT` (exit status of `dumpimage -l`), presence of a section named `ubi`, `image_demux` (`dumpimage -i … -o /tmp/<section>.bin` for every section), then `dumpimage -c $1` (line 324); any non-zero exit triggers `reboot`. None of these calls compares the FIT hash values with the data (confirmed dynamically: a forged image whose CRC32 nodes were left stale is accepted identically). With `reset=1` the script skips `platform_pre_upgrade` (line 226) and goes `ubus call system upgrade` → `kill_remaining` → `run_ramfs … do_upgrade` (`lib/upgrade/common.sh:228-249`); with `reset=0` (the web UI default) it runs `platform_pre_upgrade` → `ubus call system nandupgrade` → procd/exec `/tmp/upgraded` → `sysupgrade nand <file>` → `nand_upgrade_stage2` (`lib/upgrade/nand.sh:287-313`) → `nand_do_upgrade_stage2` (`:275-285`, which identifies the file type by its first 4 bytes only). Neither flow performs any authenticity or integrity verification.
![image](image/2.png)

### 4. `dumpimage -c` — the only verification-like step fails open
`usr/bin/dumpimage` (QSDK 2016.01): the `-c` option (`main` `0x4e28`) calls the dispatcher at `0x10878` and uses its return value as the exit code:
* `0x10884` → `0xe428`: `stat("/sys/sec_upgrade/sec_auth")`; if it fails (`perror("stat")`) the TrustZone branch is skipped.
* `0x108cc` → `0xe3a0`: `open()`+`read()` of `/sys/devices/system/qfprom/qfprom0/authenticate`; **open failure or first byte `0` → returns 0 → dispatcher returns 0 (`0x108b4: mov w0, w19`) → exit code 0 = "check passed"** (a `read()` of ≤ 0 bytes returns 1, so only `open()` failure or a `0` byte fails open). Nothing about the image has been read at that point.
* TrustZone branch (`0xf638`, `0x10708`): only writes `"<sw_id> <path>"` records (u-boot, the kernel extracted from `ubi` by `0xf7e8`, tz, sbl1, rpm, devcfg) to the `sec_auth` node; the rootfs itself is never submitted.
* QFPROM branch (`0xf450`, `0x10610`): openssl RSA path for sections matched against a 9-entry registry at `.data 0x2ea78` (u-boot, hlos, ubi, tz, sbl1, sbl2, sbl3, rpm, devcfg; only `ubi` has a handler, `+0x230 → 0xf7e8`). The anti-rollback (version) check is conditional: it is skipped with `"Version check is not enabled, upgrade to continue !!!"` (`0x1b5c0`, via `0xe6b8 → 0xe468`) whenever the QFPROM `*_version` values cannot be read.
![image](image/3.png)

### 5. Flash path: raw sections into the partitions
`platform_do_upgrade` (`platform.sh:346-381`) runs `flash_section` for every section (`219-254`): `ubi*` → `do_flash_ubi` (`159-183`) → `ubiformat /dev/mtdN -y -f /tmp/<ubi>.bin` (line 182, partition `rootfs`); `u-boot*`, `sbl1*`, `tz*`, `devcfg*`, `rpm*`, `ddr-<BOARD>*` → `do_flash_mtd` (`88-98`) → `dd if=/tmp/${bin}.bin bs=${pgsz} conv=sync | mtd -e /dev/mtdN write - /dev/mtdN` (line 97).
The U-Boot recovery script embedded in the FIT (`script` = flash.scr: `imxtract` + `sf erase`/`sf write` for the NOR sections, `nand device 0 && nand erase 0x00000000 0x03c00000` + `nand write $fileaddr 0x00000000 0x01c40000` for `ubi`) likewise contains no verification call.

### 6. What is actually signed in the vendor image
Only the `sbl1` and `tz` sections contain Qualcomm certificate material (strings `QUALCOMM` / `Qualcomm Cryptographic Operations`); `u-boot` (605,104 B), `rpm` and `devcfg` contain none, and `ubi` (kernel FIT + rootfs + wifi_fw), `script`, `mibib`, `bootconfig*` are not in a signed format at all. The kernel FIT inside the UBI volume has `crc32`+`sha1` hash nodes and no signature. U-Boot image authentication is conditional on the secure-boot fuse (`secure_authenticate`, `secure boot fuse is (not) enabled`, `Kernel image authentication failed`), and the kernel's update-authentication drivers are gated by the same QFPROM/sysfs interfaces (`qcom_sec_upgrade_auth`, `qcom_qfprom_show_authenticate`). Hence the boot loader and the whole operating-system payload are attacker-replaceable in every code path above.

### 7. Reachability / attacker model
* **Normal device state**: the web upload needs a valid admin session (cookie `stork`, checked by `auth_token` against `REMOTE_ADDR`). lighttpd adds none: `lighttpd.conf:262-269` contains an `auth.require` (HTTP basic for `/`), but `mod_auth` is not in `server.modules` (`:14-28`) and the referenced user file is not part of the firmware, so it is not enforced (during emulation `GET /` and the upload both succeeded without any `Authorization` header).
* **MAC-error state** (`macmanage authmac` ≠ `OK`, e.g. a device MAC outside the ranges listed in `usr/sbin/bindmac.conf`): no session is required for `sys_mamage` — this is the state reproduced in the emulation.
* **Network path, no credentials**: `usr/sbin/cloud-client` (started by `usr/sbin/systemconf`) talks to `http://%s/cloudnetlot/backend/…`, fetches the image with `wget -T 200 -O %s  %s` and compares only an MD5 value supplied by the same server (`"Download file MD5:%s"`, `"Download get  MD5:%s"`, `"Auth MD5:OK"`, local value from `md5sum %s | cut -f1 -d" " > %s`) before `/sbin/sysupgrade  %s >/dev/null 2>&1 &`; the CAPWAP agent `usr/sbin/WTP` creates `/tmp/upgradeImage.img` for AC-supplied image data ("Save image size and hash info") and runs `/usr/sbin/upgradecw.sh %s %s %d %d`, which pulls the image with `tftp -gr ${imgname} ${url}` or `wget … ftp://${url}/${imgname}` and calls `/sbin/sysupgrade [-n] /tmp/${imgname}` after a transfer-success check only (`usr/sbin/upgradecw.sh:17-32`). `sysupgrade -F/--force` skips the (structure-only) check altogether. (Cloud/CAPWAP delivery strings verified in the vendor binaries.)

## Proof of Concept
Scripts are in `poc/` (all operate on a scratch copy; the firmware file is never modified). Run on a Linux host with the unpacking tools (`7z`, `unsquashfs`, `ubireader_extract_images`) on `PATH`:
1. `poc/unpack.sh <work> <vendor.zip>` — unpack to `<work>/x`.
2. `poc/forge_evil_image.sh <work>` — builds `poc/evil_restamp.ubin`: the `ubi` section's `ubi_rootfs` SquashFS is rebuilt with one extra OpenWrt init script (`poc/backdoor/etc/init.d/fwsign_poc`, symlinked as `/etc/rc.d/S99fwsign_poc`, which only logs a marker) and transplanted into the vendor UBI image (UBI headers untouched, `poc/ubi.py`); one byte of the `u-boot` banner string is changed; the two FIT CRC32 values are re-stamped (`poc/fit.py`). Deterministic result: sha256 `1c886a92654314de972bc92d73379ea4bcfdad9062855ac98d686f0df51fbac0` (ubi section md5 `17e1d36bf3e3e45a6c5e82807f1ecc01`). `evil_badcrc.ubin` (sha256 `518ce77d0af6bd8584398fc4adf7b5232fa73ad15fb2dd3cc554b411c3dab0c4`) carries the same changes with the CRC32 nodes left stale.
3. Deliver it the way the browser does — no cookie:
```sh
curl -F 'file=@evil_restamp.ubin;type=application/octet-stream' \
     'http://<device>/cgi-bin/sys_mamage?opcode=5&reset=1'
# -> HTTP/1.1 200 OK   {"result":"0","devip":"192.168.188.253"}   (5-6 s for 32 MB in emulation)
```
The device then runs `/sbin/sysupgrade -n /tmp/upgrade_sw.bin`, flashes `u-boot` to `0:APPSBL` and the rootfs image to the `rootfs` UBI partition, and reboots with the attacker's firmware.

## Impact
An attacker who can get an update file to the device replaces the boot loader and the complete rootfs/kernel with arbitrary content: persistent firmware-level control (backdoors, credentials, traffic interception/redirection, botnet membership) that survives factory resets and cannot be removed by re-flashing from the web UI. The unauthenticated delivery paths (plain-HTTP cloud update, TFTP) expose every device on a network the attacker can intercept. U-Boot only authenticates the kernel when the secure-boot fuse is blown (`secure boot fuse is enabled` / `… not enabled` strings), so on unfused parts the modified kernel is booted as well.

## Suggested Remediation
1. Sign the complete update image (boot loader, kernel FIT and rootfs) with a vendor key (e.g. a RSA/ECDSA signature over the FIT or an OpenWrt `fwtool` style signature + hash) and verify it in `platform_check_image` with a public key stored in the rootfs, refusing the image (and never calling `reboot` into an unverified state) when the signature is absent or invalid; fail closed if the verification tool cannot run.
2. Remove the fail-open branch of `dumpimage -c` (missing/`0` secure-boot state must mean "refuse unsigned images"), make the version/anti-rollback check mandatory, and verify the FIT hash values before every `flash_section`.
3. Fetch updates only over authenticated TLS (or verify the signature independently of the transport), replace the server-supplied MD5, and require the admin session unconditionally (also in the MAC-error state).

## Emulation Verification

Full-system emulation (`qemu-system-aarch64 -M virt,gic-version=3 -cpu cortex-a57 -accel tcg -smp 2 -m 1024M -kernel <Debian 6.1.0-50-arm64 netboot Image, sha256 84b9c190…> -initrd fw.cpio.gz -append 'console=ttyAMA0,115200 rdinit=/lab/start …' -netdev user,restrict=on,…,hostfwd=tcp:127.0.0.1:<port>-192.168.76.10:80`; full command line in `poc/emu/evidence/out-A_qemu_command.txt`): the unmodified vendor rootfs boots as an initramfs through vendor `/init` → procd → vendor services → Lighttpd 1.4.55 / `parentcgi` / `sysupgrade` / `dumpimage`. To run the upgrade scripts end-to-end, the harness supplied `/tmp/sysinfo/board_name` = `ap-cp01-c1` (matching `ipq806x_board_detect()` in `lib/ipq806x.sh:101-117` and the names accepted by `platform.sh:363`), kernel `mtd.ko` with `/proc/mtd` and `/sys/class/mtd/*/writesize` partition entries, and logging wrappers in front of `/sbin/mtd` and `/usr/sbin/ubiformat` (vendor binaries retained as `*.real` and still executed) plus console mirroring of `/sbin/sysupgrade` (whose stdout `parentcgi` redirects to `/dev/null`). The PoC was delivered through the real vendor HTTP interface:
![image](image/4_emulation.png)
* Session A (forged, CRC32 re-stamped, `reset=1`): `GET /` → 200 (index.html sha256 `4f6c9d07…` = firmware file); upload → 200 `{"result":"0","devip":"192.168.188.253"}` with no session; the vendor script stored 32,808,582 B (image + 54 B multipart trailer), printed `Performing system upgrade…`, `Flashed sbl1-/tz-/devcfg-/rpm-/ddr-/u-boot-/ubi-…`, `Upgrade completed`, `Rebooting system…`. The flash utilities received exactly the attacker's sections: `mtd -e /dev/mtd8 write - /dev/mtd8` (0:APPSBL) ← md5 `b77c2b12deb0c36da5dcb0cafbc35b7e` = modified u-boot padded to 2048 B; `ubiformat /dev/mtd10 -y -f /tmp/ubi-…bin` ← md5 `17e1d36bf3e3e45a6c5e82807f1ecc01` = backdoored rootfs image.
* Session B (`evil_badcrc.ubin`, stale CRC32 nodes): identical outcome — HTTP 200 `result:0` and the same attacker `u-boot` and rootfs md5 values handed to `mtd` and `ubiformat`; the FIT CRC32 values are not compared anywhere.
* Session C (vendor image, `reset=0`, the web UI default): `dumpimage -c` → `stat: No such file or directory` / `…/authenticate: No such file or directory` → accepted; `sysupgrade nand /tmp/upgrade_sw.bin` → `ubiformat /dev/mtd10 -y` → `sysupgrade successful` → reboot (no verification in this path either).

User-mode emulation (`qemu-aarch64` in a bubblewrap jail): the unmodified vendor `/usr/bin/dumpimage -c` run against vendor and forged images across sysfs/MTD interface states (`poc/emu/l2_dumpimage_check.sh`, log in `poc/emu/evidence/l2_dumpimage_check.log`):
![image](image/5_emulation.png)
* Both gates absent (unfused / un-provisioned chip): `stat: No such file or directory`, `…/qfprom0/authenticate: No such file or directory`, **exit code 0** for the vendor image, `evil_restamp.ubin` and `evil_badcrc.ubin` alike.
* `/sys/sec_upgrade/sec_auth` present (TrustZone driver): exit 0; the tool hands `<sw_id> <path>` records for u-boot, the kernel extracted from ubi, tz, sbl1, rpm, devcfg to the node — for the forged image exactly the same records (the attacker's u-boot included), also when no `kernel` MTD partition is reachable (`Error finding mtd part`, exit 0, the kernel dropped from the list). The rootfs is never submitted.
* QFPROM `authenticate` = `1` (the state the tool treats as "secure boot enabled"): after printing `Image with version information` the vendor tool crashes with SIGSEGV (exit 139) while searching its own extracted `sbl1` section for `SW_ID` (call at `0xecc8` into `0xe6f8`, fault at `0xe734`; last syscall inputs read are the sysfs value, `/proc/mtd`, `/dev/mtd9` and the vendor `sbl1` file) on both the vendor image and the forged ones. Statically this branch covers boot-chain sections and the kernel extracted from `ubi` only, never the rootfs.

| Static finding | Dynamic observation |
|---|---|
| Body stored unverified, sysupgrade launched (`parentcgi 0x40ec`) | HTTP 200 `result:0`; `/sbin/sysupgrade -n /tmp/upgrade_sw.bin` runs; 32,808,582 B stored |
| `platform_check_image` = structure + `dumpimage -c` (platform.sh:269-330) | warnings only, then `Performing system upgrade…` (check passed) |
| `dumpimage -c` returns 0 when gates are absent (0x10878/0xe3a0/0xe428) | user-mode exit 0 for vendor + both forged images; same in full-system emulation (session C shows the two `No such file` lines) |
| FIT CRC32 never compared | `evil_badcrc.ubin` (stale CRC32) accepted and flashed like `evil_restamp.ubin` |
| `dd … | mtd write`, `ubiformat -f` (platform.sh:97/182) | md5 of the data handed over = attacker's u-boot / rootfs image |

## References
- Firmware URL: https://download.level1.info/Project/Firmware/WAP-8131-V1-S-Build20221116092728-EN.zip
- Firmware ID: B02-03
- PoC scripts and reproduction notes: `poc/` (`poc/README.md`)
