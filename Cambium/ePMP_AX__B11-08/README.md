# Cambium ePMP AX — U-Boot web-failsafe recovery mode flashes unauthenticated, unsigned firmware packages and runs the uploaded boot script

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (adjacent: link-local 169.254.1.1; AC:H: device must be in recovery mode) |
| Affected firmware | `ePMP-AX-v5.6.0.img` (ePMP AX 5.6.0, OpenWrt Chaos Calmer 15.05.1 base, Qualcomm IPQ807x) |
| SHA-256 | `febba4bea3824b3ac93fb946229259fe8a7d3e3cfbf421fad435f94e7a6bb27e` |
| Vendor | Cambium Networks |
| Firmware ID | B11-08 |
| Report date | 2026-12-28 |

## Summary

The ePMP AX bootloader (`openwrt-ipq807x-u-boot.mbn`, U-Boot 2016.01g48a971e) has a `httprecovery` command
("start web server for firmware recovery"). In this web-failsafe mode the device takes the link-local address 169.254.1.1
and serves an HTTP upload form that asks for **no credential**. An uploaded FIT image is checked only by
`cambium_simage_check()`: FIT header/format, a keyless **CRC-32 of the `manifest` sub-image**, and a board compatibility
test (`machid` listed after `Supported SKU=` in that manifest). No signature is verified, although the Linux updater
(`sw-upgrader`) verifies a DSA-1024 signed manifest for the same package. On success the bootloader runs
`setenv imgaddr 0x44000000&&source $imgaddr:script`, executing the `script` sub-image of the uploaded image with full
bootloader privileges; the stock script (`flash.scr`) is itself not covered by any signature. An attacker on the same
Ethernet segment as a device in recovery mode (reset GPIO, repeated failed boots, failed upgrade, Linux failing to
start) can therefore flash arbitrary firmware, bootloader or environment content and keep persistent control.

## Vulnerability Details

### 1. Package layout: what is signed and what is not

`ePMP-AX-v5.6.0.img` is a U-Boot FIT image (magic `d00dfeed`, version 17, 98 `/images/*` nodes). Every hash sub-node
uses `algo = "crc32"`; there is no `signature` node. Authenticity rests on four DSA-1024/SHA-256 signatures that the
Linux updater checks against `/etc/ssl/public/dsa_pub.pem` (`manifest_dgst` over `manifest.mf`, `preupdate_dgst`,
`postupdate_dgst`, `firmware_dgst` over the 34.7 MB UBI rootfs). Re-verified with `poc/fit_tool.py` (stdlib FDT parser
+ `openssl dgst`):

![image](image/3.png)

The manifest lists 91 `;<file>=<sha256>` digests and all 91 payload nodes match — but the node `script` (description
`flash.scr`, 82,565 bytes at file offset `0xb0`) and the node `version` are covered by **no** signature. `flash.scr` is
the most privileged object of the upgrade: its 1994 lines `imxtract` every sub-image and write it to flash (e.g.
`sf erase 0x00000000 +0x00050000` / `sf write $fileaddr 0x00000000 0x000341b4` for SBL1 at lines 34 and 36; 86
`sf erase`, 86 `sf write`, 4 `nand erase` and 4 `nand write` commands in total) and end with `setenv bootcount n; saveenv`. Its only gates are device properties
(`soc_hw_version` whitelist, lines 9-18; `machid` whitelist, lines 19-24).

### 2. Recovery mode: what the bootloader verifies

The boot logic runs `httprecovery` from three sites: `reset_button_state` non-zero (`0x4a90cad0`), "Board upgrade
failed" when the boot-attempt counter exceeds 6 (`0x4a90cb34`), and "Couldn't run Linux" (`0x4a90cb7c`). The HTTP
server (`httpd()`, `0x4a95c268`) first executes `setenv("ipaddr","169.254.1.1")`. Its embedded page ("Firmware update",
`<input type="file" accept=".bin,.img,.tar.gz" name="firmware">`) has no password, token or cookie field; its JavaScript
reads *"you can upload whatever you want, so be sure that you choose proper firmware image for your device"*. When the
upload completes, `httpd()` calls `cambium_simage_check()` (`0x4a95c424`), which is the entire verification:

![image](image/1.png)

* `fdt_check_header` must return 2 and `fit_check_format` non-zero (lines 1-17).
* The `manifest` sub-image is passed to `fit_image_check_hashes` — a CRC-32 comparison and nothing else (red box, lines 18-31).
* `cambium_sku_check`: `getenv("machid") & 0xffff` must occur as a decimal number after `Supported SKU=` in the manifest (red box, lines 41-56) — a compatibility test on attacker-supplied text, not authentication.

Nothing on this path reads `manifest_dgst`, `firmware_dgst` or a public key. The Qualcomm `secure_authenticate` command
exists in the binary but is referenced by neither `flash.scr` nor the recovery code.

### 3. Hand-off: the uploaded script is executed

A return value of 0 makes `httpd()` print "###!! Data ready for upgrade" and call `run_script_subimage()`
(`0x4a95d750`), which formats `setenv imgaddr 0x%lX&&source $imgaddr:script` with the upload buffer address `0x44000000`
and hands it to `run_command()`:

![image](image/2.png)

`source $imgaddr:script` applies the standard FIT check of the `script` sub-image (again only `crc32`, recomputable without any secret) and then runs the script in the hush shell with bootloader rights.

### 4. Secondary path: LuCI "Backup / Flash Firmware" (`sysupgrade`)

`usr/lib/lua/luci/controller/admin/system.lua:22` registers `admin/system/flashops`; line 213 runs
`/sbin/sysupgrade %s %q`. `platform_check_image()` (`lib/upgrade/platform.sh:376-444`) only requires a valid FIT with
a mandatory section (`ubi`, `hlos fs` or `hlos`), warns about optional sections and extracts them with `dumpimage`;
`signature`, `dgst`, `sw-upgrader` and `openssl` occur 0 times in `platform.sh`, `/sbin/sysupgrade` and `common.sh`.
This path needs an authenticated `installer`/`admin` session (`index.lua:153,159`), so it bypasses the DSA chain but is
not reachable without credentials.

## Proof of Concept

Scripts are in `poc/` (usage in `poc/README.md`); all ran on the server against the firmware file above.

1. `poc/fit_tool.py info|extract|verify` — parse the FIT; confirm CRC-32-only hashes, the DSA signatures and the
   uncovered `script` node (`poc/evidence/fit_verify.txt`). `poc/disasm_uboot.py <u-boot.mbn> 0x4a95d520 0x4a95d6a4`
   gives the annotated `cambium_simage_check()` disassembly (`poc/evidence/uboot_disasm_*.txt`).
2. `poc/build_forged_recovery_image.py ePMP-AX-v5.6.0.img forged_recovery.img` — builds a 10,804-byte FIT holding the
   vendor `manifest` byte-for-byte and an attacker `script`; the only value to recompute is the script's CRC-32
   (`zlib.crc32`), no secret is involved. Variants: `--patch-full` (stock layout, only `flash.scr` swapped),
   `--tamper-ubi` (one byte of the signed rootfs flipped), `--bad-crc` / `--bad-sku` (negative controls), `--sysupgrade`.
3. On a device: hold the reset GPIO at power-on (or take a device that already dropped into recovery), browse from the
   same segment to `http://169.254.1.1/` and upload `forged_recovery.img`. From the disassembly the console should show
   `###!! Data ready for upgrade`, `Executing: setenv imgaddr 0x44000000&&source $imgaddr:script`, then the attacker's script running (the PoC script only prints markers; a real one would `saveenv` a modified `bootargs` or write
   arbitrary images with `imxtract`/`sf write`/`nand write`). **Not carried out on hardware** (no device available); the bootloader logic was verified by emulation instead:

## Emulation Verification

The IPQ807x SoC is not modelled by qemu-system, so the bare-metal bootloader cannot be booted; two methods were used.

**(a) Vendor U-Boot code executed in Unicorn (function level).** `poc/emu_uboot_simage_check.py` maps the real
`u-boot-ipq807x-…mbn` LOAD segment at `0x4a900000`, places the image under test at `0x44000000` and calls the vendor
functions `cambium_simage_check()` and `fit_image_check_hashes(fit, <script node>)` (the check `source` performs).
Only `printf`, `puts` and `getenv` are stubbed: console output is captured and `getenv("machid")` returns `801d080`
(first entry of the `flash.scr` whitelist; its low 16 bits 0xd080 = 53376 are in the stock `Supported SKU` list). All parsing, CRC and SKU comparison code that ran is the vendor's, unmodified.

```
~/.conda/envs/iotverify/bin/python poc/emu_uboot_simage_check.py <u-boot.mbn> \
    ePMP-AX-v5.6.0.img:stock_v5.6.0 forged_recovery.img:forged_recovery \
    tampered_ubi.img:tampered_rootfs forged_bad_crc.img:forged_bad_crc forged_bad_sku.img:forged_bad_sku
```

![image](image/4_emulation.png)

Observed: the forged image (attacker script, vendor manifest) is **accepted** (`returned 0`) and its script hash check
passes; the stock layout with only `flash.scr` swapped and the package with one byte of the signed rootfs flipped are
accepted too. The negative controls behave as the code reads: a stale CRC-32 fails only the script hash check (`Bad hash
value for 'hash@1' hash node in 'script' image node`), an unsupported SKU makes `cambium_simage_check` return 1. Full
log: `poc/evidence/emu_uboot_simage_check.txt`.

**(b) Full-system QEMU boot of the vendor rootfs** (IotAgentQemu harness, `qemu-system-arm -M virt -cpu cortex-a15
-m 512`, kernel 6.1 armmp; `emu_boot_probe.py --rootfs <rootfs> --probe "GET /"` gave `ReachOK` in 26.9 s and the vendor
web server answered `Server: Cambium HTTP Server`). Command: `cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python
<report_dir>/poc/emu_fullsystem.py --rootfs <unpacked squashfs> --forged-recovery forged_recovery.img
--forged-sysupgrade forged_sysupgrade.img --stock ePMP-AX-v5.6.0.img --out emu_fullsystem.json` — one boot, then the
device's own tools are run in the guest:

![image](image/5_emulation.png)

Observed: `/sbin/sysupgrade --test /tmp/forged_sysupgrade.img` (a 1,476-byte unsigned FIT with one fake `ubi-evil`
section) passes the mandatory/optional-section checks, is extracted by the vendor `dumpimage` and returns **0**
(section 4). `/usr/sbin/sw-upgrader -t` stops with `error state: 8` / "File type doesn't determined"; it does so for the
genuine 48 MB image as well on this machine (`poc/evidence/emu_fullsystem_swupgrader_stock_and_tampered.json`) because
it identifies the platform from Qualcomm device-tree and `/proc/sku` data the emulated `virt` machine lacks, so its DSA
stage could not be exercised. `reboot` and `mtd` were stand-ins that only print their arguments.

| Claim | Static evidence | Dynamic evidence |
|---|---|---|
| Upload checked by CRC-32 of `manifest` + SKU list only | disassembly `0x4a95d544-0x4a95d62c` | vendor code accepts forged/tampered images, rejects bad SKU (a) |
| `script` hash is CRC-32 only, keyless | FIT nodes, `fit_image_check_hashes` call | stale CRC fails, recomputed CRC passes (a) |
| Acceptance → `run_command("… source $imgaddr:script")` | disassembly `0x4a95c424-0x4a95c43c`, `0x4a95d750` | not executed (hush shell / hardware not emulated) |
| `flash.scr` is outside every signature | `fit_tool.py verify` | n/a (file property) |
| `sysupgrade` validates structure only | `platform.sh:376-444`, grep count 0 | `sysupgrade --test` returns 0 on a forged image (b) |
| `sw-upgrader` fail-open gates (`0x3494`, `0x350c`) | re-confirmed | not verifiable in the emulator |

Not verified: the HTTP upload handling on real hardware, execution of the script by `source`, the state of the secure-boot fuses, and the IPQ5018 bootloader variant (same strings and version, not disassembled).

## Verification notes

All of the following was re-derived from the firmware file (read-only); nothing was taken from the earlier report.

* Confirmed: FIT structure and offsets (`script` @ `0xb0`, U-Boot @ `0x212f38`), 98 CRC-32 nodes / 0 mismatches, 91/91
  manifest digests, four `Verified OK` DSA-1024 signatures, `flash.scr:34,36`, `platform.sh:376`, `system.lua:22,213`,
  and the `sw-upgrader` gates at `0x3494` (`< "3.3.0"`, string @ `0xad75`) and `0x350c` (`Manifest Version <= 2`).
* **Refined:** the earlier report inferred the recovery flow from strings and left the control flow unconfirmed. It is
  now established that `cambium_simage_check()` CRC-checks **only the `manifest` sub-image**, that the SKU test compares
  `machid & 0xffff` with the decimal list after `Supported SKU=`, and that acceptance leads to
  `run_command("setenv imgaddr 0x44000000&&source $imgaddr:script", 0)`; here `fit_image_check_hashes()` returns 1 on success.
* **Corrected:** "no DSA/RSA/PEM/public-key or signature logic in the U-Boot strings" is not literally true — the binary
  contains Qualcomm's `secure_authenticate` command and the FIT hash names `sha1`/`sha256`/`md5`. None is on the recovery
  path (the image uses `crc32`; `flash.scr` has no reference to them), so the conclusion stands.
* **Added:** recovery mode is entered from three sites in the boot logic and forces `ipaddr=169.254.1.1` (`0x4a95c274`);
  the default environment otherwise carries `ipaddr=192.168.10.10`.
* Minor deviations: `flash.scr` has 1994 lines (not 1993) and its device checks span lines 8-24;
  `func.url_upload_image()` starts at `index.lua:2053` (not 2054); the unsigned nodes are `script` and `version`.
* The vendor `dumpimage` requires a root `timestamp` property in the FIT (a forged image without it gets "Bad FIT image
  format") and contains a Qualcomm qfprom `/sys/sec_upgrade/sec_auth` version hook that is skipped when the sysfs nodes
  are absent, as on the emulated machine; this hook was not analysed further.

## Impact

An adjacent attacker who reaches a device in recovery mode — for instance one left unattended after a failed upgrade or
a boot failure — gets persistent, full control: arbitrary U-Boot commands write any bootloader, kernel, rootfs or
environment content to NOR/NAND, including modified `u-boot`, `tz` and rootfs images that the Linux update path would
reject (whether a modified bootloader then boots also depends on the SoC secure-boot fuses, which were not assessed), or
simply change `bootargs`/`bootcmd` to start a backdoored userspace. This defeats the product's firmware signature chain
entirely. Through the authenticated `sysupgrade` path, any `installer`/`admin` account can additionally flash unsigned images.

## Suggested Remediation

1. In `cambium_simage_check()`, verify `manifest_dgst` and `firmware_dgst` with a public key held in the bootloader
   (U-Boot FIT signature nodes, RSA-2048/3072 or ECDSA P-256), require every `;<file>=<sha256>` manifest entry to match,
   and reject images whose `script` is not covered (e.g. sign the script's SHA-256 inside the manifest).
2. Replace CRC-32 by a signed hash for all FIT sub-images, drop the 1024-bit DSA key for a stronger algorithm, and add
   a key-rotation mechanism.
3. Require authentication (or at minimum a vendor-signed image) for the web-failsafe upload, and make `/sbin/sysupgrade`
   on this platform run the same signature verification that `sw-upgrader` performs.

## References

- Firmware URL: https://download.discomp.cz/Cambium/firmware/ePMP-AX-v5.6.0.img
- Firmware ID: B11-08
- Bootloader strings: `U-Boot 2016.01g48a971e (Jan 29 2024 - 13:22:34 +0200)`, `httprecovery` ("start web server for
  firmware recovery"), `cambium_simage_check`, `cambium_sku_check`
- PoC and raw evidence: `poc/` (`poc/README.md`, `poc/evidence/`, screenshot specs in `poc/shots/`)
