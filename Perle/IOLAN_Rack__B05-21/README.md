# Perle IOLAN Rack (ARM) v5.0.G4 — Firmware update images are never authenticated: the vendor image check accepts forged kernel/rootfs (unkeyed MD5 only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (administrator installing an attacker-supplied image via the web UI, SD card or CLI); 7.5 `AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` if the DHCP/TFTP download path is active (see Impact) |
| Affected firmware | `iolan_rack_arm_v5.0g4.bin` (IOLAN V 5.0.G4, U-Boot FIT, timestamp 2020-01-22 16:09:09 UTC) |
| SHA-256 | `af643a19b58f02a8adb8d44c26c9f0000bc696448ffd64e84defaf6604438769` (41,330,688 bytes) |
| Vendor | Perle |
| Firmware ID | B05-21 |
| Report date | 2026-12-29 |

## Summary

The Perle IOLAN Rack update file is a U-Boot FIT image (`fit.itb`: kernel + DTB + SquashFS rootfs) that is
installed as the boot image of the device. Neither the image nor any part of the update chain carries or checks a
digital signature: the FIT has no `signature` node, the only "hash" is a plain **MD5 stored inside the image
itself**, and the only image check in the web application — `checkCodeImage()` in `/lib/libglobals.so`, called
once, from the SD-card restore handler — only parses the FIT structure, re-computes that unkeyed MD5 and compares
two description fields with the running firmware. No update component imports any cryptographic primitive.
Anyone who can deliver a file to one of the update entry points (web UI or SD-card restore with admin
credentials; device-side TFTP/SFTP/FTP download configured or DHCP-provided) therefore installs arbitrary kernel
and rootfs code. In QEMU, an image forged with a few lines of Python — rootfs rebuilt with an added init script,
MD5 re-stamped — is accepted by the unmodified vendor `checkCodeImage()` and, when booted, runs the injected
script as root; even an image whose kernel and rootfs are replaced by 64 KiB of random bytes is accepted for
exactly the same board ids as the genuine image.

## Vulnerability Details

**Image format.** `python3 -I poc/fit_tool.py list iolan_rack_arm_v5.0g4.bin` (output in `poc/unpack.sh` →
`fit_list.txt`) shows `/images/{kernel@1,fdt@1,ramdisk@1}`, each with `hash@1 { algo = "md5"; value = <16 B> }`,
and `/configurations/conf@1`. The FDT strings block (116 bytes at file offset 0x276a60c) contains only
`description, #address-cells, data, type, arch, os, compression, load, entry, algo, default, kernel, fdt,
ramdisk, value, timestamp` — no `signature`, `key` or `hashed-nodes` property exists. The stored MD5 values equal
the MD5 of the sub-images, i.e. they are a self-consistency value that anyone repacking the image recomputes.

**The only gate: `checkCodeImage()` (libglobals.so, sha256 `9311250c…064a7dcb`).** `manage.cgi` calls it from
exactly one place (0x1a68e, inside function 0x1a648 — the SD-card restore handler reached through
`Query.sdCard_Restore` = `rs_firmware`). It returns `NULL` when the image is accepted, otherwise an error text.

![image](image/2.png)

`fitFileCheck()` (0x544ad) maps the file and calls `fitImageCheck()` (0x54379), whose helper at 0x54192 does the
whole "verification": `fdt_check_header()`, totalsize == file size, required nodes (`/images/<kernel|fdt|
ramdisk>@1` with `description`, `timestamp`, `hash@1/value`), then for every sub-image **MD5(data)** compared
with the `value` stored next to it (0x542de–0x5430c). Afterwards `fitImageCheck()` splits the `description`
string (`IOLAN V/5.0.G4/0xc/0x0/<62 hex digits>/`) and checks that field 3 (`0xc`) and field 4 (`0x0`) equal
two values of the *running* firmware's release info and that the board id (`hwBuildID`, U-Boot variable read
from perleinit's shared memory) is a set bit of the hex mask (0x543c4–0x54496). That is a hardware-compatibility
filter, not an authenticity check; nothing in it depends on a secret or a vendor key.

![image](image/1.png)

**Installation.** After `checkCodeImage()` returns `NULL`, manage.cgi (SD-card restore handler for
`Query.re_firm`, function 0x1a648) replaces the boot image: `remove("/media/mmcblk0p2/fit.itb")` and
`rename("…/fit.itb.new", "…/fit.itb")`, then `sync()`. U-Boot then boots whatever was copied there.

![image](image/3.png)

**No cryptographic code anywhere in the chain.** Dynamic-symbol imports of `manage.cgi`, `perleinit`,
`diags` and `libglobals.so` contain **zero** functions of `libcrypto.so.1.0.0` / `libssl.so.1.0.0`; the only
FDT imports of `libglobals.so` are `fdt_check_header`, `fdt_getprop`, `fdt_path_offset`. `perleinit` (CLI
download and DHCP handling) imports `reinfo`, `getCompatibilityByte`, `isRunningImageCompatible` but neither
`checkCodeImage` nor `fitFileCheck`; `diags` imports only `fitFileCheck`; `/usr/bin/mmc_copy.sh` copies
`MLO`, `u-boot.img`, `fit.itb` with plain `cp` and even executes a `prodmode_script.sh` fetched by TFTP as root.

**Unauthenticated network entry (static evidence).** `/etc/udhcpc.script` stores `siaddr`, `boot_file`,
`tftp` and `bootfile` from every DHCP reply. perleinit's `performDownload()` (around 0x210f0–0x2119e) opens
`/etc/bootfile` and TFTP-gets the DHCP-named bootfile (`"DHCP Bootfile"`, `-g`, call at 0x2112e through the
download wrapper 0x203ec → `nettxfr`), and, when config byte 0x6f == 2, TFTP-gets `"Firmware Image (via DHCP)"`
(0x21184). `bootFileRtn` classifies the file as `SW_FILE` (software) or `CONFIG_FILE`. No verification
function is called on this path.

## Proof of Concept

The PoC scripts (`fit_tool.py`, `forge.sh`, `unpack.sh`, `chkimg/`, `run_usermode.sh`, `run_fullsystem.sh`, `emu/`)
only use Python's standard library, `squashfs-tools`, `clang`/`ld.lld` and QEMU; `poc/dis.py` and `poc/emu/make_shots.py`
(listings and screenshots) additionally need `pyelftools`, `llvm-objdump` and `tools/shot/shot.py`.

1. Unpack: `bash poc/unpack.sh iolan_rack_arm_v5.0g4.bin <work>` (FIT parsed by `poc/fit_tool.py`, rootfs
   extracted).
2. Forge: `bash poc/forge.sh iolan_rack_arm_v5.0g4.bin <work>/forge`
   * `forged.itb` — vendor rootfs SquashFS rebuilt with `poc/payload/` added (`/etc/init.d/S99b05_21_poc`,
     run as root by the vendor `rcS` at every boot, plus a file in the web root), `ramdisk@1` MD5 re-stamped.
     SHA-256 of the forged image used for the captures below: `e443c52d2cc6be2301315586f662ae91e8346bfde5b15c74c4a381ec1f3edf71`.
   * `forged_stale_md5.itb` — same rootfs, original MD5 values left in place (shows what the check really is).
   * `forged_blobs.itb` — `kernel@1` and `ramdisk@1` replaced by 64 KiB of random bytes, MD5 re-stamped.
   No key or vendor tool is involved: `poc/fit_tool.py repack` re-emits the device tree with new `data`
   properties and `value = MD5(data)`.
3. Run the vendor check: `bash poc/run_usermode.sh <work>/rootfs <work>/harness iolan_rack_arm_v5.0g4.bin
   <work>/forge` (Level 2), `bash poc/run_fullsystem.sh <work> iolan_rack_arm_v5.0g4.bin` (Level 1).
4. On a device the forged `fit.itb` is fed to an update entry point — SD card `firmware` file + restore
   (passes `checkCodeImage()` and replaces `/media/mmcblk0p2/fit.itb`), the device-side TFTP/SFTP/FTP download or
   the DHCP-provided bootfile (no check at all is imported there).

## Emulation Verification

**Level 2 — qemu-arm user mode (vendor `libglobals.so` unmodified, vendor rootfs as sysroot).**
`poc/chkimg/chkimg.c` is a freestanding ARM program linked against the vendor `/lib/libglobals.so` and
`libc.so.6`; it calls `checkCodeImage(path, 1)` exactly as manage.cgi does. The only thing the lab supplies is
*device* state that perleinit normally publishes in SysV shared memory: `reinfo()` (release info of the running
firmware — here the vendor 5.0.G4 itself) and `getBoardID()` (`hwBuildID`), both by symbol interposition;
nothing derived from the image under test comes from the lab.

```sh
qemu-arm -L <rootfs> ./chkimg board 42 vendor_firmware.bin forged.itb forged_stale_md5.itb forged_blobs.itb
qemu-arm -L <rootfs> ./chkimg sweep forged_blobs.itb        # checkCodeImage() for hwBuildID 0..255
```

![image](image/4.png)

* `forged.itb` (rootfs with added boot script): `checkCodeImage = NULL` — **accepted**.
* `forged_blobs.itb` (kernel and rootfs are random bytes): accepted for hwBuildID {42, 43, 59, 114, 115, 241},
  the identical set as the genuine vendor image — the check never looks at what the image contains.
* `forged_stale_md5.itb`: `"The firmware image is invalid."` (`fitFileCheck = -133`) — the check is a live
  **unkeyed MD5**, rejected only because the MD5 was not re-stamped.
* Control: board id 7 (outside the mask) → `"The firmware image is incompatible with this product."`; without
  device state (`check` mode: vendor `getBoardID()`, no shared memory) the vendor image itself is rejected.
* The stubbed release-info values were not chosen to be permissive: `poc/chkimg/probe_relinfo.c` sweeps them
  over {0, 5, 12} × {0, 12, 255} and only `(0x0c, 0)` — the values of the vendor image's own description fields
  3 and 4 — is accepted; every other pair rejects even the genuine image, so a device running this firmware
  must report exactly those values (`emulation_evidence/glm_pass/usermode/relinfo_sweep.txt`).

**Level 1 — full-system QEMU (qemu-system-arm 10.2.1, `-M virt`, TCG, vendor userland).**
`poc/emu/run_vm.py` packs the SquashFS rootfs extracted from `forged.itb` into an initramfs and boots it with
the vendor `/sbin/init` and the vendor `inittab` (only the respawning `perleinit`, which needs the board's
hardware, is omitted; Debian armmp kernel as substitute for the board-specific vendor 4.4.32 kernel, which has
no QEMU model). An observer starts the unmodified vendor `mini_httpd` and runs `chkimg` inside the guest; the
host then requests `http://127.0.0.1:<port>/b05_21_poc.txt` through the slirp port forward.

![image](image/5.png)

* Booted forged image: `B05-21 PoC payload ran as uid=0` (init script executed by vendor `rcS`), vendor
  `mini_httpd/1.23` answers `200 Ok` with the injected file (control boot of the unmodified vendor rootfs: files
  absent, `404 Not Found`).
* Inside the booted firmware — and again inside the **unmodified vendor rootfs** (control boot) — the vendor
  `checkCodeImage()` returns `NULL` for `forged.itb`.
Both boots ended with a guest `poweroff` (QEMU exit code 0, 54 s and 53 s after start).

**Not verified in emulation:** the HTTP upload itself (`manage.cgi` needs perleinit's shared memory, it dies
without it), the write to `/media/mmcblk0p2`, U-Boot and the vendor kernel (not emulated), and the DHCP/TFTP
download path (perleinit cannot run on `virt`) — those rest on the static evidence above. Raw logs:
`emulation_evidence/glm_pass/`; the earlier boot survey of the vendor rootfs is in `emulation_evidence/README_run.md`.

## Verification notes

Re-verified against the real file (read-only) and corrected against the original analysis report:

* **Correction — the installer does re-compute MD5.** The report states "the installer does not even recompute
  the MD5". Wrong: helper 0x54192 computes `RSA_MD5{Init,Update,Final}` over every sub-image and `memcmp`s it
  with `hash@1/value` (0x542de–0x5430c); an image with a stale MD5 is rejected in QEMU. It is still not a
  security control (unkeyed, stored in the image), so the verdict NO_VERIFY is unchanged.
* **Correction — perleinit links libcrypto.** `usr/bin/perleinit` has `DT_NEEDED libssl.so.1.0.0,
  libcrypto.so.1.0.0` (pulled in by `libsslperle.so`). It imports **no** libcrypto/libssl symbol, so the
  conclusion "no cryptographic verification" holds for all four binaries.
* Root description is `IOLAN V/5.0.G4/0xc/0x0/<mask>/`, not `AN V/5.0.G4/…`. The error strings live at
  0x6a0ff / 0x6a11f / 0x6a155 (report: "0x68619 area"); `'Firmware Image (via DHCP)'` is at file offset
  0x1c9e2 (VA 0x2c9e2), not 0x1ca0c. Most other string offsets in the report are file offsets (+0x10000 = VA).
* Confirmed: `checkCodeImage` 0x3cb61 (164 B), `fitFileCheck` 0x544ad, `fitImageCheck` 0x54379,
  `isRunningImageCompatible` 0x54525, `getCompatibilityByte` 0x39bfd, `reinfo` 0x42f49 are exported symbols
  (dynamic table present; no `.symtab`); manage.cgi has exactly one `checkCodeImage` call site (0x1a68e) and
  the `remove`/`rename` sequence at 0x1a6a0/0x1a6aa; `mmc_copy.sh` and `/etc/udhcpc.script` as quoted.
* New: `checkCodeImage()` returns `char *` (NULL = accepted), its compatibility test is a 256-bit mask built
  from description field 5 tested against `hwBuildID`; the six ids of this image are 42, 43, 59, 114, 115, 241.

## Impact

An attacker who gets a forged image installed has full control of the device at the next boot: kernel and
rootfs are attacker-chosen, code runs as root before any login (persistent backdoor, credential capture,
pivot into the serial/network segments the IOLAN connects). All credentials and configuration stored on the
device (`/product`, `/etc`) are readable, and firmware downgrade to a release with known vulnerabilities is
possible because no version is compared.

Preconditions depend on the entry point: web upload, SD-card restore and CLI download need an administrator
(who may legitimately install a firmware obtained from an untrusted source — exactly what a signature should
prevent). The device-side TFTP fetch uses a configurable server, and perleinit also downloads the bootfile
advertised by a DHCP reply; an attacker on the same broadcast domain answering the DHCP request (AV:A/AC:H,
race against the legitimate server, at boot or lease renewal) could therefore deliver an image without
credentials — this path is shown statically only, its default configuration (`NT type == DHCP`, config byte
0x6f) was not established.

## Suggested Remediation

1. Sign `fit.itb` with an asymmetric key whose public part is verified by U-Boot (`CONFIG_FIT_SIGNATURE`,
   key in the boot loader / ROM) **and** by the user-space installers before `rename()`; reject unsigned or
   badly signed images on every path (web, SD, CLI, DHCP/TFTP, diags, `mmc_copy.sh`).
2. Replace the per-image MD5 with a keyed or signed digest and bind the description (product/version/mask)
   into the signed data; add an anti-downgrade counter.
3. Disable the DHCP bootfile/firmware download by default and remove the root execution of
   `prodmode_script.sh` fetched over TFTP.

## References

- Firmware URL: https://download.perle.com/Patches/Iolan_firmware/ARM/iolan_rack_arm_v5.0g4.bin
- Firmware ID: B05-21
- U-Boot FIT image documentation (`doc/uImage.FIT/` in the U-Boot source), `mkimage -F` signature format
