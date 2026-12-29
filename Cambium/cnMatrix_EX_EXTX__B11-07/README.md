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

## CVE Submission Summary

Cambium cnMatrix EX switches ship a hidden CLI command, `boot allow_dev_key`, protected only by a device-independent hardcoded password (`go-cnMatrix`) that switches the firmware-signing trust anchor from the official certificate to a bundled developer certificate. User-mode execution of the unmodified vendor handler and signature verifier under `qemu-arm` confirmed that the password enables the developer trust anchor and that images signed by a second certificate in that bundle are subsequently accepted.

- **Affected Product & Firmware**: Cambium cnMatrix EX (EXTX), firmware `cnMatrix-EXTX-5.0.3-r4.tar.gz` (5.0.3-r4), SHA-256 `44cec820aac9481359a12220780297cab5d2a8911c8663d22459f11aa1457e07`.
- **Vulnerability Type & CWE**: CWE-798 (Use of Hard-coded Credentials, primary) and CWE-295 (Improper Certificate Validation, secondary). CVSS 3.1: 6.6 (`CVSS:3.1/AV:N/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `ISS.exe` CLI handler `cli_cust_boot_allow_dev_key` (`0x01b2f548`) and trust-anchor verifier `agentImageUnpack` (`0x01ac8e48`) / `verifyImageFileSignature` (`0x01ac9d58`).
- **Attack Vector & Preconditions**: Network-adjacent or remote authenticated CLI access (SSH, Telnet, or console; assumed `PR:H`) plus knowledge of the firmware-extractable password and possession of an image signed by a trusted developer key.
- **Confirmed Impact**: Re-pointing `/etc/image.crt` to `/etc/developer.crt` disables the production official-only signing policy for the session, allowing installation of developer-signed firmware and persistent boot-level compromise.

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
dev_key | <CR>" at `0x027ec6a5`; command tokens at `0x27a5e29` / `0x27a5e40`). The handler prompts for a password and compares it with a string constant:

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
   `copy tftp://…`, Web upgrade page, cnMaestro or USB);
   `agentImageUnpack` now accepts it. `no boot allow_dev_key` plus the same password restores `official.crt`.

`poc/emu/` reproduces steps 1 and 2 and the verifier behaviour with the unmodified vendor code under
`qemu-arm` (see Emulation Verification); `poc/evidence/` holds the raw outputs.

## Impact

The device-side guarantee "only images signed by the Cambium production key are installed" can be disabled
from the CLI with a password that is identical on every unit and recoverable from the firmware image. A
holder of the developer signing key (which must exist outside the production devices, e.g. in engineering
builds) can install arbitrary code on production switches — persistent, boot-level compromise of the whole
device (C/I/A high). The CVSS vector conservatively assumes privileged CLI access (`PR:H`); if the command
is reachable from a lower-privileged read-only account, the score would be `7.9`. `AC:H`
reflects that a developer-signed image is required. The hardcoded password does not depend on the device, so
it cannot be rotated per unit and is shared by every product built from this code base.

## Suggested Remediation

1. Remove `boot allow_dev_key` and `/etc/developer.crt` from production firmware (or compile them only into
   engineering builds); keep the trust anchor immutable and limited to the official signing certificate.
2. Never gate a security-relevant function with a hardcoded password; if a support function is required,
   bind it to per-device credentials and an auditable, authenticated API.
3. Add anti-rollback (monotonic version / security counter) and have the updater log and alert whenever the
   trust anchor is not the built-in official certificate.

## Emulation Verification

**Vendor handler and signature verifier under `qemu-arm` (confirmed).** A scratch copy of `ISS.exe` is run
in a chroot jail whose `/etc` is the firmware's own `/etc`; only the I/O plumbing is redirected (ELF entry,
two literal-pool words and the body of `CliReadPassword`, 237 bytes in total — the handler at `0x01b2f548`
is byte-identical) so that the password is read from stdin; `strcmp`, `unlink` and `symlink` are the
vendor's real `libc-2.15.so`.

Executing the handler directly with a wrong password produced `%% Permission denied` and left
`/etc/image.crt -> official.crt` unchanged. Supplying `go-cnMatrix` for `boot allow_dev_key` executed the
vendor `unlink`/`symlink` path and switched `/etc/image.crt` to `/etc/developer.crt`; running
`no boot allow_dev_key` with the same password restored `/etc/image.crt -> /etc/official.crt`.

![image](image/3_emulation.png)

The vendor verifier was then driven the same way (`poc/emu/run_verify.sh`): the driver loads the
certificates exactly like `agentImageUnpack` and calls the unmodified `verifyImageFileSignature`
(OpenSSL 1.1 is statically linked in `ISS.exe`). Because the developer *private* key is not distributed in
the firmware, a throw-away RSA-4096 test key with the same subject CN stands in for it in the last two
scenarios.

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

## References

- Firmware URL: https://download.discomp.cz/Cambium/firmware/cnMatrix-EXTX-5.0.3-r4.tar.gz
- Firmware ID: B11-07
- CWE-798: https://cwe.mitre.org/data/definitions/798.html
- CWE-295: https://cwe.mitre.org/data/definitions/295.html
- Static analysis and user-mode verification performed on the vendor binary `usr/bin/ISS.exe` extracted from `cnMatrix-EXTX-5.0.3-r4.tar.gz`.
