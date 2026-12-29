# Cambium cnMatrix EX — Hardcoded password on hidden CLI command `boot allow_dev_key` switches the firmware-signing trust anchor to a developer certificate

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798: Use of Hard-coded Credentials (secondary: CWE-295 Improper Certificate Validation) |
| CVSS 3.1 | 6.6 `CVSS:3.1/AV:N/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H` (assumptions in Impact) |
| Affected firmware | `cnMatrix-EXTX-5.0.3-r4.tar.gz` (cnMatrix EX, version 5.0.3-r4) |
| SHA-256 | `44cec820aac9481359a12220780297cab5d2a8911c8663d22459f11aa1457e07` |
| Vendor | Cambium Networks |
| Firmware ID | B11-07 |
| Report date | 2026-12-28 |

## Summary

cnMatrix EX switches verify every firmware image with RSA-4096/SHA-256 against the public key stored in
`/etc/image.crt` (a symlink to the official signing certificate). The main daemon `ISS.exe` contains an
undocumented CLI command, `boot allow_dev_key`, whose only protection is a hardcoded password
(`go-cnMatrix`) that can be read out of the binary. A CLI user who enters it causes `ISS.exe` to delete
`/etc/image.crt` and re-create it as a symlink to `/etc/developer.crt`, a second certificate bundle that
ships with the firmware and additionally contains the *developer* image-signing certificate. From then on
the updater accepts images signed by **either** key. The production "official signature only" policy can
therefore be turned off on any device with a hard-coded, device-independent secret; whoever holds the
developer private key can install arbitrary (e.g. back-doored or downgraded) images on production units.

## Vulnerability Details

All offsets are virtual addresses in `usr/bin/ISS.exe` of the initramfs (ARM EABI5, `ET_EXEC`, glibc 2.15;
`.symtab` is stripped but `.dynsym` keeps 107,526 symbols, the names below are taken from it).

**Trust anchor.** `/etc/image.crt -> official.crt`; `official.crt` holds one self-signed RSA-4096
certificate, `CN=cnMatrix Official Image Signing Certificate`; `developer.crt` holds that same certificate
plus `CN=cnMatrix Developer Image Signing Certificate` (a different RSA-4096 key). `agentImageUnpack`
(`0x01ac8e48`, 3,856 B) opens `/etc/image.crt`, reads up to two certificates from the same BIO
(`PEM_read_bio_X509` at `0x01ac9068` / `0x01ac9100`, `X509_get_pubkey` at `0x01ac9084` / `0x01ac911c`) and
tries `verifyImageFileSignature(path, pkey, sig, siglen)` (`0x01ac9d58`, 620 B: `stat`, `EVP_DigestVerifyInit`
with `EVP_sha256`, `FileRead` loop with `EVP_DigestUpdate`, `EVP_DigestVerifyFinal == 1`) first with key #1
(`0x01ac9ad8`) and, if that fails and a second certificate was found, with key #2 (`0x01ac9b14`). Only on
success is the verified file renamed to `/tmp/unpackedAgentImage` (`0x01ac9b88`) and later flashed to the
`Agent-2` UBI volume by `ubiVolumeUpdate` (`0x01ac7ac0`). Verification itself is fail-closed.

**The hidden command.** `cli_cust_boot_allow_dev_key` (`0x01b2f548`, 316 B) is dispatched from the CLI
parser `mmi_action_procedure` (`0x008349d0`): `0x00845104..0x00845118` calls it with flag 1 for
`boot allow_dev_key`, `0x00845120..0x00845134` with flag 0 for `no boot allow_dev_key` (strings at
`0x027a5e24` / `0x027a5e3b`, help text "boot Modify system boot parameters | allow_dev_key set variable
dev_key | <CR>" at `0x027ec6a5`). The handler prompts for a password and compares it with a string constant:

![image](image/1.png)

- `0x01b2f588`: `CliReadPassword("%% Password: ", buf, 0x200)`; any other result than 0, **and** a wrong
  password, print `%% Permission denied` and return (`0x01b2f5a0`, `0x01b2f5d0`).
- `0x01b2f5c0`: `strcmp(buf, "go-cnMatrix")` — the literal `0x02b27a3c` (file offset `0x02b17a3c`) is
  hard-coded and not derived from the device; a second copy sits at `0x028b8118`.
- `0x01b2f608`: `unlink("/etc/image.crt")`, then `symlink("/etc/developer.crt", "/etc/image.crt")`
  (`0x01b2f624`) or `symlink("/etc/official.crt", "/etc/image.crt")` when the flag is 0 (`0x01b2f638`).

![image](image/2.png)

![image](image/5.png)

The symlink lives in the RAM initramfs and reverts to `official.crt` on the next boot, but the switch
persists long enough to install an image in the same session. The shipped `image.sign` is a raw 512-byte
RSA-4096 PKCS#1 v1.5 / SHA-256 signature over the whole `.img` member; it validates with the official key
and does not validate with the developer key, i.e. the two certificates are independent trust roots.

## Proof of Concept

On a device with CLI access (console, SSH or Telnet):

1. `boot allow_dev_key` → prompt `%% Password:` → enter `go-cnMatrix`.
2. The trust anchor is now `/etc/developer.crt` (two certificates), e.g. `ls -l /etc/image.crt` from a
   device shell; the symlink lives in the RAM initramfs and reverts at the next boot.
3. Install any package whose image is signed with the *developer* key through the normal update paths (CLI
   `copy tftp://…`, Web upgrade page, cnMaestro or USB — entry points as listed in the original analysis);
   `agentImageUnpack` now accepts it. `no boot allow_dev_key` plus the same password restores `official.crt`.

`poc/emu/` reproduces steps 1 and 2 and the verifier behaviour with the unmodified vendor code under
`qemu-arm` (see next section); `poc/evidence/` holds the raw outputs.

## Emulation Verification

**Level 1 — full-system QEMU (attempted, not usable here).** `emu_boot_probe.py --rootfs … --probe "GET /"`
returns `outcome: NoWebDaemon` for this rootfs (arch `armel`, glibc; `ISS.exe` is not a recognised web
daemon). Booting the unmodified vendor initramfs manually
(`qemu-system-arm -M virt -cpu cortex-a15 -m 512 -kernel vmlinuz-6.1.0-50-armmp -initrd rootfs.cpio
-append "console=ttyAMA0 rdinit=/sbin/init"`) runs `/etc/init.sh`, but `ISS.exe` stops in platform
initialisation (`Platform init failed`, `unable to open /dev/watchdog`) because the Marvell Prestera
switch hardware is not emulated; no CLI prompt ever appears.

**Level 2 — qemu-arm, vendor code (confirmed).** A scratch copy of `ISS.exe` is run in a chroot jail whose
`/etc` is the firmware's own `/etc`; only the I/O plumbing is redirected (ELF entry, two literal-pool
words and the body of `CliReadPassword`, 237 bytes in total — the handler at `0x01b2f548` is byte-identical)
so that the password is read from stdin; `strcmp`, `unlink` and `symlink` are the vendor's real `libc-2.15.so`.

![image](image/3_emulation.png)

The vendor verifier was then driven the same way (`poc/emu/run_verify.sh`): the driver loads the
certificates exactly like `agentImageUnpack` and calls the unmodified `verifyImageFileSignature`
(OpenSSL 1.1 is statically linked in `ISS.exe`). Because the developer *private* key is not in the firmware,
a throw-away RSA-4096 key with the same subject CN stands in for it in the last two scenarios.

![image](image/4_emulation.png)

| Scenario | `/etc/image.crt` | Image | `image.sign` by | key #1 | key #2 |
|---|---|---|---|---|---|
| `shipped_official` | `official.crt` (default) | shipped | official key | **1** | — |
| `shipped_devbundle` | `developer.crt` (after the command) | shipped | official key | **1** | 0 |
| `tampered_vs_official` | `official.crt` | last byte flipped | official key | 0 | — |
| `tampered_signed_by_2nd_key` | official + test certificate | last byte flipped | test key | 0 | **1** |
| `untampered_testsig_vs_official` | `official.crt` | shipped | test key | 0 | — |

`1` = accepted by `verifyImageFileSignature`. With the default anchor only the official key is accepted and a
modified image is rejected; once the anchor carries two certificates, an image signed by the second key
is accepted.

Not exercised: the complete upgrade (`agentImageUnpack` → `ubiVolumeUpdate`) inside a running system, the
real developer key, and the CLI command through the live parser (the handler was entered directly because
`ISS.exe` needs the switch ASIC to start).

## Impact

The device-side guarantee "only images signed by the Cambium production key are installed" can be disabled
from the CLI with a password that is identical on every unit and recoverable from the firmware image. A
holder of the developer signing key (which must exist outside the production devices, e.g. in engineering
builds) can install arbitrary code on production switches — persistent, boot-level compromise of the whole
device (C/I/A high). The CVSS vector assumes the command needs privileged CLI access (`PR:H`); its level
could not be confirmed from the command-tree data, and with a read-only account it would be `7.9`. `AC:H`
reflects that a developer-signed image is required. The hardcoded password does not depend on the device, so
it cannot be rotated per unit and is shared by every product built from this code base.

## Suggested Remediation

1. Remove `boot allow_dev_key` and `/etc/developer.crt` from production firmware (or compile them only into
   engineering builds); keep the trust anchor immutable and limited to the official signing certificate.
2. Never gate a security-relevant function with a hardcoded password; if a support function is required,
   bind it to per-device credentials and an auditable, authenticated API.
3. Add anti-rollback (monotonic version / security counter) and have the updater log and alert whenever the
   trust anchor is not the built-in official certificate.

## Verification notes

- Re-extracted the firmware with a stdlib-only script: tar.gz → `manifest.mf` (134 B), `image.sign` (512 B),
  `cnMatrix-EXTX-5.0.3-r4.img` (36,339,948 B, uImage `5.0.3-r4`) → zImage gzip at `0x6898` → gzip at
  `kern.out+7668004` → cpio newc (90,810,368 B). All offsets and function sizes of the original report
  (`analysis_batch_11/runs/B11-07`) were confirmed with capstone on the real binary.
- Corrections to the original report: (1) `0x00845810` is not a command-registration table but a literal-pool
  word of the CLI dispatcher `mmi_action_procedure`; the two call sites are `0x00845118` / `0x00845134`.
  (2) The handler uses the literal `0x02b27a3c`; `0x028b8118` is a second copy in other CLI code. (3) Function
  names come from `.dynsym`, not from inference. (4) `verifyImageFileSignature` takes
  `(path, pkey, sig, siglen)` and its OpenSSL is statically linked into `ISS.exe`. (5) `0x27a5e29` /
  `0x27a5e40` are the `allow_dev_key` tokens; the command strings start at `0x027a5e24` / `0x027a5e3b`.
- Not re-verified here (out of scope for this report): `fw_dl` TLS option, the `/tmp` TOCTOU window and the
  absence of anti-rollback described as I2/I3 in the original report. Incidental, not assessed: `/etc/passwd`
  has empty password fields for `root` and `user`.
- Emulation deviations from a real device: Debian 6.1 `virt` kernel instead of the vendor 4.4.52 kernel; no
  Prestera hardware, UBI or `/persist`; three CLI I/O helpers replaced by stdin/stdout stubs; `OPENSSL_init_crypto`
  called by the driver; the image placed on a tmpfs because the vendor glibc-2.15 `stat()` fails with
  `EOVERFLOW` on this host's 64-bit inode numbers (a host artefact); a test key instead of the developer key.

## References

- Firmware URL: https://download.discomp.cz/Cambium/firmware/cnMatrix-EXTX-5.0.3-r4.tar.gz (mirror recorded in the queue entry)
- Firmware ID: B11-07
- CWE-798: https://cwe.mitre.org/data/definitions/798.html
- Static analysis: `analysis_batch_11/runs/B11-07/report.md`; emulation guide: `tools/emu/EMULATION_GUIDE.md`
