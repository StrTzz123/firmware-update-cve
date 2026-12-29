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
6. `0x405244` — `process_type == 1` → parse the `TAPR` table; other values compare the ROM version string with
   the running one (see Verification notes).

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

Supporting facts (re-checked, see `emulation_evidence/glm_pass/host/static_recheck.txt`): `upgradetool` and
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
4. Level 2 — vendor updater under qemu-user (no key, no device):
   `ROOTFS=rootfs APP=app bash poc/emu/l2_run.sh out/forged.rom log` runs the unmodified
   `/app/bin/upgradetool /tmp/poc.rom` with `qemu-mipsel` in a bubblewrap jail whose `/` is the vendor rootfs.

   | image | vendor output |
   |---|---|
   | vendor `12.30.2.102.rom` | `check sum` → `check process_type` → `open /dev/mtd0..5 fail` (no flash in the jail) |
   | `forged.rom` | identical: accepted, partition 5 listed with the attacker size 9416704, flash stage entered |
   | `tampered_body.rom` | `nRomCheckSum:0x2eb22365 old:0x7e04c8d3` → rejected, `reboot -f` |
   | `tampered.rom` | `nCheckSum Fail 84EBFE1 calc:84E4FE1` → rejected |

5. Level 1 — same test inside the fully booted vendor system, see below.

## Emulation Verification

**Level: full_system (primary) + user_mode.** Arch mipsel (MIPS32r2 LE, uClibc).

*Boot.* The vendor kernel (Ingenic T30, 3.10.14) has no matching QEMU machine, so the unmodified vendor userland
was booted on `qemu-system-mipsel -M malta -cpu 24Kf -m 384` (QEMU 10.2.1) with the Debian
`vmlinux-4.19.0-21-4kc-malta` kernel and an initramfs made of both squashfs trees. The lab init only binds `/etc`
and `/app` read-only and then executes the vendor `/sbin/init` (vendor inittab → rcS → pmonitor → lighttpd).
An earlier run of the same set-up (`emulation_evidence/README_run.md`) already showed the vendor web UI:
`GET /` and `GET /fcgi/do?id=1` return HTTP 200 (467-byte index and the "Door Phone" login page) on ports 80 and
443 with `Server: EasyHttpServer`.

*Updater test.* Once lighttpd listens, the guest script runs the unmodified `/app/bin/upgradetool <image>`
(`poc/emu/l1_run.py`, guest side `poc/emu/lab/test`). The emulated kernel has no MTD (no `/proc/mtd`, no
`/dev/mtd*`; without the file the updater crashes before checking), so the updater is started in a chroot that is
a bind of the guest root with a private `/proc` holding only a stand-in `mtd` table copied from the u-boot
`mtdparts` string. Command (guest): `chroot /tmp/jail /app/bin/upgradetool /lab/forged.rom`.

![image](image/4_emulation.png)

*Result:* the forged image passes `check device id`, `check sum` and `check process_type`, partition 5 is listed
with the attacker-built size, and the updater enters the flash stage (`open /dev/mtd0..5 fail` because nothing is
emulated there, then `rebooted ..` and the guest really reboots at 28.08 s). The vendor image behaves exactly the
same (run `00_orig_upgradetool`); the tampered control is rejected and the updater forces a reboot.

![image](image/5_emulation.png)

*What the forged image does after flashing:* booting the VM with the forged appfs tree as `/app` (run
`03_boot_forged_appfs`) gives a normally working system (lighttpd 80/443, fcgiserver 9000) and the console shows
`LAB-B03-30 FORGED-APPFS: line from the attacker-built partition executed (uid 0, uptime 8s)`.

| Claim | Static evidence | Dynamic result |
|---|---|---|
| Only magic, XOR(header), device_id, XOR(body), process_type are checked | VA 0x405024 | yes: forged image with recomputed XOR values accepted (L1 + L2) |
| XOR values are keyless and sufficient | 0x4050F4, 0x4051F4 | yes: same body rejected with stale value (`nRomCheckSum`), accepted after restamp |
| No anti-rollback / no per-partition verification | 0x404F1C, 0x405594 | partially: all 5 partitions flagged, write attempted for each |
| Forged content runs as root after update | — | yes in emulation (injected line, uid 0), using the forged tree as `/app` |

**Not verified:** the actual erase/write to NOR and the boot from flashed flash (no MTD emulation; `/app/bin/upgrader`,
which reads the image from shared memory, and the Web/autop/dclient delivery paths were not executed — `upgradetool`
file mode was used instead); vendor kernel and hardware drivers; vendor Web credentials. Raw logs:
`emulation_evidence/glm_pass/l1/*/{lab.log,console.log}`, `emulation_evidence/glm_pass/l2/*.log`.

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

## References

- Firmware URL: https://data.nag.wiki/Akuvox/E12S/Firmwar%26Software/E12%20V1.0%20Firmware.rar
- Firmware ID: B03-30
- Vendor: Akuvox E12S, firmware 12.30.2.102 (changelog PDF inside the archive)

## Verification notes

Re-verified against the real files (re-extracted into scratch, deleted afterwards): the `.rom` layout and the five
`TAPR` offsets/sizes, every string offset and VA quoted above (capstone 5.0.6 disassembly in
`emulation_evidence/glm_pass/host/`), both XOR values, and the decoded header (rom_type 0, process_type 1,
partition_num 5, device_id 12, oem_id 0x1F). Differences from `state/batch_03_reports/B03-30/report.md`:
(1) the report says both `process_type` branches return 0 and continue to flash — actually the `process_type != 1`
branch returns 1 when the ROM version differs from the running version and the caller then runs `reboot -f` without
flashing; only an identical version returns 0. The vendor image (and any attacker image) uses `process_type = 1`,
so this does not weaken the finding. (2) The "no anti-downgrade" issue is sharper than stated: the `strcmp`
version comparison is only reached when `process_type != 1`; with the value 1 every partition is flashed
unconditionally. (3) The two `TAPR` words +0x08/+0x24 are not CRC32 of the partition data (checked) and are not
read by the updater. (4) The queue entry carries the plaintext download channel as the first hit; this report is
centred on the missing signature verification (verdict NO_VERIFY), which is what makes that channel dangerous.
