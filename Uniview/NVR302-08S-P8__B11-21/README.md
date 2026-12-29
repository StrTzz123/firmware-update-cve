# Uniview NVR302-08S-P8 — firmware images are never signed: the updater's only integrity gate is an unkeyed CRC-32 string in the image header (CWE-494)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `NVR302-08S-P8(02.11).zip` → `Latest version/NVR301_302P_W_General-B3211.31.46.211227.zip` → `Program.bin` (`NVR-B3211.31.46`, build 2021-12-27) |
| SHA-256 | zip `25954b98919ea966ff6d4deb0e00df9873a58a0a45ba5085858118ceb11921e4`; `Program.bin` `2a97ca1f8950d218fcb12106823b5bb6c61ce44b0887a56d88d1b81a040fea31` (md5 `66d42d108012388e8e65e8076413759d`) |
| Vendor | Uniview |
| Firmware ID | B11-21 |
| Report date | 2026-12-28 |

CVSS: `AV:A/AC:H` because the attacker must be on the path of, or in control of, the upgrade source; `UI:R` because an administrator has to start the upgrade. The package's own compatibility list (header offset 0x100) also names NVR302-16S-P8, NVR302-16S-P16, NVR302-16S, NVR301-04-W, NVR302-09S, NVR-B200-E1@16-C/E1@8-C/E1@4-C and NVR-B200-E2@16-C/E2@9-C; only NVR302-08S-P8 (B11-21) was analysed.

## CVE Submission Summary
Uniview NVR302-08S-P8 firmware images carry no digital signature; the updater `/usr/bin/update` verifies only an unkeyed CRC-32/MPEG-2 stored as decimal text in the unauthenticated 4 KiB header. Anyone able to supply or intercept an update image can modify payload components, recompute that CRC, and have the forged firmware accepted for installation with root privileges. Full-system QEMU verification confirmed that the vendor updater accepts forged images (exit `0`) and that a repacked rootfs executes an injected boot hook as root.

- **Affected Product & Firmware**: Uniview NVR302-08S-P8, firmware `NVR-B3211.31.46` (`NVR301_302P_W_General-B3211.31.46.211227.zip` → `Program.bin`, build 2021-12-27)
- **Vulnerability Type & CWE**: CWE-494 (Download of Code Without Integrity Check); CVSS 3.1: 7.1 (`CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`)
- **Vulnerable Component / Function**: `/usr/bin/update` — `FileCrc` (0x3b0c8) and `CheckImageCrc` (0x17510, `cmp` at 0x17a90)
- **Attack Vector & Preconditions**: Adjacent-network on-path attacker or rogue/compromised update source (cleartext TFTP/FTP, cloud download, or web upload), or a forged package installed by an administrator; no device credentials needed for delivery-path attackers
- **Confirmed Impact**: Installation of attacker-controlled bootloader, kernel, or rootfs components leading to persistent root compromise, device takeover, or denial of service

## Summary
The firmware update package of this Uniview recorder carries no digital signature, MAC or key material of any kind. The device updater `/usr/bin/update` accepts an image when a single CRC-32 — stored as decimal text in the first 4 KiB of the image, a region that the CRC itself does not cover — matches the rest of the file. Anyone able to supply an update image (an on-path attacker during a TFTP/FTP/HTTP upgrade, a rogue or compromised update source, or a forged file handed to an administrator) can therefore replace any component — bootloader, kernel, rootfs — recompute that CRC and have it installed with root privileges; the version strings in the same header can be edited freely as well. Dynamic verification in full-system QEMU confirmed that the vendor updater returns success (`exit=0`) for modified and rootfs-repacked images once the header CRC is recomputed, and that booting the repacked rootfs runs an injected boot hook as root (detailed in `## Emulation Verification`).

## Vulnerability Details

### Package format (`Program.bin`, 35,379,742 bytes)
- `0x0`: text header `GNVRV300R002B11D031SP46$ENVR$B3231P46$2188085684$NVR-B3211.31.46$` = InnerVersion $ platform $ PubVersion $ **file CRC as decimal text** $ version.
- `0x100`: `$`-separated model compatibility list. `0x800`: component table, 11 entries of 144 bytes `{name[128], length, file offset, flash offset}`: `u-boot.bin` (→ flash 0x2c0000), `uImage` kernel (→ 0xd40000), `program.img` (YAFFS2 holding the squashfs rootfs, → 0x1ec0000), `activex.img` (→ 0x1540000), boot logos and a second copy of the updater.
- No field holds a signature, a keyed hash or a certificate.

![image](image/2.png)

### The only integrity check — `rootfs/usr/bin/update` (static ARM ELF, stripped; `update.c`)
- `FileCrc` @0x3b0c8 does `lseek(fd, 4096, SEEK_SET)` and then runs a table-driven, MSB-first CRC-32 (poly `0x04C11DB7`, table @0x13e4e0, init `0xFFFFFFFF`, no final XOR — "CRC-32/MPEG-2") up to EOF.
- `CheckImageCrc` @0x17510 compares that count with the header string (`cmp` @0x17a90; diagnostic string `Read head crc: %u, count file crc: %u.` at file offset 0x129294). On mismatch the main flow (call @0x29564) logs `update check crc failed.` and returns -4 (return site 0x29780); otherwise `/usr/bin/update` proceeds to flash selected non-empty components from the table (`flashcp -g %lu -l %lu -o %lu %s %s`, `/usr/sbin/nandwrite -o %s -g %lu -l %lu -m %s`, `/usr/sbin/ubiupdatevol ...`; note that the `all` mode applies internal component filtering/ordering — e.g. in test E it starts with `update uImage......` even though `u-boot.bin` appears first in the table — and its exact per-entry selection rules were not fully disassembled).
- Re-derived on the server: CRC-32/MPEG-2 over `Program.bin[0x1000:]` = 2188085684 = the header field. The header itself (versions, model list, CRC text) lies outside the covered range and is not authenticated.

![image](image/1.png)

### Integrity checks across `/usr/bin/update`, `main-cgi`, and related components
- `update` (verified by disassembly and QEMU execution): its only crypto code is bundled libcurl/PolarSSL for HTTPS downloads. The single `-----BEGIN PUBLIC KEY-----` string (@0x1375ec) is PolarSSL's PEM parser template, not a verification key; no RSA/ECDSA routine checks `Program.bin`.
- `program/www/cgi-bin/main-cgi` (web upload, gated by `CGI_Qry_Update_Auth`): delegates directly to `update -local /tmp -check 1>/dev/null 2>&1` (@0x17f69c) and `update -local /tmp all -force 1>/dev/null 2>&1 &` (@0x17f740) — the exact CRC-32/MPEG-2 gate verified above.
- `program/bin/core` (LAPI `/LAPI/V1.0/System/Upgrade`, `/LAPI/V1.0/System/UploadFirmware`, ONVIF `tds:StartFirmwareUpgrade`): string/symbol inspection shows `Failed to CRC check in SystemUpgradeProc. err is %u` (@0x5e73d0; full call-graph disassembly of `core` was not performed).
- Boot chain: string inspection of shipped `u-boot.bin` shows legacy uImage CRC-32 messages (`Verifying Checksum ... / Bad Data CRC / Bad Header Checksum`).

### Attacker model
The web/LAPI/ONVIF entries need an administrator session (`CGI_Qry_Update_Auth`). The CLI updater additionally offers `-tftp` (busybox `tftp -g -r %s -l %s %s -b %d`, @0x12d718) and `-ftp` (`ftp://%s:%s@%s`, @0x131510), both cleartext protocols, and `-mycloud`, which downloads with the bundled curl and is started by `main-cgi` (`update -mycloud %s all 1>/dev/null 2>&1 &`, @0x17f794). The attacker needs no account on the device; he must be able to deliver the image — on the path of such a transfer, in control of the update server, or by persuading an administrator to install a file — and computes the one required value (the CRC) himself.

Note on the web update flow and downgrades: `main-cgi` passes `-force` only to the second, flashing command (`update -local /tmp all -force`); the preceding `update -local /tmp -check` enforces the version gate and refuses unmodified older or equal images with -2. Downgrade or rollback protection is nonetheless bypassed because the version strings themselves reside in the unauthenticated header and can be raised freely without invalidating anything but the recomputed CRC.

## Proof of Concept
Scripts are in `poc/`; paths are relative to the report directory.

1. Unpack (firmware opened read-only): `7z x` the outer and the inner zip, then `python3 -I poc/unpack_latest.py <Program.bin> <parts_dir>` parses the header/table and rebuilds the YAFFS2 sub-images (`program/rootfs.fs` is squashfs-xz → `unsquashfs`).
2. Forge, two variants:
   - `python3 -I poc/forge_b11_21.py <Program.bin> <out_dir>` → `Program.forged.bin`, identical to the vendor image except for 33 bytes: a 38-byte UTF-16 string inside the web ActiveX control stored in `activex.img` (`Surveillance Viewer` → `UNIVIEW-B11-21-POC!`), the three version strings raised from `…46` to `…99`, and the CRC field `2188085684` → `4274693680`. MD5 `7162a575bdfbe633f0fa4cf4511e1271`.
   - `python3 -I poc/forge_rootfs_b11_21.py <Program.bin> <extracted_rootfs> <out_dir>` → `Program.forged_rootfs.bin`: the squashfs rootfs inside `program.img` is replaced by a repack of the extracted tree with three additions — `/usr/bin/b11_poc_hook.sh` (writes a marker at boot and starts `telnetd -p 2323 -l /usr/bin/b11_poc_shell.sh`, a shell without login), `/usr/bin/b11_poc_shell.sh`, and two lines in `/sbin/rc` that start the hook. The new SquashFS is written in-place over the 2,048-byte data area of each 2,112-byte (`2048 + 64` OOB) raw YAFFS2 page belonging to `rootfs.fs` in `program.img`, keeping the component size and 16-byte YAFFS2 chunk/object tags unchanged. *(Technical note: `/usr/bin/update` checks only `Program.bin[0x1000:]` CRC-32/MPEG-2 and never parses YAFFS2 OOB spare bytes. Raw YAFFS2 components carry 64-byte spare areas per 2,048-byte page, whereas non-YAFFS2 components such as `uImage` require only standard uImage data/header CRC-32 updates plus the package CRC-32/MPEG-2.)* `mksquashfs` 4.7.5 does not reach the vendor's xz ratio even with the ARM BCJ filter, so the optional browser-plugin installer `program/www/ActiveX/UwareWebPlayer.exe` is left out to fit (26,300,416 of 27,000,832 bytes). MD5 `0c18a3b2de1bc68a6f8e6bc7daba99bf`, CRC field `2497427148`.

![image](image/3.png)

3. Hand the images to the vendor updater — done on the emulated device below.

## Impact
Because `/usr/bin/update` enforces only an unkeyed CRC-32/MPEG-2 over `Program.bin[0x1000:]`, an attacker on the update delivery path can forge arbitrary firmware payloads (such as `uImage` or a repacked `program.img`) and pass `/usr/bin/update`'s integrity check to reach flash programming (`update uImage......` observed in QEMU before returning at the flash device interface), leading to persistent root compromise on the device. He fully controls the recorder (watch, alter or delete video, attack the LAN it sits on, enroll it in a botnet) or can brick it. Because the version strings are his to choose, he can also make later vendor images look older, which the `-check` path refuses (A, A2), so cleaning up needs a newer vendor release or console access. A failed flash attempt still reboots the device (seen in E), so the same path is also a denial-of-service.

## Suggested Remediation
1. Sign `Program.bin` (e.g. RSA-3072 or ECDSA P-256 over a digest of everything after the 0x1000 header, or a detached signature) and verify it in `/usr/bin/update` — and in the second updater copy carried inside the package — against a vendor public key stored outside the flash being rewritten (eFuses/OTP or a locked boot partition), rejecting unsigned images before any write.
2. Move the version strings and the component table into the signed area and enforce an anti-rollback counter (minimum approved version kept in OTP).
3. Deliver updates only over TLS with certificate validation (drop TFTP/FTP) and enable a verified boot chain (signed u-boot and kernel).

## Emulation Verification
- Level: **full-system QEMU** (`qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a7 -m 1024M -accel tcg,thread=multi`, Debian `vmlinuz-6.1.0-50-armmp`). The vendor rootfs is the initramfs and `rdinit=/b11/bootstrap.sh` execs the firmware's own `/sbin/init`, so the vendor `rc` / `initme.sh` / `server.sh` boot runs and Mongoose listens on port 80.
- Commands: `python3 -I poc/emu/make_initramfs.py <rootfs> poc/emu/guest <files_dir> poc.cpio.gz`, then `python3 -I poc/emu/run_vm.py poc.cpio.gz <out_dir>` (full argv: `poc/emu/evidence/check/qemu_argv.txt`; one VM at a time, the VM powers off by itself).
- Guest-side shims, none of them touching a vendor ELF: console `ttyS0`→`ttyAMA0` in `inittab`, a failing `/sbin/modprobe` stub, a port-config guard in `sh_lib.sh`, and a `cat` first in `PATH` that answers `/proc/board_type` with `NVR302-08S-P8` (the vendor HAL kernel module provides this file on the real SoC; without it the updater stops with `Board type is not compatible.`, -3).
- `/b11/poc.sh` waits for the boot, then runs the firmware's own `update -local /tmp -check` (md5 of `/usr/bin/update` in the guest, `9f66bc1ee06c67f0a318ffeda58b3ed3`, equals the host md5) on six images, and finally the command `main-cgi` issues.

| # | Image placed at `/tmp/Program.bin` | Vendor updater output | exit |
|---|---|---|---|
| A | original, as shipped | `Local version bigger than or equal as update version, not need update!` | 254 (-2) |
| A2 | original payload, version strings lowered | same, `err:-2!` | 254 (-2) |
| B | original payload, version strings raised, CRC field untouched | (accepted) | **0** |
| C | 38 payload bytes changed, CRC field left stale | `update check crc failed.` | 252 (-4) |
| D | **forged**, 38 payload bytes changed, CRC recomputed | (accepted) | **0** |
| F | **forged**, rootfs repacked with a boot hook, CRC recomputed | (accepted) | **0** |
| E | F, `update -local /tmp all -force` | passes the check, `update uImage......`, `read FileName:uImage, FileLength:2738991, FileOffset: 355655, FlashOffset:13893632` | -1 (`err:-1!`) at the flash device, then reboot |

![image](image/4_emulation.png)

C shows that the CRC comparison really is enforced; D and F show that it is the *only* thing enforced — the same tampered bytes are accepted as soon as the attacker-computed CRC string is written into the unauthenticated header. B and A2 show that the version strings can be raised or lowered without touching the CRC. In E the accepted image passes the integrity check and reaches the flash-programming stage (`update uImage......`), returning `-1` at the flash device interface before the guest reboots.

- To confirm that the repacked SquashFS payload inside image F runs cleanly under the vendor init scripts, a second VM strips the 64-byte OOB areas on the host (`poc/unpack_latest.py` + `unsquashfs`; SHA-256 of `rootfs.fs` matches `poc/forge_rootfs_result.json`) and boots the unpacked rootfs as an `initramfs` (with one virtio NIC and guest port 2323 forwarded to `127.0.0.1`, `restrict=on`). The repacked rootfs boots under the vendor `/sbin/init` scripts, runs the injected boot hook as root, and starts the unauthenticated shell on TCP port 2323:

![image](image/5_emulation.png)

The preserved `emulation_evidence/` full-system boot captures (`GET /` → `HTTP/1.1 200 OK`, body identical to `/program/www/index.html`) were also verified: all 143 files match `SHA256SUMS`, and the response body's SHA-256 equals that of the `index.html` extracted from this firmware.

## References
- Firmware URL: https://ftp.asm.cz/Uniview/NVR302-08S-P8/NVR302-08S-P8(02.11).zip
- Firmware ID: B11-21
- Evidence: `emulation_evidence/` (full-system boot and HTTP capture), `poc/emu/evidence/` (console logs, QEMU argv, shell transcript, checksums), `poc/forge_result.json`, `poc/forge_rootfs_result.json`
