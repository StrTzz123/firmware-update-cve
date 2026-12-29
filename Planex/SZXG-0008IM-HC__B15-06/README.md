# Planex SZXG-0008IM-HC — Firmware update accepts forged images (no signature, only magic + CRC32, fetched over cleartext TFTP/FTP)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `szxg-0008im-hc_fw_v11025.zip` → `SZXG0008IMHC_v11025.bix` (v1.1.0.25, Realtek SDK 3.2.0, Linux 3.18.24, MIPS32R2 BE) |
| SHA-256 | `51d828982847bb69ae23d6dd6639236db885b912ced03c54fbd32fa15021aa44` (zip); `.bix` = `0835aa362dad16044174a16014577be112ab1351950136c8a87e677e8932e2ab` |
| Vendor | Planex Communications |
| Firmware ID | B15-06 |
| Report date | 2026-12-28 |

## Summary

The firmware update path of the Planex SZXG-0008IM-HC web-smart switch (Realtek SDK 3.2.0 code base) has no
cryptographic signature check at all. The only integrity gate before an image is erased into flash is
`sal_sys_fwImageCrc32_check()` in `libsal.so.0.0`: a comparison of the first header word with a hard-coded
constant (`0x83800000`, the string the device calls "Image signature is invalid") and two plain CRC32 values
stored in the image header itself. Both values are recomputable by anyone. The image is fetched with
`tftp -g` / `ftpget` / `wget` over unencrypted protocols, so an attacker on the adjacent network who can
intercept the transfer (or control the TFTP/FTP server named by the administrator) can substitute a
modified firmware image that passes the vendor check and is written to the boot partition — resulting in
persistent root-level code execution on the switch.

## Vulnerability Details

**Image format (64-byte "bix" header, big-endian):** `+0x00` magic `0x83800000`, `+0x04` header CRC32,
`+0x0c` payload size, `+0x10` load address, `+0x14` entry, `+0x18` payload CRC32, `+0x20` version string.
`poc/unpack_fw.py` re-computes both fields with `zlib.crc32` and reproduces the vendor values
(`0x3f17ad64`, `0x3166b32b`), confirming they are standard CRC32.

**The only check — `sqfs/lib/libsal.so.0.0`, `sal_sys_fwImageCrc32_check` @ `0x39c48` (508 bytes):**
`fopen`/`fread` 64 header bytes → compare word 0 with `fds_sys_firmwareMagicNumber_ret()`; on mismatch
return `0x30` → zero the header CRC field and CRC32 the 64 header bytes; on mismatch return `0x2f` →
CRC32 the next `hdr.size` bytes; on mismatch return `0x2f`; otherwise return `0`. There is no key, hash,
MAC or signature anywhere in this path.

![image](image/1.png)

The "signature" is an 8-byte function in `sqfs/lib/libfds.so.0.0` that returns the constant `0x83800000`.

![image](image/2.png)

**Cleartext transport.** `sal_tftp_fwImage_download` @ `0x5dc70` and `sal_ftp_fwImage_download` @ `0x5e79c`
build a shell command with `sprintf` (format strings at `.rodata` `0xbd9e0` / `0xbdaac`, FTP password in
clear text) and run it with `system()`; the same CRC-only check is applied to the downloaded file
(`/tmp/tmp_vmlinux.bix`). The web-API / MQTT job `handler -f web_api_action dl_fw`
(`handleWebApiDownloadImgAction` @ `0x405e7c`) uses `wget %s -q -O %s` (`0x409b1c`), then the check at
`0x406080`, then `sal_sys_fwImage_write` at `0x4060a4` and `sal_sys_reboot` at `0x406238`.

![image](image/3.png)

**Flashing.** `sal_sys_fwImage_write` @ `0x3ad14` opens `/dev/mtdchar6|8` or `/dev/mtdchar10|12`
(`0x3aeec`–`0x3af10`), `ioctl(MEMGETINFO)` / `ioctl(MEMERASE)` and copies the whole file with
`fread`/`write` (`0x3b084`/`0x3b0a4`). Callers: `handler` (`handleWebTftpAction` @ `0x404cac`,
`handleUpgradeFw` @ `0x404728`), `libclicmd.so.0.0` (`copy tftp:|ftp:|usb:|scp: ... flash:`) and
`mqtt_agent` — none of these binaries imports any verification function other than
`sal_sys_fwImageCrc32_check` (`readelf -sW` UND lists). No anti-rollback: `sal_sys_fwImageHdrInfo_get`
only parses header fields.

**Other facts confirmed in the image:** `/etc/inittab` runs `/etc/rc` and a root shell on the serial port;
`/etc/mqtt_client.json` ships the same broker credential (`admin` / `@123456abc`, port 1883) in every unit
(cloud management disabled by default: `"enable": false`) — when it is enabled, `json_sys_system_upgrade_set`
lets whoever reaches the broker trigger the same download-and-flash job, removing the need for an
administrator-initiated upgrade.

## Proof of Concept

1. Unpack the vendor package (stdlib only) and inspect the header:
   `python3 -I poc/unpack_fw.py szxg-0008im-hc_fw_v11025.zip out/`
2. Forge an image: `python3 -I poc/forge_fw.py SZXG0008IMHC_v11025.bix out/`. The script inserts one line
   (`echo "B15-06 FORGED FIRMWARE" > /etc/forged_marker`) into the initramfs `/etc/rc` that is embedded in
   the kernel image, re-compresses the kernel (LZMA-alone, same properties) and fixes the header with
   `zlib.crc32` — no secret is needed:
   * `evil.bix` — modified payload, CRC32s recomputed → sha256 `ef2a46a3…c3e3b24`
   * `evil_badcrc.bix` — same payload, vendor CRC values left in place (negative control)
   * `evil_badmagic.bix` — vendor payload, magic `0x83800001` (negative control for the "signature")
3. Serve the images over TFTP and run the device's own upgrade job with the vendor binaries:
   `echo "tftp %<server> %evil.bix %0 %WEB %<ip>" > /tmp/tftp_write2partition; handler -f web_tftp_action dl_fw`
   (`poc/emu/poc.sh` does exactly this inside the emulated switch; `poc/emu/run_l1.py` boots it).
4. On a real device the job ends with the image being erased/written to the boot partition and a reboot.

## Emulation Verification

**Level 1 — full-system QEMU** (`poc/emu/run_l1.py _work out/`, mipseb): `qemu-system-mips -M malta -cpu 24Kf -m 384`
with the Debian `vmlinux-4.19.0-21-4kc-malta` kernel and the firmware's own initramfs (verbatim, device nodes
included) plus a small `/lab` add-on (NIC drivers, an observer script, `poc.sh`). The vendor kernel (Realtek switch
SoC) cannot start on the Malta machine, so the firmware's userland — `/init`, `/etc/rc`, BusyBox, `boa`, `handler`,
`libsal.so.0.0` — runs unmodified on the lab kernel with `/sqfs` and `/modsqfs` bind-mounted from the expanded
SquashFS images. `tools/emu/emu_boot_probe.py` reports `BootFail` ("no TCP listener on guest port 80") because
`/etc/rc` blocks in `initd` waiting for the vendor switch driver (baseline run kept in `emulation_evidence/`);
the observer script therefore starts the firmware's Boa explicitly and then runs the PoC.

Observed results (real console log and HTTP responses, saved in `emulation_evidence/l1-poc-20261228T2117/`):

1. Boot and web server: `/init` and `/etc/rc` run, the web root is staged, vendor Boa listens on `:80`, and
   `GET /` / `GET /login.html` return `HTTP/1.1 200 OK` with `Server: Hydra/0.1.8` (225 and 9,885 body bytes).

   ![image](image/5_emulation.png)

2. PoC inside the VM — three upgrade jobs through the vendor's own `handler -f web_tftp_action dl_fw`, with
   the images served by QEMU's TFTP server (10.0.2.2, cleartext UDP; no credentials):

   | Image on the TFTP server | Vendor result (`/tmp/tftp_uploadfail`) | Passed to flash writer? |
   |---|---|---|
   | `evil_badcrc.bix` (payload modified, CRC32 stale) | `Copy: Illegal software format` (vendor text for checker codes 0x2f/0x30; here: CRC32 mismatch) | no |
   | `evil_badmagic.bix` (magic `0x83800001`, CRCs consistent) | `Copy: Illegal software format` (vendor text for checker codes 0x2f/0x30; here: magic mismatch) | no |
   | `evil.bix` (payload modified, CRC32 recomputed) | *(empty)*; `/tmp/tftp_uploadsize = 9337406` | yes — `/tmp/tmp_img_write_status = 1` |

   ![image](image/4_emulation.png)

3. Static vs. dynamic: the vendor code executed exactly the command seen in the disassembly
   (`tftp -g -l /tmp/tmp_vmlinux.bix -r <file> 10.0.2.2`), rejected both negative controls with the text it
   uses for the two failure codes of `sal_sys_fwImageCrc32_check` (the emulator does not distinguish 0x2f from
   0x30; the assignment follows the disassembly), and accepted the forged image as soon as the two CRC32 fields
   were recomputed — no key or signature was needed.

**Not verified in emulation:** the erase/write itself and a boot from the forged image. The emulated Malta board
has no Realtek flash driver, so `/dev/mtdchar6` cannot be opened and `sal_sys_fwImage_write` stops there (a
`LD_PRELOAD` MTD stand-in, `poc/emu/mtdshim.c`, was built for this purpose but this uClibc build silently ignores
`LD_PRELOAD`, so it could not be used). The vendor-image control case (4th job) was cut off by the 330 s VM budget;
`handler` also raised a `Segmentation fault` in the emulator while the cases ran (status files are written by the
vendor code before that). A logging wrapper is installed as `/usr/bin/tftp` in the guest to make the vendor
command line visible; it then execs the firmware's own BusyBox applet.

## Impact

An attacker who can answer or tamper with the TFTP/FTP/HTTP transfer used by the switch's own upgrade job
(adjacent network: same L2 segment, rogue DHCP/DNS/ARP spoofing, or a malicious update server) delivers a
firmware image of their choice. Because the image is only CRC32-checked it is accepted and flashed, giving
persistent full control of the switch (root code execution at boot): traffic interception/tampering of all
ports, credential capture, pivoting into management networks, and a permanent bot or brick. The bundled,
identical MQTT credential makes the upgrade job remotely triggerable wherever cloud management is enabled.

## Suggested Remediation

1. Sign firmware images (e.g. RSA-3072/ECDSA P-256 over a SHA-256 digest of the full image) and verify the
   signature with a public key stored in the bootloader **before** any flash erase/write; reject unsigned
   images on every entry point (web upload, TFTP/FTP, USB/SCP copy, SNMP, MQTT).
2. Fetch images only over authenticated TLS from a fixed vendor host, and bind the signature check to the
   model/hardware version and an anti-rollback counter.
3. Remove the hard-coded MQTT credential from the image (per-device provisioning) and verify the broker's
   TLS server certificate.

## References

- Firmware URL: https://www.planex.co.jp/support/driver/szxg-0008im-hc/szxg-0008im-hc_fw_v11025.zip
- Firmware ID: B15-06
- Tools: `poc/unpack_fw.py` (unpack + CRC re-computation), `poc/forge_fw.py` (image forging),
  `poc/mipsdis.py` (annotated MIPS disassembly), `poc/emu/` (QEMU full-system PoC).

## Verification notes

* Re-verified against the real image (read-only): zip sha256, bix header fields and both CRC32 values,
  symbol addresses in `libsal.so.0.0` / `libfds.so.0.0` / `handler` (all match the original report:
  `sal_sys_fwImageCrc32_check` 0x39c48, `sal_sys_fwImage_write` 0x3ad14, `sal_tftp_fwImage_download`
  0x5dc70, `sal_ftp_fwImage_download` 0x5e79c, `handleWebApiDownloadImgAction` 0x405e7c,
  `handleWebTftpAction` 0x404cac, check at 0x406080 / write at 0x4060a4 / reboot at 0x406238).
* Corrections / additions to the original analysis:
  * `fds_sys_firmwareMagicNumber_ret` is `jr $ra` at 0x5cf8 with `lui $v0,0x8380` in its delay slot at
    0x5cfc (the original report lists the two instructions in execution order); same effect: returns 0x83800000.
  * The FTP command string starts at `0xbdaac` (`ftpget -u %s -p %s "%s" %s %s 1> /dev/null 2> /dev/null`);
    the original cites `0xbda80` for a `" -p %s …"` fragment.
  * Return codes of the checker also include `0x23c` (file cannot be opened) and `0x248` (NULL argument).
  * `sal_ftp_fwImage_download` calls `system()` at `0x5e928` (`lw` at 0x5e920).
  * The request file consumed by `handler -f web_tftp_action dl_fw` is `fscanf("%s %% %s %% %s %% %d %% %s %% %s")`
    = `protocol %server %file %partition %user %ip` (confirmed by running it in the emulator).
* Not verified on this report: flashing on physical hardware; the bootloader is not part of this image.
