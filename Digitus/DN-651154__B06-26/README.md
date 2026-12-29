# Digitus DN-651154 — Firmware update has no signature verification: a plain CRC32 is the only check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `DN-651154_firmware_mul_Firmware V3.0.6.1_20260616.trx` (V3.0.6.1, kernel build 2026-01-12) |
| SHA-256 | `6347679d09330e7f8ef6f9bd7dee7504cdf0f989680da301bcffba511c3348d7` |
| Vendor | Digitus (ASSMANN Electronic) |
| Firmware ID | B06-26 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The Digitus DN-651154 firmware update mechanism performs no cryptographic signature verification: the flasher validates only U-Boot header fields and self-contained CRC32 checksums before erasing the OS partition. Running the unmodified vendor flasher under QEMU confirmed that a fully attacker-constructed image is accepted and reaches flash erase. An attacker delivering a forged update image can therefore install arbitrary kernel and rootfs code.

- **Affected Product & Firmware**: Digitus DN-651154, firmware V3.0.6.1 (`DN-651154_firmware_mul_Firmware V3.0.6.1_20260616.trx`, Realtek SDK, Linux 3.18.24)
- **Vulnerability Type & CWE**: Missing firmware signature verification — CWE-347 (related: CWE-354, CWE-798)
- **Vulnerable Component / Function**: `/runos/bin/runos_upgrade` — `main()` (`0x40043c`), `header_check()` (`0x401f20`), `crc_check()` (`0x4022c8`)
- **Attack Vector & Preconditions**: Adjacent/on-path attacker tampering with an unauthenticated TFTP/FTP firmware transfer (UI required), or an attacker with management credentials using `/upgrade.cgi`; factory `admin`/`admin` is UID 0
- **Confirmed Impact**: Arbitrary kernel/rootfs installation and persistent device compromise, traffic interception, and denial of service (CVSS 3.1: 7.1)

## Summary

The Digitus DN-651154 managed switch (Realtek SDK platform, Linux 3.18.24) replaces its whole OS
(kernel + initramfs) through one flasher, `/runos/bin/runos_upgrade`, fed by the web upload
(`POST /upgrade.cgi`), the CLI `firmware upgrade tftp|ftp` command and `/sbin/upgrade.sh`.
Before erasing the flash partition "Image" the flasher checks only the U-Boot uImage magic, a
model-name string, the file length and two plain CRC32 values stored in the image itself. There is
no signature, MAC, vendor key or trusted hash anywhere in the update chain, so an attacker who can
deliver a `.trx` file - an adjacent/on-path attacker during the unauthenticated TFTP/FTP transfer of
an upgrade, or anyone holding management credentials (the factory SSH account `admin`/`admin` is
UID 0) - can install arbitrary kernel and rootfs code and gain permanent control of the switch.
Dynamic execution of the unmodified flasher under QEMU confirmed that an attacker-built image passes both gates and reaches the flash erase step.

## Vulnerability Details

**Image format.** The `.trx` is a U-Boot legacy uImage: a 64-byte big-endian header
(`ih_magic=0x27051956`, `ih_name="S2100_4GP_2F_V1"`, `ih_hcrc`, `ih_size`, `ih_dcrc`) followed by an
LZMA kernel (Linux 3.18.24) that embeds the rootfs as an LZMA newc CPIO at kernel offset `0x38c0d8`
(712 entries, uClibc 0.9.33, MIPS32r2 big-endian). Everything the device verifies is in the first
64 bytes and is computable by anyone; `poc/unpack.py` reproduces the container with the Python
standard library.

**The flasher `runos_upgrade`** (static, stripped, sha256 `6b551e8c…c15259de`; virtual address = file
offset + 0x400000; raw listings in `poc/runos_upgrade_disasm.txt`). `main()` at `0x40043c` runs two
gates and then flashes:

- Gate 1, `0x402130` on the hard-coded path `/tmp/linux.trx`: reads 0x100 bytes and calls
  `header_check()` at `0x401f20` - magic compare (`0x401f58`), model-name gate, `strcmp(ih_name,
  "S2100_4GP_2F" "_" "V1")` (`0x402080`); then `stat()` size must equal `ntohl(ih_size)+64`.
- The model-name gate is fail-open: `nvram_get_int("product_model_check")` (`0x401f9c` -> `0x401040`,
  `atoi(nvram_get())` or **0 when NVRAM is unset or `/dev/nvram` cannot be opened**) and
  `beqz $24, 0x4020cc` at `0x401fac` skips the comparison.
- Gate 2, `crc_check()` at `0x4022c8`: file size must be within `[0x200040, size of MTD "Image"]`
  (`0x402370`, `0x402388`); `crc32(header with ih_hcrc zeroed) == ih_hcrc` (`0x402460`-`0x402484`);
  `crc32(payload) == ih_dcrc` (`0x402510`-`0x402534`). `crc32()` at `0x4027d0` uses the standard
  reflected table at `0x4198c0` (identical to `zlib.crc32`).
- After two zero return values `main()` goes straight to `fopen()`, the partition-size check and
  `flash_mtd_open("Image", O_RDWR)` at `0x4006ac` (whose return value is never checked), then the
  erase / write / read-back `memcmp` loop (`MEMERASE` ioctl at `0x400780`, 256 KiB blocks) and
  `reboot()`. `ntohl()` at `0x40d330` is an identity function on this big-endian target.
- Error-path defect: rejection handling calls `fclose(NULL)` at `0x400c98` (the image `FILE*` is
  opened only after the gates), terminating the flasher with SIGSEGV (exit 139).

Scoring note: the CVSS vector above reflects the credential-free on-path variant (TFTP/FTP transfer
during an administrator-initiated upgrade). With management credentials (web upload) the vector is
`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (7.2).

![image](image/1.png)

![image](image/2.png)

No cryptographic primitive exists in the update path: `strings runos_upgrade | grep -iE
'rsa|sha[0-9]|md5|sign|cert|hmac'` finds nothing; the only key material in the rootfs is the HTTPS
server certificate and the SSH host keys under `etc/storage/`.

**Entry points** (all end in the same flasher):

- Web: `www/firmware_upgrade.html:36` posts a multipart form to `/upgrade.cgi`; the httpd upload
  handler at `0x4138ac` stores the field `file` as `/tmp/linux.trx` and calls
  `system("cp -fpR /runos/bin/runos_upgrade /tmp")` and `system("/tmp/runos_upgrade /tmp/linux.trx&")`
  (`0x4139dc`, `0x4139ec`). httpd has a URL authorisation check that answers `401 URL was
  Unauthorized.` (`0x4107d8`), so this path needs a management session (web password = NVRAM
  `runos_password`, factory value not in the image).
- CLI: `firmware upgrade tftp FILENAME HOST` / `firmware upgrade ftp …` (strings in `vtysh`/`mono`);
  `mono` carries the same two `system()` strings. The helper scripts it names
  (`/sbin/tftp_upgrade.sh`, `/sbin/ftp_upgrade.sh`) are not in the image, so the download step of
  this path was not confirmed to work in this build.
- Shell: `/sbin/upgrade.sh` fetches `vmlinux.bix` with plain TFTP from `nvram tftp_server_ip`
  (default 192.168.10.22) and runs the flasher; no init script calls it.

![image](image/3.png)

**Related weaknesses in the same binary/image** (not the subject of this report): the Linux account
`admin` has the factory password `admin` (`etc/shadow` `admin:T7zGEc4PIaOYk`; `crypt("admin","T7")`
reproduces it), is UID 0 and is the only user allowed by `sshd_config` (`PasswordAuthentication yes`);
`root` has an empty hash; `runos_upgrade` `0x40311c`-`0x403158` falls back to the hard-coded password
`duleking` for `runos_password` (strings `/tmp/tmpchpw`, `chpasswd -m < %s > /dev/null`); the model
check can be switched off through NVRAM.

## Proof of Concept

Scripts are in `poc/`; run them from the report directory (server paths abbreviated as `$FW`).

1. Unpack the firmware: `python3 -I poc/unpack.py "$FW" _work` -> `_work/rootfs`, `_work/initramfs.cpio`;
   `mkdir -p _work/img && cp "$FW" _work/img/vendor.trx`.
2. Forge update images: `python3 -I poc/forge.py _work/img/vendor.trx _work/img`.
   `attacker-image.trx` is built from scratch: a valid 64-byte header (`ih_name=S2100_4GP_2F_V1`,
   `ih_size=0x200000`) and 2 MiB of attacker text (`ATTACKER-PAYLOAD-…`), no vendor byte at all;
   `ih_hcrc`/`ih_dcrc` are just `zlib.crc32`. The same script builds the negative controls
   (`vendor-corrupted.trx`: one payload byte flipped, CRC not restamped; `attacker-image-small.trx`:
   1 MiB, below the size floor).
3. Run the unmodified vendor flasher on the images:
   `bash poc/run_emu.sh _work/rootfs _work/img poc/logs` (Level 2) and
   `python3 -I poc/run_fullsystem.py _work/initramfs.cpio poc/logs/fullsystem _work/img/vendor.trx
   _work/img/attacker-image.trx _work/img/attacker-image-othermodel.trx _work/img/vendor-corrupted.trx
   | tee poc/logs/fullsystem_transcript.txt` (Level 1).

The attacker image (sha256 `fdf0a7ee5a5dfc8a04d0895a0f0b5d4dadbbeb05e6e0cc10df8e29bdae44fc98`) passes
both gates exactly like the vendor image: the flasher logs `file name=/tmp/linux.trx
image_size=0x200040 upgrade_status=0`, prints `upgrade_percent=0% offset=0x0` and starts erasing the
"Image" partition, while the flipped-byte control is rejected with `crc check failed.`.

## Impact

An accepted image is written verbatim to the "Image" partition and booted after the reboot, so the
attacker controls kernel and rootfs of the switch: permanent backdoor, interception or manipulation
of traffic on all ports and VLANs, capture of management and network credentials, a foothold for
attacks on the management network, and denial of service (a corrupt but CRC-valid image bricks the
device). The malicious firmware is a full OS replacement, so it survives password changes and is
indistinguishable from an official update to the administrator.

## Suggested Remediation

1. Sign every release image with an offline vendor key (e.g. Ed25519 / RSA-PSS / ECDSA P-256, or a
   U-Boot FIT with signed hashes) and verify the signature with a public key kept in the boot loader
   partition inside `runos_upgrade` **before** the first `MEMERASE`; refuse unsigned images.
2. Make the model check unconditional (no `product_model_check` NVRAM switch), add a minimum-version
   check to prevent downgrades, and fail closed when `/dev/nvram` is unavailable.
3. Fetch updates only over an authenticated TLS channel, fix the `fclose(NULL)` crash, and remove the
   factory and hard-coded credentials (`admin`/`admin`, `duleking`, empty `root` hash).

## Emulation Verification

Dynamic confirmation used the unmodified vendor `runos_upgrade` binary at two levels; logs are in `poc/logs/`.

**Level 1 - full-system QEMU** (`qemu-system-mips` 10.2.1, `-M malta -cpu 24Kf -m 256`, kernel
`vmlinux-4.19.0-21-4kc-malta`, the vendor initramfs as initrd with `rdinit=/lab/init` and
`poc/guest-poc-init.sh` as PID 1). The guest test harness bind-mounts `/proc/mtd`
(`mtd6: 01000000 00040000 "Image"`) and provides a 16 MiB `/dev/mtd6` test file before executing
`/runos/bin/runos_upgrade /tmp/linux.trx` natively on each image. Serial console output is recorded
in `poc/logs/fullsystem_transcript.txt`:

![image](image/4_emulation.png)

**Level 2 - qemu-user** (`qemu-mips` 10.2.1 running the static `runos_upgrade` in a bubblewrap sandbox
with a tmpfs root containing qemu, the vendor binary and the test image):
`bash poc/run_emu.sh _work/rootfs _work/img poc/logs` produced `poc/logs/emu_user_log.txt` and
`poc/logs/emu_user_strace.txt`.

![image](image/5_emulation.png)

| Image | Expected result | Observed result |
|---|---|---|
| `vendor.trx` (reference) | accepted | accepted, erase step reached, exit 255 |
| `attacker-image.trx` | accepted | **accepted**, same log lines as the vendor image, erase step reached |
| `attacker-image-othermodel.trx` (`ih_name=OTHER_MODEL_X`) | model gate skipped without NVRAM | **accepted**, no ProductID error |
| `vendor-corrupted.trx` | body CRC mismatch | rejected: `crc check failed.`, nothing flashed |
| `attacker-image-small.trx` | below size floor | rejected: `crc check failed.` (Level 2) |

The syscall trace of the PoC run captures the full decision path: `read()` of 256 header bytes,
`open("/dev/nvram") = -1` (model-name check skipped), `mmap(NULL,2097216,PROT_READ,…)` for the CRC
pass, `open("/dev/mtd6",O_RDWR) = 6`, and `ioctl(6,0x80084d02,…)` (`MEMERASE` on the "Image"
partition). Separately, the vendor rejection path was observed to fail with `Segmentation fault`
(exit 139) due to the `fclose(NULL)` call.

## References

- Firmware URL: https://ftp.assmann.com/pub/DN-/DN-651154___4016032490203/DN-651154_firmware_mul_Firmware%20V3.0.6.1_20260616.trx
- Firmware ID: B06-26
- Evidence: `poc/` (scripts, `poc/logs/`, `runos_upgrade_disasm.txt`, `static_evidence.txt`),
  `emulation_evidence/` (full-system HTTPS and login-page captures).
