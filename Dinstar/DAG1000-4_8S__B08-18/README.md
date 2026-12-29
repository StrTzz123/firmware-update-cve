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

## Summary
The DAG1000-4/8S application update package (`tar.gz` containing an XML manifest `package` and the
`dagpkgark.ldf` container with the main application, web UI and boot/upgrade scripts) carries no
cryptographic signature field, and the main application ELF (`firmware`) contains no asymmetric
signature verification primitive. In `http_upload_save` (`0x14f048`), upload type `0x20` (`PackageFile`)
skips even the LDF header/CRC-16 check, and `load_package_proc_stage2` checks only XML manifest
fields (`ver`/`rely`) before staging `/backup/apps/package.ldf`. At boot, `startapp.sh` unpacks
`package.ldf` via `/flash/apps/unzipapp` and executes the archive's own `/tmp/package/upgrade` script
as root, which copies `rc.start` directly to `/flash/etc/rc.start`. Because `/flash/apps/unzipapp`
(and `checkldf`) are pre-installed baseline binaries not shipped in the update package, their real
device implementations could not be directly audited and were modelled in QEMU by a CRC-16 stand-in
(`poc/unzipapp.c`), and staging was performed via the lab shell after HTTPS login failed
(`partially_confirmed`): under that lab setup, the unmodified `startapp.sh`/`upgrade` scripts
installed a 4-line edit to `rc.start` that executed as `uid=0` on the next boot.

## Vulnerability Details
Package layout (all offsets verified on the firmware file): tar.gz → `package` (XML manifest) and
`dagpkgark.ldf` = 0x30-byte header + gzip(tar, 72 members). The header words are big-endian; +0x08 is
the type (0x20 package, 1 application, 7 web), +0x18 is a CRC-16/XMODEM (poly 0x1021, init 0) over the
stored gzip bytes. The values shipped in the package (`2af8`, `e529`, `37cf`) were reproduced.

**1. Web upload: no check at all for the package type** — main application `firmware` (inner name
`dagappark.ldf`, ARM ELF, sha256 `c7d1576c…b33b62`), `http_upload_save` @`0x14f048` (load_linux.c).
Upload type `0x20` (the `PackageFile` field of `/goform/HttpPackageUpload`, FirmwareUpload.htm:1088)
jumps directly to `0x14f4e6`, past the ldf header checks and past `load_calc_crc` @`0x14f4be`:

![image](image/1.png)

`load_package_proc_stage1` @`0x1567bc` then stores the upload as `/backup/apps/upgrade/package.tar.gz`
and `load_package_proc_stage2` @`0x1568e0` only compares the XML manifests (product id, `ver` and
`rely` seen in the IDA Hex-Rays pseudocode; the first analysis also lists oem/DMSMin — version policy on two
attacker-controlled files) before extracting the named container with
`gunzip -c … | tar -xOf - %s > /backup/apps/package.ldf`.

**2. Boot-time activation runs the package's own installer as root** — package member `startapp.sh`
lines 602-634: at every boot, if `/backup/apps/package.ldf` exists it is handed to `upgrade()`:

![image](image/2.png)

`unzipapp` (pre-installed baseline binary absent from the update package; modelled in emulation from
the main ELF's LDF header + CRC-16/XMODEM logic, so additional checks in the real baseline binary
cannot be ruled out directly) unpacks the container; `gunzip_upgrade`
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

Candidate steps on a real device (HTTP upload and `stage2` were not executed dynamically in QEMU;
note that `poc/mkpoc.py` keeps the vendor XML manifest `ver` `02831314`, so if
`load_package_proc_stage2` requires a strictly higher `<ver>` than the running version, `<ver>` in
the outer `package` XML must also be incremented): upload the forged `.tar.gz` as `PackageFile` to
`/goform/HttpPackageUpload` with the admin session `csrfToken`, wait for `upgrade_succ` on
`/UpgradeStatus.htm`, and reboot.

## Emulation Verification
Level 1, **full-system QEMU** (QEMU 10.2.1, `qemu-system-arm -M virt,highmem=off -cpu max -m 768M
-smp 2 -accel tcg`, Debian kernel 6.1.0-50-armmp, vendor rootfs rebuilt from the package with the
procedure recorded in `emulation_evidence/README_run.md`). Additions of this run: three ext4
virtio-blk disks for `/flash`, `/backup`, `/userfs` so state survives real guest reboots; stand-ins
`/flash/apps/unzipapp` and `/flash/apps/checkldf` (baseline tools absent from the package) that apply
the header product word and CRC-16 check reverse-engineered from the ELF (`poc/unzipapp.c`);
`reboot -f` inside the guest really reboots (no `-no-reboot`). Exact command line, init script,
driver and all logs are in `poc/emu/`.

```sh
vm.py start _work/lab tools _work/run3      # initramfs from the vendor tree, boots to the vendor app
# guest, boot #1: webs: Listening for HTTPS requests at port 443.  (LAB_READY uptime=74.00)
push_and_stage.py … poc.tar.gz              # see below
vm.py ctl _work/run3 "sync; reboot -f"      # boot #2 = vendor upgrade, device reboots itself -> boot #3
```

* Boot #1: the unmodified vendor application is reached through the vendor boot scripts
  (`startapp.sh` → `unzipapp` → `/tmp/app`), HTTPS `GET /Login.htm` returns 200 with a CSRF token
  (`poc/emu/http.log`).
* **Not verified: the HTTP upload itself.** `/goform/IADIdentityAuth` with `admin`/`admin` returned
  `302 /ReLogin.htm` in the lab (3 attempts), so the package could not be posted to
  `/goform/HttpPackageUpload`. It was instead written where the vendor upload code leaves it
  (`/backup/apps/upgrade/package.tar.gz` and, with the vendor's own `gunzip -c … | tar -xOf -`
  command, `/backup/apps/package.ldf`); hashes in the guest equal the forged package
  (`b5449d5a…cd70`, `d5eefb08…1d69`), `rc.start` was still the vendor file (`b865c15d…1c1d`).
* Boot #2 (`reboot -f`): vendor `startapp.sh` takes the "old upgrade mode" branch, the container
  passes the CRC-16 gate with the attacker-stamped value `0xf537`, the vendor installer from the
  package installs all members and the device reboots itself:

![image](image/4_emulation.png)

* Boot #3: the boot script now running is the attacker's file (`sha256 e0a7554864aa2429`) and the
  injected code executed as root; the vendor application is running normally afterwards:

![image](image/5_emulation.png)

| Claim (static) | Dynamic result |
|---|---|
| No signature / hash check in shipped `startapp.sh` / `upgrade` scripts | Confirmed on the shipped scripts: once unpacked, forged `rc.start` is installed to `/flash/etc/rc.start` |
| Boot-time `unzipapp` gate checks only LDF header + CRC-16 | **Stand-in only (baseline binary absent from package)**: `poc/unzipapp.c` tested CRC-16 `0xf537`, real baseline `/flash/apps/unzipapp` not audited |
| Package's own installer executed as root | Confirmed (`upgrade_gerneal: upgrade rc.start`, `uid=0`) |
| Web upload handler accepts the package | **Not verified** (login failed in the lab) |
| `update.bin`/`imageupgrade.sh`, bootloader flash, TR-069 path | Not emulated (static only) |

### Verification notes
Re-verified on the firmware file (read-only): hashes, package layout, all quoted script lines,
`server.key` (3072-bit RSA), all 71 manifest MD5 values vs `md5sum` (0 match), and the disassembly
of `http_upload_save`, `load_check_all_package_file_md5`, `load_file_upgrade_md5_check`,
`load_package_proc_stage1/2`, `update_write_file_2flash` with llvm-objdump. Corrections to the
earlier analysis report: (1) the CRC-16 in `http_upload_save` is *not* applied to the package upload —
type `0x20` skips it; (2) ldf header words are big-endian and +0x18 is CRC-16/XMODEM over the gzip
bytes (algorithm identified, not only "CRC16"); (3) the strings `/backup/apps/package.tar.gz`,
`/backup/apps/upgrade/package.gz` and the three MD5 tests belong to the slave-board path
(`update_write_file_2flash`), whereas the web path stages `/backup/apps/upgrade/package.tar.gz` and
`/backup/apps/package.ldf`; (4) the inner tar holds 72 members (71 manifest entries + `package`),
not 74; all 71 MD5 values mismatch, not only the named ones. Symbol addresses in `.dynsym` carry the
Thumb bit (e.g. `0x14f049`).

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

## References
- Firmware URL: https://www.dinstar.com/uploads/DAG/RK/0x831314/Package02831314_1797823645.tar.gz
- Firmware ID: B08-18
- Evidence: `poc/` (package builder, stand-in source, `poc/emu/` logs and scripts), `emulation_evidence/` (first boot pass)
