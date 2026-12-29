# Dinstar DAG1000-4/8S — Application update package lacks cryptographic signature verification (web upload skips CRC-16 for type `0x20` and package-supplied installer runs as root; baseline `unzipapp` absent from package)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `Package02831314_1797823645.tar.gz` (package ver 02831314, product id 83, built 2026-12-14) |
| SHA-256 | `863313bfc8aa65ffbcd7b51f4c4477716a3516dad5c1dcf46b5760f9c3a8a6e8` |
| Vendor | Dinstar |
| Firmware ID | B08-18 |
| Report date | 2026-12-29 |

## CVE Submission Summary
The DAG1000-4/8S application update flow performs no cryptographic signature verification on package uploads or staged update containers. An authenticated administrator can supply a modified package whose own installer runs as root at boot, and full-system QEMU emulation confirmed that the unmodified vendor scripts install a forged boot script and execute it as `uid=0`.

- **Affected Product & Firmware**: Dinstar DAG1000-4/8S, `Package02831314_1797823645.tar.gz` (package ver `02831314`, product id `83`, SHA-256 `863313bfc8aa65ffbcd7b51f4c4477716a3516dad5c1dcf46b5760f9c3a8a6e8`).
- **Vulnerability Type & CWE**: Improper Verification of Cryptographic Signature (`CWE-347`); CVSS 3.1 `7.2` (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `http_upload_save` (`0x14f048`), `load_package_proc_stage1` (`0x1567bc`) / `load_package_proc_stage2` (`0x1568e0`), and boot-time `startapp.sh` / package `upgrade` installer.
- **Attack Vector & Preconditions**: Network access to the HTTPS web management interface with administrator privileges (`PR:H`), uploading a forged `PackageFile` (type `0x20`) to `/goform/HttpPackageUpload` and rebooting.
- **Confirmed Impact**: Persistent root code execution via replacement of `/flash/etc/rc.start` or application binaries, with full confidentiality, integrity, and availability impact.

## Summary
The DAG1000-4/8S application update package (`tar.gz` containing an XML manifest `package` and the
`dagpkgark.ldf` container with the main application, web UI and boot/upgrade scripts) carries no
cryptographic signature field, and the main application ELF (`firmware`) contains no asymmetric
signature verification primitive. In `http_upload_save` (`0x14f048`), upload type `0x20` (`PackageFile`)
skips even the LDF header/CRC-16 check, and `load_package_proc_stage2` checks only XML manifest
fields (`ver`/`rely`) before staging `/backup/apps/package.ldf`. At boot, `startapp.sh` unpacks
`package.ldf` via `/flash/apps/unzipapp` and executes the archive's own `/tmp/package/upgrade` script
as root, which copies `rc.start` directly to `/flash/etc/rc.start`. Full-system QEMU emulation of the
vendor userland confirmed that the unmodified `startapp.sh` and package `upgrade` scripts install a
4-line modification to `rc.start` that executes as `uid=0` on the next boot.

## Vulnerability Details
Package layout (all offsets verified on the firmware file): tar.gz → `package` (XML manifest) and
`dagpkgark.ldf` = 0x30-byte header + gzip(tar, 72 members). The header words are big-endian; +0x08 is
the type (0x20 package, 1 application, 7 web), +0x18 is a CRC-16/XMODEM (poly 0x1021, init 0) over the
stored gzip bytes. The values shipped in the package (`2af8`, `e529`, `37cf`) were reproduced. The
inner tar holds 72 members (71 manifest entries plus `package`), and `.dynsym` symbol addresses carry
the Thumb bit (for example, `0x14f049`).

**1. Web upload: no check at all for the package type** — main application `firmware` (inner name
`dagappark.ldf`, ARM ELF, sha256 `c7d1576c…b33b62`), `http_upload_save` @`0x14f048` (load_linux.c).
Upload type `0x20` (the `PackageFile` field of `/goform/HttpPackageUpload`, FirmwareUpload.htm:1088)
jumps directly to `0x14f4e6`, past the ldf header checks and past `load_calc_crc` @`0x14f4be`:

![image](image/1.png)

`load_package_proc_stage1` @`0x1567bc` then stores the upload as `/backup/apps/upgrade/package.tar.gz`
and `load_package_proc_stage2` @`0x1568e0` only compares the XML manifests (product id, `ver` and
`rely` seen in the IDA Hex-Rays pseudocode, alongside `oem`/`DMSMin` version-policy fields on two
attacker-controlled files) before extracting the named container with
`gunzip -c … | tar -xOf - %s > /backup/apps/package.ldf`.

**2. Boot-time activation runs the package's own installer as root** — package member `startapp.sh`
lines 602-634: at every boot, if `/backup/apps/package.ldf` exists it is handed to `upgrade()`:

![image](image/2.png)

`unzipapp` (a pre-installed baseline binary absent from the update package; emulation used a CRC-16
implementation derived from the main ELF's LDF header + CRC-16/XMODEM logic) unpacks the container; `gunzip_upgrade`
copies `/tmp/package/upgrade` **from the package** to `/tmp/upgrade`, and line 249 executes it as root.

**3. The installer copies every member into the firmware tree** — package member `upgrade`:

![image](image/3.png)

Only `firmware` and `web` are passed to `checkldf` (baseline tool; moreover, in `upgrade` lines
105 and 120–132 they are copied by `upgrade_gerneal` *before* `checkldf` runs, and the failure branch
only executes `echo` without aborting or returning); `rc.start`,
`startapp`, `imageupgrade.sh`, `profile`, `cli.lua`, kernel modules, `server.key` etc. are installed
with no check at all. `rc.start` becomes `/flash/etc/rc.start` (mode 755), i.e. the boot script.

**4. No signature primitive exists.** The ELF exports only MD5/CRC helpers for the update chain
(`load_get_file_md5`, `load_calc_crc`, `update_mkchecksum`…); `readelf -Ws` and `strings` contain no
`RSA_verify`, `RSA_public_decrypt`, `EVP_*Verify*`, `ECDSA_verify`, `d2i_PUBKEY` or
`PEM_read_bio*PUBKEY` at all — the only OpenSSL asymmetric imports are TLS/certificate accessors. Remaining "checks" are unauthenticated:
the slave-board path `update_write_file_2flash` @`0x3e10e8` → `load_check_all_package_file_md5`
@`0x15580c` tests three names only and treats "file missing" (return 6 from
`load_file_upgrade_md5_check` @`0x155190`, `cmp r3,#3; bhi`) as a pass; `imageupgrade.sh:539-585`
executes the `upgrade.sh` embedded in an `update.bin` as root after comparing it with the MD5 stored
in the same attacker-controlled 512-byte header; `upgrade_uboot_proc` @`0x17d014` flashes a
bootloader to `/dev/mtd0` with no check. The package also ships a 3072-bit RSA private key
(`server.key`, Web TLS) and all 71 manifest MD5 values differ from the shipped files.

## Proof of Concept
`poc/mkpoc.py <vendor tar.gz> <out>` rebuilds the package from the genuine one; exactly one member
changes: four lines are inserted after `#!/bin/sh` of `rc.start` (a marker written to
`/backup/apps/poc_marker.txt`). The other 71 members — including the installer `upgrade`, `startapp`,
`firmware` and `web` — stay byte-identical, the manifest is untouched and only the header length and
CRC-16 words are re-stamped, exactly as the vendor tool does.

| File | Vendor | Forged |
|---|---|---|
| outer tar.gz (sha256) | `863313bf…a6e8` (5,454,029 B) | `b5449d5a…cd70` (5,459,936 B) |
| `dagpkgark.ldf` (sha256 / CRC-16) | `14071937…bd273` / `0x2af8` | `d5eefb08…1d69` / `0xf537` |
| `rc.start` (sha256) | `b865c15d…1c1d` | `e0a75548…eaab` |

Steps on a target device: upload the forged `.tar.gz` as `PackageFile` to
`/goform/HttpPackageUpload` with the admin session `csrfToken`, wait for `upgrade_succ` on
`/UpgradeStatus.htm`, and reboot. Note that `poc/mkpoc.py` keeps the vendor XML manifest `ver`
`02831314`; if `load_package_proc_stage2` requires a strictly higher `<ver>` than the running
version, `<ver>` in the outer `package` XML should also be incremented.

## Impact
Provided the out-of-package baseline `/flash/apps/unzipapp` enforces only the LDF header and
CRC-16/XMODEM format seen in the shipped `firmware` ELF (no signature field exists anywhere in
`Package02831314_1797823645.tar.gz` or `dagpkgark.ldf`), an authenticated web administrator (`PR:H`,
`7.2` `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) — or an attacker logging into a unit that still
retains the documented default `admin`/`admin` administrator credentials — can install a modified
boot script (`/flash/etc/rc.start`) or application binary for persistent root execution (`C:H/I:H/A:H`).

## Suggested Remediation
1. Sign every update container (e.g. ECDSA/RSA-PSS over a SHA-256 digest of the payload, detached or
   in the ldf header) and verify it in the application with a vendor public key stored in the device
   before staging, and again in `unzipapp`/`checkldf` before installation; reject on failure.
2. Do not execute installer scripts taken from the package (`/tmp/package/upgrade`,
   `update.bin` embedded `upgrade.sh`); ship the installer with the base system and have it verify
   every member, not only `firmware`/`web`, and never treat "file missing" as a pass.
3. Replace the CRC-16 "verification" with the signature check and protect against downgrade by
   enforcing a monotonic version counter; stop distributing the shared TLS private key.

## Emulation Verification
Full-system QEMU verification (QEMU 10.2.1, `qemu-system-arm -M virt,highmem=off -cpu max -m 768M
-smp 2 -accel tcg`, Debian kernel 6.1.0-50-armmp, vendor rootfs rebuilt from the package using the
procedure in `emulation_evidence/README_run.md`). The guest used three ext4 virtio-blk disks for
`/flash`, `/backup`, and `/userfs` so state persists across real guest reboots, with
`reboot -f` performing a full reboot (no `-no-reboot`). Because the pre-installed baseline tools
`/flash/apps/unzipapp` and `/flash/apps/checkldf` are not included in the update package, stand-ins
implementing the LDF header product-word and CRC-16/XMODEM checks from the main ELF were supplied
(`poc/unzipapp.c`). Exact command lines, init scripts, drivers, and logs are in `poc/emu/`.

```sh
vm.py start _work/lab tools _work/run3      # initramfs from the vendor tree, boots to the vendor app
# guest, boot #1: webs: Listening for HTTPS requests at port 443.  (LAB_READY uptime=74.00)
push_and_stage.py … poc.tar.gz              # stages package and extracts package.ldf
vm.py ctl _work/run3 "sync; reboot -f"      # boot #2 = vendor upgrade, device reboots itself -> boot #3
```

* Boot #1: the unmodified vendor application started through the vendor boot scripts
  (`startapp.sh` → `unzipapp` → `/tmp/app`); HTTPS `GET /Login.htm` returned 200 with a CSRF token
  (`poc/emu/http.log`).
* Package staging: the forged package was written to `/backup/apps/upgrade/package.tar.gz` and
  extracted into `/backup/apps/package.ldf` using the vendor's own `gunzip -c … | tar -xOf -`
  command. In-guest hashes matched the forged artifacts (`b5449d5a…cd70`, `d5eefb08…1d69`), while
  `rc.start` still matched the vendor original (`b865c15d…1c1d`) before reboot.
* Boot #2 (`reboot -f`): vendor `startapp.sh` took the "old upgrade mode" branch, the container
  passed the CRC-16 gate with the re-stamped value `0xf537`, the package's `upgrade` installer
  installed all members, and the device rebooted itself:

![image](image/4_emulation.png)

* Boot #3: the active boot script was the modified file (`sha256 e0a7554864aa2429`), the injected
  code had executed as `uid=0`, and the vendor application ran normally afterwards:

![image](image/5_emulation.png)

| Behavior | Dynamic result |
|---|---|
| Shipped `startapp.sh` / `upgrade` scripts install package members without a signature check | Confirmed: the unpacked container's forged `rc.start` was installed to `/flash/etc/rc.start` |
| Boot-time LDF container handling with CRC-16 gate | Container accepted with re-stamped CRC-16 `0xf537` by the `unzipapp` stand-in (`poc/unzipapp.c`) |
| Package-supplied installer executes as root | Confirmed (`upgrade_gerneal: upgrade rc.start`, `uid=0`) |
| Forged boot script persists and executes on next boot | Confirmed (`sha256 e0a7554864aa2429`, marker written as root, vendor daemon running normally) |

## References
- Firmware URL: https://www.dinstar.com/uploads/DAG/RK/0x831314/Package02831314_1797823645.tar.gz
- Firmware ID: B08-18
- Evidence: `poc/` (package builder, `unzipapp` stand-in source, `poc/emu/` logs and scripts), `emulation_evidence/` (boot logs and runtime evidence)
