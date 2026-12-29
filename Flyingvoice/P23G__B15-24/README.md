# Flyingvoice P23G (P2X platform) — Firmware update chain performs no signature verification (CRC-16 over a self-declared header only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); secondary CWE-345, CWE-353 |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (authenticated LAN Web admin upload; `7.2` with `AV:N`; `8.8` with `PR:N` if factory `admin/admin` is unchanged; `7.5` `AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` for on-path/DHCP-option-66 provisioning interception — trigger sequence static only) |
| Affected firmware | `FVUIADV_7628_V0.13.9.2_202604281549_RC.bin` (V0.13.9.2, buildtime 202604281549), inside `FVUIADV_7628_V0.13.9.2_202604281549_RC_Extract_after_download.zip` |
| SHA-256 | zip `af63a8763885ac29b56ff78cbb04071e857541a203b14e0906162a2fa7e0d50d`; inner .bin `a40509db9600378f372e1333742f424a9b2e162845f576c5257e1ee7fcd89c72` |
| Vendor | Flyingvoice (FVUIADV universal image for the MT7628 P2X platform; `SUPPORT_HW_LIST` names 20 models: P2X, P23G, P23GW, P20, P20G, P21, P22*, FIP12W*, ...) |
| Firmware ID | B15-24 |
| Report date | 2026-12-29 |

## Summary
Every firmware-update entry point of Flyingvoice's MT7628 "FVUIADV" phone firmware (Web upload, auto-provisioning,
TR-069, SNMP) funnels the downloaded image into `sbin/upgrade_file_check.sh` and finally `mtd_op -w -t firmware`,
whose verification logic lives in `lib/libmtd_op.so:mtd_update_image()`. That logic never authenticates the image:
it compares a magic string, hardware/software/loader version lists and a CRC-16 value that are all stored in clear
text inside the image's own 64 KiB header. There is no digital signature, no public key and no crypto library
anywhere in the updater, and even if the runtime `has_image_signing` flag were active, that branch only compares a
plain-text header token (`FIRMWARE_SIGNATURE`) with the device's `product_id` string via `strcmp`. Anyone who can deliver a file to one of the update channels can therefore flash a
self-built image - including a modified rootfs and bootloader - and obtain persistent root code execution.

## Vulnerability Details
**Image format (vendor .bin, 0x0-0xFFFF):** NUL-separated text fields `magic=67885285`, `APP=0x10000 0x13f7cb1 0x957b V0.13.9`
(offset, size, CRC-16, version), `SUPPORT_HW_LIST=...`, `SUPPORT_SW_LIST=allow 0.1.x ... 0.14.x\ndeny 0.1.0`, `SUPPORT_LD_LIST=allow 0.0.x 0.1.x`.
The kernel uImage starts at 0x10000 and the SquashFS 4.0 (xz) rootfs at 0x1F2CB1. The header has no signature,
certificate or key field (image/5.png, "signature field : NONE").

**Entry gate - `rootfs/sbin/upgrade_file_check.sh:92-121`:** the only look at the file before the upgrade starts is
`[ $FileMagic -eq $Magic -a $filesize -gt 65536 ]`; on success `phone_upgrade_notify.sh` stops all services and the
chain continues (image/1.png). goahead runs `upgrade_file_check.sh goahead %s &` (file offset 0xddb7c in `usr/sbin/goahead`,
= VA 0x4ddb7c; upload handler `/cgi-bin/upload.cgi` at 0xdbd2c), `usr/sbin/provision` contains `upgrade_file_check.sh provision %s &`
(0x1cc48) and `upgrade_firmware.sh provision` (0x1c30c), `usr/sbin/SNMPUpgradeFirmware.sh:27-29,60` does
`curl -L "$firmwareURL" -o $FIRMWARE_FILE` and calls the same two scripts.

**Flash step - `rootfs/sbin/upgrade_firmware.sh:46-47,92-96`:** `insmod /lib/modules/upgrade.ko; mknod /dev/upgradedev c 247 0`
then `mtd_op -w -t firmware -f "$upgrade_file"`.

**Verification logic - `rootfs/lib/libmtd_op.so`, `mtd_update_image` @0x946c (19604 bytes, stripped):**
1. magic: `strncmp(header,"magic=67885285",...)` @0x9c48 (GOT slot -> `strncmp`; mismatch branches to 0xa454, which sets
   `upgrade_result=fail_firmware_err` and logs `[EX]The file %s is wrong.`, string 0x165b4); then `fv_env_read(header,"magic")`
   and `strcmp(magic_num,"67885285")` @0x9cac (string 0x16608, mismatch -> 0xb8c8 `[EX]the firmware is out of date!`).
2. device/revision/software/loader lists: `dev_manager_status_get("hw_device"/"hw_version")` @0x9ee8/0x9f04,
   `fv_env_read(header,"SUPPORT_HW_LIST")` @0x9f1c (string 0x167d4), `"SUPPORT_SW_LIST"` @0xa038 (0x1686c),
   `dev_manager_status_get("loader_ver")` @0xa1d0 (0x16978), `"SUPPORT_LD_LIST"` @0xa1ec (0x16984).
   The device values come from the device-manager driver; every list value comes from the image header.
3. "signature" hook @0xa7a4-0xa7d4 (image/2.png): `dev_manager_status_get("has_image_signing")`, `strcmp(value,"1")`,
   `bnez -> 0xa860` skips the branch unless the runtime device-manager status store returns `"1"`. Because
   `dev_manager_status_get()` queries runtime driver/NVRAM state rather than reading `rootfs/etc_ro/dev.conf` directly,
   the absence of `has_image_signing` in `dev.conf` does not by itself prove the runtime value on hardware, though static
   inspection of the unpacked rootfs found no signature public key, no cryptographic verification library and no script
   setting `has_image_signing=1` (and the vendor release `.bin` itself contains no `FIRMWARE_SIGNATURE` field). Moreover,
   even if enabled at runtime, the branch only executes `fv_env_read(header,"FIRMWARE_SIGNATURE")` @0xa7ec and
   `strcmp(token, dev_manager_status_get("product_id"))` @0xa850 — a plain-text comparison against a known model string
   (e.g. `p2x_flyingvoice`, supported in `poc/forge_image.py` via `--signature <product_id>`).
4. integrity: `move $20,$zero` @0xb050 (crc = 0), loop 0xb058-0xb1a0 = CRC-16, poly 0x1021, MSB first (= CRC-16/XMODEM)
   over the APP region; `bne $2,$20,0xca18` @0xb1f4 compares it with the CRC field parsed from the image header and logs
   `[EX]Update software fail! z-CRC-ERROR`. The expected value is supplied by the attacker in the same header.
   Re-computed for the vendor image with `binascii.crc_hqx(APP,0)` the result is 0x957b = the header value.
5. `readelf -d lib/libmtd_op.so`: NEEDED `libgcc_s.so.1`, `libc.so` only; no `rsa`/`ecdsa`/`sha256`/`md5` string in the
   library. The optional `BOOTLOADER`, `PERMANENT_PARAMETERS`, `BOOTLOGO`, `RESCUE`, `DUMPIMAGE` sections are likewise
   protected by CRC-32 values from the header (`UBOOT    size=%d start=%d crc=%d`, 0x16bd8).

![image](image/1.png)

![image](image/2.png)

**Attack path / preconditions.** The missing signature check is shared across all firmware-delivery channels:
- **Authenticated Web administrator upload (primary CVSS vector `6.8`, `AV:A/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`):** the Web UI
  (`/cgi-bin/upload.cgi` in `goahead` on `lan_webport=80`) requires an administrator login (`PR:H`; `7.2` if exposed across
  routed networks `AV:N`). Factory defaults in `etc_ro/system_default:3,4,6,276` set `Login=admin` / `Password=admin` /
  `DBID_SUPER_WEB_PASSWORD=admin` (`8.8` with `PR:N` where factory credentials remain unchanged).
- **Auto-provisioning / DHCP option 66 (static configuration evidence, `7.5` `AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`):**
  `etc_ro/provision/provision_default` sets `DBID_PROVISION_ENABLED=1` (line 7), `DBID_UPGRADE_ENABLED=1` (line 20) and
  `DBID_PRV_OPTION66_ENABLED=1` (line 40), and `usr/sbin/provision` contains `tftp://`, `http://`, `https://`, `ftp://` and
  option-66 handlers (`0x1c628`, `0x1b954`, `0x1c727`). Because the complete end-to-end DHCP option-66 / provisioning trigger
  sequence was not exercised dynamically and requires winning DHCP responses or intercepting plain-text provisioning traffic
  (`AC:H`), it is listed separately from the authenticated Web path.
- SNMP is disabled by default (`etc_ro/snmpd/snmpd_default:1`, community `private`).

## Proof of Concept
`poc/forge_image.py` needs no key and no vendor tool:
1. `python3 poc/forge_image.py info <vendor.bin>` - prints the header fields and shows the CRC-16 match (0x957b).
2. `python3 poc/forge_image.py forge <vendor.bin> <unsquashed_rootfs> poc/marker out/forged.bin` - rebuilds the SquashFS
   (mksquashfs, xz, 256 KiB blocks, at the original offset 0x1F2CB1, kernel bytes copied unchanged) with one extra file
   `etc_ro/rc.d/S97lab_marker`, which `/etc_ro/rcS` executes as root on every boot and writes `/lab_pwned_marker`.
   The APP line is re-written as `APP=0x10000 0x13f8cb1 0xecad V0.13.9` (new size and `crc_hqx` value).
3. `nocrc` and `badmagic` sub-commands build the negative controls (forged body with the stale vendor header; magic=00000000).
Test images (scratch only, not shipped): `forged.bin` 21,007,537 bytes, md5 89d622d3c8f6eaff45612eb4fdbe8da0;
`unsquashfs -ll out/forged.bin` lists `etc_ro/rc.d/S97lab_marker` and `dev/console`.
![image](image/5.png)

## Emulation Verification
**Level 1 - full-system QEMU (arch mipsel, musl, MIPS32r2).** `qemu-system-mipsel -M malta -cpu 24Kf -m 256 -kernel
~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta -initrd <vendor rootfs as newc initramfs> -nic user,model=pcnet` (exact
command in `poc/emu/fullsystem_qemu.cmd`, builder `poc/emu/mkinitrd.py`, guest driver `poc/emu/poc.sh`). The vendor kernel
(5.4.179) and its modules (`upgrade.ko`, `devmanage_test.ko`, `nvram_fv.ko`) cannot load on the substitute kernel, so
there is no flash, no `/dev/upgradedev` and no device-manager driver (`poc/emu/fullsystem_qemu.cmd` records the captured
run's command line; see `poc/README.md` for staging `<work>` to re-run `mkinitrd.py` + `netns_run.sh`). The vendor rootfs
boots to the end of `rcS` (uptime `149.13 s` in `fullsystem_run4_poc.log`; `~90 s` in `run1` without the stand-in); goahead
starts but never listens, so the Web upload itself is not reachable (earlier harness evidence:
`emulation_evidence/` - `emu_boot_probe.py` returns `NoWebDaemon`, 7 boots, 67 x `GET /` reset/timeout).
The two scripts goahead runs after an upload were therefore started by hand; they are unmodified.
Lab stand-ins (disclosed, none of them verifies anything): `/etc/passwd`,`/etc/group` created; `LD_PRELOAD=/tmp/devmgr_shim.so`
(`poc/emu/devmgr_shim.c`) implements the two device-manager accessors `dev_manager_status_get/_set` with the identity values
of `etc_ro/dev.conf` (plus hw_device=P23G, hw_version=1, loader_ver=0.1 - assumed, see notes) on a plain file and re-routes
`syslog()` to stderr because no syslog daemon runs; `/var/updateprocess` exists empty (as `upgrade_firmware.sh:17` creates it).
Observed (`poc/emu/fullsystem_run4_poc.log`, 2026-12-29 02:33-02:37):
- `upgrade_file_check.sh goahead /tmp/forged.bin` passes on magic+size: `upgrade_tpye=phone`, `goahead_upgrade_display=true`,
  `upgrade_file_check_status=CHECKEND`.
- `upgrade_firmware.sh goahead /tmp/forged.bin`: `failed to insert upgrade.ko` (expected), `switch_to_ramdisk.sh` pivots to a
  RAM root, then `mtd_op -w -t firmware -f /tmp/forged.bin` parses the forged header exactly like the vendor one
  (`app_buff = 0x10000 0x13f8cb1 0xecad V0.13.9`, `APP size=20942001 ... crc=60589`), passes the hardware/software/loader
  lists, sets `now_upgrade_swver=V0.13.9`, queries `has_image_signing` -> `""` (signature code skipped) and `no_allow_downgrade`
  -> `""`, then stops at a flash-layout step (`[EX]Update software fail! zimage_index-ERROR`, `upgrade_result=fail`) that the
  unmodified vendor image hits identically; the script retries 3 times and reboots.
- negative control: vendor image with `magic=00000000` -> `[EX]The file /tmp/badmagic.bin is wrong.`, `upgrade_result=fail_firmware_err`.
![image](image/3_emulation.png)

**Level 2 - qemu-user.** `poc/emu/run_qemu_user.sh <rootfs> <images> <log>` runs the unmodified `sbin/mtd_op` with
`qemu-mipsel -cpu 74Kf -L /` inside a bubblewrap jail (rootfs read-only, empty `/dev`, same preload). For `orig.bin`,
`forged.bin` and `forged_nocrc.bin` the updater follows the same path through every gate reachable without flash and ends
in `zimage_index-ERROR`; `badmagic.bin` is rejected (`poc/emu/qemu_user_mtd_op.log`).
![image](image/4_emulation.png)

**Static vs dynamic**

| Claim | Static | Dynamic |
|---|---|---|
| Script gate = magic + size only | `upgrade_file_check.sh:94` | confirmed (forged image accepted, chain started) |
| `mtd_op` rejects a wrong magic | strncmp @0x9c48 -> 0xa454 | confirmed (`[EX]The file ... is wrong.`, `fail_firmware_err`) |
| Forged header/size/version lists accepted like the vendor image | header parsing, list code | confirmed up to the flash-layout step |
| `has_image_signing` check & plain-text `strcmp` fallback | 0xa7a4-0xa850 (no crypto; vendor `.bin` lacks `FIRMWARE_SIGNATURE`) | under lab shim query returns `""` -> branch skipped (hardware runtime state unverified) |
| CRC-16 is the only content check; forged CRC 0xecad passes it | loop 0xb050-0xb1f4, value recomputed | **not reached** (lies behind the flash-layout step) |
| Forged bytes are written to flash | write code after the CRC compare | **not verified** (no MTD in the emulator) |
| Web upload / provisioning trigger / boot of the forged image | strings, defaults | **not verified** |

### Verification notes
Re-verified against the real files: header fields and offsets, both scripts (line numbers above), all quoted string offsets of
`lib/libmtd_op.so`, the disassembly at 0x9c40-0x9cd0, 0xa1d0-0xa350, 0xa5c0-0xa600, 0xa780-0xa880, 0xb030-0xb220, 0xca18-0xca70,
`readelf -d`, `dev.conf`, `provision_default`, `system_default`, `snmpd_default`, `SNMPUpgradeFirmware.sh`, the goahead/provision strings.
Refinements to `analysis_batch_15/runs/B15-24/report.md`: (1) the CRC is CRC-16/XMODEM (init 0, no reflection, no final XOR)
over [0x10000, 0x10000+size) - reproduced numerically (0x957b). (2) The device name/revision are read from the device-manager
status store (`dev_manager_status_get` at 0x9ee8/0x9f04), not from `/etc_ro/dev.conf`; the static `hw_device=FIP11C` in
dev.conf:5 is not a literal `SUPPORT_HW_LIST` entry, so the board values come from hardware (in emulation "P23G"/"1" passes,
"P23G"/"1.1" fails with `[EX]hw_ver is not Support`). (3) The magic test at 0x9c48 is a `strncmp` (GOT slot), not `strstr`;
a mismatch branches to 0xa454 as the report says (observed: `[EX]The file %s is wrong.`, `fail_firmware_err`), while the
`strcmp` at 0x9cac branches to 0xb8c8 (`[EX]the firmware is out of date!`). (4) Two further steps
exist before the CRC loop and were not described: `update_start()` @0x2f0c opens `/var/updateprocess` (NULL ->
`[EX]Stop updating`, `upgrade_result=fail`) and a flash-layout initialisation that fails as `zimage_index-ERROR` without
MTD. (5) `has_image_signing`/`FIRMWARE_SIGNATURE` offsets are 0x16b00/0x16b14 and "[EX]Firmware signature Error" is at
0x16b34, as reported. Assumptions made only for the emulation stand-in: `loader_ver=0.1`, `hw_version=1`; neither
influences the finding, because an attacker lists any device value in the header.

## Impact
An attacker who can deliver an image obtains persistent root code execution on the phone (the forged rootfs runs
`/etc_ro/rcS` scripts as root) and, through the updater's `BOOTLOADER`/`RESCUE` section support, can replace the boot and
rescue partitions, i.e. survive factory resets and firmware re-installs. For a VoIP handset this exposes SIP credentials, call content and the LAN behind it; a corrupted
image bricks the device. Downgrade protection is also self-declared by the image (`SUPPORT_SW_LIST`, `no_allow_downgrade` unset).

## Suggested Remediation
1. Sign every release (e.g. ECDSA P-256 or RSA-2048 over a SHA-256 of the APP and boot sections) with a vendor key held
   off-device and verify the signature in `mtd_update_image()` against a public key stored in the bootloader, before the
   first flash write; replace the `strcmp` in the `has_image_signing` branch.
2. Refuse unsigned images on every channel and fetch provisioning/TR-069/SNMP firmware only over TLS with certificate
   validation; turn `DBID_PRV_OPTION66_ENABLED` and `DBID_UPGRADE_ENABLED` off by default.
3. Keep the allowed software-version range on the device (not in the image) and replace the shared TLS client key
   (`etc_ro/certs/flyDeviceDefault.key`) and the `admin/admin` default password.

## References
- Firmware URL: https://www.flyingvoice.com/Uploads/Temp/downloads/20260506/FVUIADV_7628_V0.13.9.2_%20202604281549_RC(%20Extract%20after%20download).zip
- Firmware ID: B15-24
- Static analysis: `~/FirmwareUpdateAudit/analysis_batch_15/runs/B15-24/report.md`, `verdict.json`
- PoC and emulation scripts/logs: `poc/` (`forge_image.py`, `marker/etc_ro/rc.d/S97lab_marker`, `emu/`); earlier boot evidence: `emulation_evidence/`
