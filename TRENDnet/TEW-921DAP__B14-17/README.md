# TRENDnet TEW-921DAP — Firmware Update Without Signature Verification: On-Path Attacker Can Serve Arbitrary Firmware (CWE-494)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); secondary: CWE-295, CWE-347 |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (7.5 if the update were applied without the admin prompt) |
| Affected firmware | `TEW921DAP_FW2.17B02.bin` (2.17B02, TEW-921DAP v1.0R; CAMEO-built OpenWrt Chaos Calmer 15.05.1, Qualcomm IPQ60xx, AArch64) |
| SHA-256 | `0501f1643365706d0934c2f5a4961ee4f2d23ab05081b97c9f55f65f83acf29b` (vendor zip: `f2398e28a58594820f09cd883f179d41b73c9eae035c928bda5d5227a3b24d3b`) |
| Vendor | TRENDnet |
| Firmware ID | B14-17 |
| Report date | 2026-12-28 |

## Summary
Firmware 2.17B02 of the TEW-921DAP never verifies a cryptographic signature before installing an update. Every
update entry point (web upload, CLI, `autofw` auto-update) funnels into `platform_check_image()` in
`/lib/upgrade/platform.sh`, which only parses the image container and compares a clear-text model-ID string; the
image itself is an unencrypted, unsigned U-Boot FIT. An attacker who can answer for `www.trendnet.com` on the
device's path (rogue DNS/DHCP, compromised upstream router, on-path box) needs no device credentials: the
default-enabled `autofw` daemon fetches the update metadata and the image with `wget --no-check-certificate` and
checks only an MD5 that is taken from the same forged response. When the administrator accepts the "new firmware"
prompt, the attacker's image is handed to the vendor updater and passes its check exactly like an official release.

## Vulnerability Details
**1. The update image is a clear-text, unsigned FIT.** `TEW921DAP_FW2.17B02.bin` begins with the FIT magic
`d00dfeed` at offset 0. It contains two images, `script` (flash.scr, data @0xb0, 1734 B) and
`ubi-9fd737028cd79a41a74d3e4ebb2bf64641192641` (rootfs UBI, data @0x858, 34,078,720 B). The only integrity data are
`hash@1 { algo = "crc32" }` nodes (CRC32 `898723a6` / `eddac262`); there is no `signature@N` node. A 33-byte clear-text
trailer `|2.17B02|921-IPQ6000-AP-200728-00` follows the FIT (file size 34,083,013 B). No key or secret is needed to
build an image that looks official to the updater.

**2. `platform_check_image()` is structural only** (`/lib/upgrade/platform.sh:403-473`; it is the single
`sysupgrade_image_check` hook, `/sbin/sysupgrade:148`): FIT magic -> mandatory section `ubi` present -> `image_demux`
(48-61) extracts every section to `/tmp/<name>.bin` -> `dumpimage -c $1` (463) -> `check_image_hwid` (377-401).
`dumpimage -c` is not a hash check: the QSDK build of `dumpimage` only stats
`/sys/devices/system/qfprom/qfprom0/authenticate` and exits 0 when the board has no secure-boot fuse (the `reboot` on
line 469 is reached only on a non-zero exit). `check_image_hwid` reads the last 24 bytes (`dd ... skip=$((size-24))
bs=1`, line 380) and compares them as a string with a hard-coded list (382-388). The FIT CRC32 values are never
verified at run time, and an `sh -x` trace of the whole check shows no call to any digest or signature tool.
![image](image/1.png)

**3. Every section of an accepted image is written.** `platform_do_upgrade()` (489-526) iterates over the sections
and `flash_section()` (300-356) maps names to partitions: `ubi*` -> rootfs UBI volume (338), `u-boot*` / `lkboot*` ->
`0:APPSBL` (343-344), `sbl1*` -> `0:SBL1`, plus `tz*`, `rpm*`, `ddr-*`, so an image can carry a boot-loader or
TrustZone payload next to the rootfs. With `-F/--force` the updater even continues after a failed check
(`/sbin/sysupgrade:207-217`, "will update anyway").
![image](image/2.png)

**4. `autofw` is an unauthenticated delivery channel that is enabled by default.** `/etc/config/autofw` has
`enable '1'`, `interval 3600` and `info_url 'https://www.trendnet.com/autofw/TEW-921DAP/V1/firmware-info.txt'`;
`/etc/hotplug.d/iface/80-autofw` starts `autofw start` when the WAN interface comes up. The daemon (`/sbin/autofw`)
downloads with `wget --no-check-certificate -t 1 -T %s -O %s %s` (file offset 0x39b0; a `-q` variant at 0x3a38), takes
`filename:`, `date:`, `md5:`, `size:` and `release notes:` from the info file and decides "new firmware" by comparing the
remote file name with the running version (`remote_check`, 0x402120). `upgrade_fw` (0x40330c) recomputes only
`md5sum %s` (0x3f60) against the `md5:` value of the same response and then runs `autofw.config.upgrade_fw_cmd`
(`sysupgrade`, 0x4290) on the downloaded file. The file and its checksum come from the same unauthenticated response.
![image](image/3.png)

The administrator confirms the update in the web UI (`www/static/js/chunk-2ff56e8d.c07afcfa.js`: "Are you sure
upgrade firmware?" -> `autofw.remote.download_fw` -> `autofw.remote.update_fw`). An authenticated web upload
(`/usr/sbin/utility:279-285`, `sysupgrade -T` / `sysupgrade -c <file>`) and `cloud_agent` use the same check hook. The
"encrypted image" option adds no protection: `/sbin/sysupgrade:99-110` decrypts with aescrypt using a password derived
from `/etc/secret.key`, a file that ships with the firmware (`bellwether`).

## Proof of Concept
Scripts are in `poc/` (steps in `poc/README.md`). `python3 -I poc/craft_images.py <vendor .bin> <out_dir>` needs no key:

1. `evil_fit.bin`: the vendor FIT plus one extra `/images` child node `u-boot-poc` (64 KiB marker payload,
   `hash@1{algo="crc32"}` computed with the public CRC32), header sizes fixed up, original trailer re-appended.
2. `tampered_nocrc.bin`: 64 KiB of the rootfs payload replaced and the FIT CRC32 deliberately left stale.
3. `badhwid.bin`: the official image with the last hwid character changed (negative control).
4. Forged update site: `firmware-info.txt` (`filename: TEW921DAP_FW9.99B99.bin`, `md5: c04853532cd9cd916cf774d9d425725c`,
   `size: 34148741`, attacker-written release notes) and the image, served over HTTPS with a self-signed
   `CN=www.trendnet.com` certificate (`poc/emu/fake_autofw_server.py`).
5. On the device: `sysupgrade --test evil_fit.bin` -> `success`, exit 0. Auto-update path:
   `autofw remote check && autofw remote get_fw start && autofw upgrade_fw` -> vendor `sysupgrade /tmp/autofw/TEW921DAP_FW9.99B99.bin`.

## Emulation Verification
**Level 1, full-system QEMU** (`qemu-system-aarch64 10.2.1 -M virt -cpu cortex-a57 -accel tcg -m 1536M -smp 2`; command
line in `emulation_evidence/poc_run4_autofw/qemu.cmd`). The IotAgentQemu harness does not support AArch64
(`tools/emu/emu_boot_probe.py` -> `UnsupportedArch`), so the unmodified vendor rootfs is booted as an initramfs RAM
root (with a `/rom` copy and the Wi-Fi volume) under a generic OpenWrt 22.03.7 armvirt/64 kernel; a static BusyBox under
`/lab` is the only helper. The vendor web UI comes up in this VM (Codex's earlier boot record in
`emulation_evidence/verify.txt`: `GET /` and `/main.html` -> HTTP 200, bodies identical to `/www`). Emulated-board limits:
no NAND (`/proc/mtd` empty) and `board_name=unknown`.

Commands run inside the guest by `poc/emu/poc.sh` with the vendor binaries (logs: `emulation_evidence/poc_run1/`,
`poc_run4_autofw/`):

| Step | Command | Observed |
|---|---|---|
| 2 | `sysupgrade --test /lab/fw/official.bin` | `success`, exit 0 |
| 3 | `sysupgrade --test /lab/fw/evil_fit.bin` | `success`, exit 0; staged `/tmp/u-boot-poc.bin` (65536 B) holds the attacker marker |
| 4 | `sysupgrade --test /lab/fw/tampered_nocrc.bin` | `success`, exit 0; marker present in staged `/tmp/ubi-….bin` (stale CRC32 ignored) |
| 5 | `sysupgrade --test /lab/fw/badhwid.bin` | `check_image_hwid: image_hwid=…200728-0X …`, `failed`, `Image check 'platform_check_image' failed.`, exit 1 |
| 6 | `sh -x /sbin/sysupgrade --test evil_fit.bin` | 311 trace lines, 25 `dumpimage` calls, 0 lines mentioning verify/sign/rsa/openssl/sha/md5/cert |
| 7a | `autofw remote check` (after pointing `autofw.config.info_url` at the forged server) | exit 0; `New Firmware Available!`, `FW Version: 9.99B99`; forged `firmware-info.txt` stored in `/tmp/autofw` |
| 7b | `autofw remote get_fw start` | `Progress: 100%`, `FW Validation: OK`, 34,148,741 B downloaded, device MD5 = forged MD5 |
| 7c | `PATH=/lab/hook:$PATH autofw upgrade_fw` | `[hook] autofw invoked: sysupgrade /tmp/autofw/TEW921DAP_FW9.99B99.bin`; vendor `sysupgrade --test` exit 0; attacker payload staged in `/tmp/u-boot-poc.bin` |
| 8 | `autofw upgrade_fw` (uninstrumented) | real `/sbin/sysupgrade`: check `success`, then the updater kills user space and enters its NAND stage 2 |

![image](image/4_emulation.png)
![image](image/5_emulation.png)

The forged server received the three requests from the device (`Wget/1.17.1`, TLSv1.3, self-signed certificate).
The network step needed `poc/emu/run_in_netns.sh`: with the default slirp `restrict=on` the guest cannot open any TCP
connection, so the download simply fails (`download … failed!, error code 4`, kept in
`emulation_evidence/poc_run2_restrict_drop/`); the successful run used `unshare -Urn` (a network namespace with loopback
only) so the emulated device still had no real network access.

**Level 2 (qemu-user)**, vendor binaries with `qemu-aarch64 -L rootfs` (`emulation_evidence/poc_qemu_user.txt`):
`dumpimage -l evil_fit.bin` lists `Image 2 (u-boot-poc)`; `dumpimage -c` prints the two missing QFPROM paths and exits
0; `wget-ssl --no-check-certificate` downloads the forged info file (exit 0, `WARNING: cannot verify … Self-signed
certificate encountered`), the same `wget-ssl` with validation fails (`ERROR: cannot verify`, exit 5).

**Static vs. dynamic:** "check is structural only", "`dumpimage -c` is no hash check", "stale CRC32 accepted",
"hwid trailer string compare", "`--no-check-certificate`", "MD5 taken from the forged response", "`autofw` runs
`sysupgrade <downloaded file>`" are all confirmed above.

**Not verified:**
- The write to flash. QEMU has no NAND, so step 8 stops at `cannot find ubi mtd partition rootfs` and ends with
  `sysupgrade successful` / `reboot: Restarting system` without writing anything. The emulator took the generic NAND
  stage-2 path (`/lib/upgrade/nand.sh:275-313`, entered through `platform_pre_upgrade()` -> `ubus call system
  nandupgrade`, `platform.sh:367-370`), which treats the FIT as a tar archive (`tar: invalid tar magic`). The per-section
  routine `flash_section()` (boot-loader partition `0:APPSBL`) is therefore shown by code and by the staged
  `/tmp/u-boot-poc.bin` only; which routine installs the image on real hardware was not observed.
- The hourly `autofw start` loop and the web-UI prompt: `autofw start` is launched by a WAN hotplug event that the VM
  does not raise, so the PoC calls the same `autofw remote …` commands directly. Both come from static analysis.
- No real device was used. In the guest the validating control run of the vendor wget crashed (`Segmentation fault`);
  under qemu-user the same binary exits 5 with `ERROR: cannot verify`.

## Impact
An on-path or DNS attacker without device credentials gets arbitrary code executed as root on the AP persistently
(backdoored rootfs; by static code also boot-loader/TrustZone partitions, which survives re-flashing and can brick the
device), with full access to all traffic and credentials passing through the access point and a foothold on the LAN side.

## Suggested Remediation
1. Sign firmware images (e.g. RSA/ECDSA signature over the FIT) and verify the signature with a public key stored on
   the device inside `platform_check_image()` before any section is extracted; drop the `--force` bypass in release builds.
2. In `autofw` remove `--no-check-certificate` and validate against the system CA store; do not treat an MD5 from the
   same response as an integrity check.
3. Enable Qualcomm secure boot (`qfprom` authenticate) and an anti-rollback version check; stop shipping
   `/etc/secret.key` as the "encryption" password.

## References
- Firmware URL: https://downloads.trendnet.com/TEW-921DAP/firmware/FW_TEW-921DAP_v1(2.17B02).zip
- Firmware ID: B14-17
- U-Boot flattened device tree / FIT image format: https://docs.u-boot.org/en/latest/usage/fdt_overview.html

## Verification notes (differences from the original analysis report)
- `platform_check_image()` spans lines 403-473 (not 467); `check_image_hwid()` compares the last 24 bytes against a
  hard-coded white list (`platform.sh:377-401`); the trailer is `|2.17B02|` + 24-byte hwid.
- `dumpimage -c` is a secure-boot (QFPROM) probe, not a hash check, and the FIT CRC32 values are never verified.
- `autofw`: second `wget` string at 0x3a38; `autofw.config.upgrade_fw_cmd` at 0x4290 (not 0x429e). `autofw start` only
  polls; a failed download/MD5/size check ends in `reboot`. Flashing needs the administrator's confirmation in the web UI
  (hence UI:R); the earlier screening note claiming an immediate `sysupgrade` flash overstates this.
- CVSS 3.1 recomputed: `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` = 7.7.
