# Akuvox E12S — Firmware updater has no signature verification: an unsigned, attacker-built image passes with only a keyless XOR "checksum"

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (network delivery via the plaintext provisioning/update channels, AC:H because the attacker must control or intercept that channel; the Web-upload route needs an admin session) |
| Affected firmware | `E12 V1.0 Firmware.rar` → `E12 V1.0/12.30.2.102.rom` (RomVersion 12.30.2.102) |
| SHA-256 | rar `df337f5819ab6a9f85cb524ecb51b75da324aff0d01b45650b134768fd33457c`; rom `c49d69cd8036c2b320d936e19b4fd1e109557843d3fc6e3f771acfa9591f55c8` |
| Vendor | Akuvox |
| Firmware ID | B03-30 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The Akuvox E12S firmware updater accepts unsigned `MORR` images protected only by keyless 32-bit XOR checksums and a fixed, publicly extractable header obfuscation. An attacker who can supply or intercept an update image can install attacker-built firmware that runs with root privileges, enabling persistent full device compromise. Dynamic testing with the unmodified vendor updater confirmed that a forged image with recomputed XOR checksums is accepted and rejected only when a checksum is left stale.

- **Affected Product & Firmware:** Akuvox E12S, E12 V1.0 Firmware `12.30.2.102` (`12.30.2.102.rom`).
- **Vulnerability Type & CWE:** CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-923 for plaintext HTTP/TFTP update downloads. CVSS 3.1: 8.1 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/app/bin/upgrader` and `/app/bin/upgradetool` image verification function at VA `0x405024`.
- **Attack Vector & Preconditions:** Network delivery via on-path control of HTTP/TFTP Autoprovision downloads, a malicious/compromised update server, or Web UI upload with an admin session.
- **Confirmed Impact:** Acceptance and execution of attacker-built firmware as root, full persistent compromise of u-boot/kernel/rootfs/appfs, exposure of stored SIP/802.1X/LDAP/RFID/Wiegand credentials, and forced reboot on rejected images.

## Summary

Every firmware update path of the Akuvox E12S door phone (Web upload, Autoprovision URL download, cloud push,
SD recovery) ends in the vendor updater (`/app/bin/upgrader`, same code as `/app/bin/upgradetool`). Before
erasing and writing the flash partitions the updater checks only four things on the `MORR` update image: a
magic, `device_id == 12`, `process_type`, and two "checksums" that are plain XORs of 32-bit words. No
cryptographic signature, MAC or keyed hash exists anywhere in the chain (updater, libservlets, u-boot, image
format). An attacker who can supply an image — on-path for the HTTP/TFTP Autoprovision download, a malicious or
compromised update server, or an admin session on the Web UI — can therefore install arbitrary firmware that
is accepted as genuine and executed as root after the reboot (CWE-347). This was confirmed dynamically: the
unmodified vendor updater, running in the emulated vendor userland, accepted an image whose appfs partition we
rebuilt with an injected start-up line, and only rejected it when the XOR value was left stale.

## Vulnerability Details

**Image format.** `12.30.2.102.rom` is a `MORR` container: 0x80-byte header, partition table at 0x8C
(5 × 44-byte `TAPR` entries), payloads from 0x168 (u-boot 0x33D6C, logo 0x5FA38, kernel uImage 0x1D0768,
rootfs squashfs 0x1D9000, appfs squashfs 0x8FC000). There is no signature, key or certificate field in it.

**Verifier.** `/app/bin/upgradetool` (ELF32 MIPS32r2 LE, static, stripped; VA = file offset + 0x400000), check
function at VA `0x405024` (source name `UpgraderControl.cpp`, string at file 0x40284):

1. `0x4050E4` — `lw $a1,($s0)` must equal `0x52524F4D` ("MORR"), else `"Wrong Magic:%x"` (file 0x406F0).
2. `0x4050F4–0x405114` — header "checksum": `acc = 0; for (w = rom+0x0C .. rom+0x8C; w += 4) acc ^= *w;`
   compared with `header[0x08]`, else `"nCheckSum Fail %X calc:%X"` (file 0x40700).
3. `0x405118–0x405190` — header fields are de-obfuscated in place by `0x4025B0`: byte substitution through a
   fixed S-box that is stored in the binary (VA `0x49BC40`) followed by a rotate-left by `header[0x7C] % 0x5C`.
   This is obfuscation, not integrity: the table is in the firmware image and the rotation amount is in the image.
4. `0x4051D8` — decoded `device_id` (header+0x18) must be 12, else `"device id error:%d"` (file 0x4079C).
5. `0x4051F4–0x405230` — whole-image "checksum": `acc = 0; for (w = rom+0x8C .. rom+0x8C+rom_size; w += 4) acc ^= *w;`
   compared with `header[0x28]`, else `"nRomCheckSum:%#x old:%#x"` (file 0x407BC).
6. `0x405244` — `process_type == 1` → parse the `TAPR` table and flag every partition for flashing without version
   comparison (`0x404F1C`). For `process_type != 1`, the branch at `0x404F34` compares the ROM version string with
   the running one and returns 1 when they differ (so the caller runs `reboot -f` without flashing); only an
   identical version returns 0. The decoded vendor header has `rom_type = 0`, `process_type = 1`,
   `partition_num = 5`, `device_id = 12`, and `oem_id = 0x1F`.

![image](image/1.png)

![image](image/2.png)

For the vendor image these values are `header_sum = 0x084EBFE1` and `body_sum = 0x7E04C8D3` over 3,466,234 words;
`poc/romtool.py parse` reproduces both. Both are keyless, so anyone who changes one byte can recompute them.

**Nothing else protects the write.** The caller (`0x405A2C`) flashes when the check returns 0 and otherwise runs
`system("reboot -f")`. With `process_type == 1` (the value in the vendor image, chosen freely by an attacker)
every partition is flagged for flashing without any version comparison (`0x404F1C`), and the flash loop hands
`rom + record->offset` / `record->size` straight to the mtd writer (`0x405580–0x405598`): no per-partition hash,
no second check. The two extra `TAPR` words (+0x08, +0x24) are not CRC32s of the partition data and are never
read by the updater.

![image](image/3.png)

Supporting static facts: `upgradetool` and
`upgrader` contain no RSA/ECDSA/SHA/HMAC/OpenSSL/signature strings and do not link `libcrypto`; the only
signature-related code in the rootfs belongs to `ssh`/`libcrypto`/`libssl`, which are not on the update path;
`factory/Cert` holds only HTTPS and SIP-TLS certificates; u-boot only prints the standard uImage CRC32 strings.
`/app/scripts/app.sh`, `/app/bin/autop` (`Config.Firmware.Url`, http(s)/`tftp://`, extension check only),
`/app/bin/dclient` (cloud push, reverse SSH tunnel with `StrictHostKeyChecking=no`) and `libservlets.so`
(`InvokeUpgrader` → `system("/app/bin/upgrader &")`, log string "begin upgrade from srvlet despite the ROM
file check result") all rely on the same updater.

## Proof of Concept

All steps are offline (no device is touched); scripts are in `poc/` and were re-run from that directory.

1. Unpack (read-only): `7z x "E12 V1.0 Firmware.rar"`, then `unsquashfs -offset 2506868` → `rootfs/` and
   `unsquashfs -offset 4444276` → `app/` (mounted as `/app` by the vendor rcS).
2. `python3 poc/romtool.py parse "12.30.2.102.rom"` → both XOR values `MATCH`.
3. `python3 poc/forge.py "12.30.2.102.rom" app out/` rebuilds the appfs with `mksquashfs -comp xz -b 131072`
   after inserting three lines behind the shebang of `scripts/app.sh` (a log line on the console and a marker
   file), replaces partition 5, fixes `TAPR[4].size` (0x13C+0x20) and `rom_size` (0x24), then stores the body XOR
   in `header[0x28]` **and only then** the header XOR in `header[0x08]` (0x28 is inside the header range).
   Output `out/forged.rom` (13,860,980 bytes, sha256 `c210e0e2c816448571aba7fffa22366fda9ea9c3d2e8aa3adc8d7432c962d6e7`,
   reproducible), plus the controls `tampered_body.rom` (same body, stored XOR not updated) and `tampered.rom`.
4. User-mode verification — vendor updater under qemu-user (no key, no device):
   `ROOTFS=rootfs APP=app bash poc/emu/l2_run.sh out/forged.rom log` runs the unmodified
   `/app/bin/upgradetool /tmp/poc.rom` with `qemu-mipsel` in a bubblewrap jail whose `/` is the vendor rootfs.

   | image | vendor output |
   |---|---|
   | vendor `12.30.2.102.rom` | `check sum` → `check process_type` → `open /dev/mtd0..5 fail` (no flash in the jail) |
   | `forged.rom` | identical: accepted, partition 5 listed with the attacker size 9416704, flash stage entered |
   | `tampered_body.rom` | `nRomCheckSum:0x2eb22365 old:0x7e04c8d3` → rejected, `reboot -f` |
   | `tampered.rom` | `nCheckSum Fail 84EBFE1 calc:84E4FE1` → rejected |

5. Full-system verification — the same test inside the booted vendor userland (see Emulation Verification below).

## Impact

An attacker who can deliver an update image gets persistent full control of the device: the image replaces
u-boot, kernel, rootfs and appfs, so any backdoor runs as root on every boot (shown in emulation). A compromised
door phone can hand out the SIP / 802.1X / LDAP / RFID / Wiegand configuration stored on it, relay door and
relay control, and be reached remotely. A rejected image additionally forces a reboot of the device
(`system("reboot -f")` in the caller). Delivery needs control of or a position on the update channel:
Autoprovision downloads over plain HTTP/TFTP, the cloud push (`dclient`), or an admin session on the Web upload.

## Suggested Remediation

1. Sign the `MORR` image (e.g. RSA-3072/ECDSA P-256 over a SHA-256 digest of the header and all partitions) with
   an offline vendor key and verify the signature in `/app/bin/upgrader`/`upgradetool` before any erase, with the
   public key stored in the rootfs (and ideally in u-boot for the SD recovery path).
2. Reject images whose version is lower than the running one (store an anti-rollback counter in the u-boot env).
3. Fetch updates only over TLS with certificate validation (no `tftp://`), and pin the host key of the cloud tunnel.

## Emulation Verification

**Scope: full_system (primary) and user_mode.** Architecture: mipsel (MIPS32r2 LE, uClibc). Testing ran the unmodified vendor updater binary against original, forged, and tampered images.

*Boot setup.* The unmodified vendor userland was booted on `qemu-system-mipsel -M malta -cpu 24Kf -m 384` (QEMU 10.2.1) with the Debian `vmlinux-4.19.0-21-4kc-malta` kernel and an initramfs assembled from the vendor rootfs and appfs squashfs trees. The init script bind-mounts `/etc` and `/app` read-only and executes the vendor `/sbin/init` chain (inittab → rcS → pmonitor → lighttpd). The vendor web UI responded on ports 80 and 443 with `Server: EasyHttpServer`: `GET /` and `GET /fcgi/do?id=1` returned HTTP 200 (467-byte index and the "Door Phone" login page).

*Updater test.* Once lighttpd listened, the guest test script (`poc/emu/l1_run.py`, guest side `poc/emu/lab/test`) ran the unmodified `/app/bin/upgradetool <image>` in a chroot of the guest root whose private `/proc` contained a stand-in `mtd` partition table derived from the u-boot `mtdparts` string. Guest command: `chroot /tmp/jail /app/bin/upgradetool /lab/forged.rom`.

![image](image/4_emulation.png)

*Observed result:* the forged image printed `rom_type:0 process_type:0x1 partition_num:0x5 device_id:12`, passed `check device id`, `check sum`, and `check process_type`, listed partition 5 with attacker size `9416704`, and entered the flash stage, printing `open /dev/mtd0..5 fail` followed by `rebooted ..` and rebooting the guest at 28.08 s. The original vendor image produced the same acceptance sequence (`00_orig_upgradetool` run). The `tampered_body.rom` control was rejected with `nRomCheckSum:0x2eb22365 old:0x7e04c8d3` and forced a reboot; `tampered.rom` was rejected with `nCheckSum Fail 84EBFE1 calc:84E4FE1`.

![image](image/5_emulation.png)

*Execution of forged appfs content:* booting the VM with the forged appfs tree as `/app` (`03_boot_forged_appfs`) brought up lighttpd on ports 80/443 and fcgiserver on port 9000, and the console printed `LAB-B03-30 FORGED-APPFS: line from the attacker-built partition executed (uid 0, uptime 8s)`. The same updater acceptance and rejection results were reproduced in user-mode QEMU (`qemu-mipsel` in a bubblewrap jail, `poc/emu/l2_run.sh`).

| Claim | Static evidence | Dynamic result |
|---|---|---|
| Only magic, XOR(header), device_id, XOR(body), process_type are checked | VA 0x405024 | Yes: forged image with recomputed XOR values accepted (full-system and user-mode runs) |
| XOR values are keyless and sufficient | 0x4050F4, 0x4051F4 | Yes: same body rejected with stale value (`nRomCheckSum`), accepted after recomputation |
| No anti-rollback / no per-partition verification with `process_type == 1` | 0x404F1C, 0x405594 | Yes: all 5 partitions flagged and partition writes attempted in sequence |
| Forged content runs as root after update | Injected `app.sh` start-up line | Yes: injected command executed with `uid 0` when the forged appfs tree booted as `/app` |

## References

- Firmware URL: https://data.nag.wiki/Akuvox/E12S/Firmwar%26Software/E12%20V1.0%20Firmware.rar
- Firmware ID: B03-30
- Vendor: Akuvox E12S, firmware 12.30.2.102 (changelog PDF inside the archive)
