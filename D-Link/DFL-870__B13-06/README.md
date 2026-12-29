# D-Link DFL-870 (NetDefendOS / Clavister cOS Core) — firmware signature verification is enforced only for package type 3, so an unsigned type-2 package installs an arbitrary firmware core, loader and boot menu

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (attacker holding an administrator session on the management interface) |
| Affected firmware | D-Link-DFL-870-2.27.32.05-upgrade.img (NetDefendOS 2.27.32, cOS Core 12.00.17) |
| SHA-256 | eb390905b38916c33ae71a652311c51c87d643f657517259384f116b17415fce |
| Vendor | D-Link (ODM platform: Clavister cOS Core) |
| Firmware ID | B13-06 |
| Report date | 2026-12-28 |

## CVE Submission Summary

The D-Link DFL-870 firmware verifier enforces its RSA-2048 signature check only on upgrade packages marked as type 3, accepting any other package type with a matching CRC alone. On D-Link devices, both the Web UI upgrade handler and the backup-restore handler pass any package accepted by this verifier directly to the flash installer, allowing unsigned type-2 packages to overwrite core boot files. Execution of the vendor's own verifier and installer under `qemu-i386` confirmed that an unsigned type-2 package is accepted and its entries written to flash.

- **Affected Product & Firmware**: D-Link DFL-870 (NetDefendOS 2.27.32, cOS Core 12.00.17), firmware `D-Link-DFL-870-2.27.32.05-upgrade.img` (SHA-256 `eb390905b38916c33ae71a652311c51c87d643f657517259384f116b17415fce`).
- **Vulnerability Type & CWE**: CWE-347 (Improper Verification of Cryptographic Signature); CWE-494 (Download of Code Without Integrity Check). CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `verify()` at VA `0x1075CBA0` (enforcement gate at `0x1075D7BD`) and `install()` at VA `0x1075D820` in `fwcore.cfx`, reached via the Web UI upgrade (`0x1018D517`) and backup-restore (`0x1015148E`) handlers.
- **Attack Vector & Preconditions**: Network-delivered crafted FPKG upgrade package (type 2 in TLV 2, valid CRC, no signature entry) uploaded through an authenticated administrator session or supplied to an administrator for installation.
- **Confirmed Impact**: Unsigned replacement of `fwcore.cfx`, `fwloader.cfx`, and `bootmenu.cfx` in flash, leading to persistent arbitrary code execution on the firewall after reboot with no boot-chain signature check.

## Summary

The DFL-870 upgrade image is a Clavister cOS Core `FPKG` container. The device-side verifier inside `fwcore.cfx` does implement an RSA-2048 signature check, but it enforces that check only when the package header carries package type 3. For every other type it requires nothing but a CRC value, and the D-Link build of the Web UI upgrade handler and of the configuration-restore handler forward any package the verifier accepts to the flash installer. An attacker who can get an upgrade file installed — an administrator session, or a tampered file that an administrator is persuaded to upload, which is the case the signature exists to prevent — can therefore supply a type-2 package with no signature entry that replaces `fwcore.cfx`, `fwloader.cfx` and `bootmenu.cfx` with arbitrary content. The Core Loader boots the replaced core without any further check, giving persistent code execution on the firewall. The bypass was confirmed by running the vendor's own verifier and installer under `qemu-i386`.

## Vulnerability Details

### Package format

Top-level layout of `D-Link-DFL-870-2.27.32.05-upgrade.img` (19,395,929 bytes):

- 12-byte header: `FPKG`, version byte 1, header length 107 (big-endian).
- TLV attributes (type and length big-endian): 1 = model (`DFL-870`), 2 = package type (3 in the official image), 3 = attribute (2), 4 = platform (2), 6 = version (`2.27.32`), 7 = timestamp.
- Entries: 3 pad bytes, `1c 01`, entry type (little-endian: 0 data, 2 checksum, 3 signature), 24-bit length, 16-byte name, payload.

| Offset | Entry | Length | Content |
|---|---|---|---|
| 0x6E | qmbundle.cfx | 3,429,991 | Windows management bundle |
| 0x3456F1 | qmbundle.pdb | 1,025,736 | debug symbols |
| 0x43FDD5 | timezone.db | 503,802 | time zone database |
| 0x4BADEB | change.log | 865 | cOS Core 12.00.17 change log |
| 0x4BB168 | fwcore.cfx | 6,146,765 | device core, bzip2 → 15,929,344-byte PE32 i386 "Clavister Firewall Core" |
| 0xA97C51 | webui.rc | 7,198,383 | Web UI resources |
| 0x117531C | fwloader.cfx | 204,850 | "Clavister Core Loader" 2.01.20 |
| 0x11A736A | cli.cfx | 16,142 | command line interface |
| 0x11AB294 | editor.cfx | 47,950 | configuration editor |
| 0x11B6DFE | bootmenu.cfx | 55,026 | "Clavister Bootmenu" 2.00.04 |
| 0x11C450C | sslvpn.exe | 765,688 | Windows SSL VPN client (Authenticode-signed) |
| 0x127F420 | checksum | 4 | `cd 84 0b a2` |
| 0x127F440 | signature | 256 | raw RSA-2048 signature |

### The verifier and its enforcement gate

`fwcore.cfx` VA `0x1075CBA0`, `int verify(int handle, int *err)`: returns the package type on success and 0 on failure (`*err`: 1 = no error, 0x0E = read error, 0xC8 = checksum mismatch, 0xC9 = signature error, 0xCA = platform or header-format mismatch, 0xCB = unknown package type, 0xCC = model mismatch). The first argument is a cOS memory handle (1..0x20) that serves the uploaded package.

The function streams the package through a CRC (poly 0x04C11DB7, init 0, table built at 0x1028BA80 keeping only the low byte of each 32-bit entry, with no final XOR) and a SHA-1 context, checks the magic, version byte, header length and model attribute, requires the `checksum` entry to equal the CRC (computed over `[0, 0x127F439)` for the official image, yielding `0xcd840ba2`), and for the `signature` entry computes a raw RSA-2048 public-key operation (e = 65537, modulus as a hex string at VA 0x10D761F4) and compares the last 20 bytes of the result with the SHA-1 digest (`repz cmps` at 0x1075D7A9; on the official image this digest is `41df9c6c663144cdbd334b43bdb828efaeb516c3`). On the official image the signed range is `[0, 0x127F43D)`, i.e. everything except the signature entry. The 6,072-byte Authenticode security directory entry at 0x127DC4C belongs to the embedded Windows component `sslvpn.exe`, not to the firmware core itself.

The enforcement decision is at 0x1075D7BD:

![image](image/1.png)

`[ebp-0x18]` is the package type taken from TLV 2, `[ebp-0x34]` is "RSA signature verified" and `[ebp-0x28]` is "CRC matched". Only type 3 requires the signature flag; for any other value the function returns the type as soon as the CRC flag is set. The package type is attacker-controlled: it is just a header field, and the CRC is computed by the attacker.

### D-Link-specific routing

The vendor class table at 0x109BE528 lists class 0 = Clavister (vendor id 0), class 1 = D-Link / "NetDefendOS" (id 2), class 2 = Amaranten (id 5), class 3 = NoName (id 8); `0x100AB0B0(2)` tests for D-Link. Inside the verifier, D-Link builds skip the platform-attribute check and the "known package type" check (0x1075D1B5-0x1075D1FD).

The Web UI firmware-upgrade handler calls the verifier at 0x1018D517 and, on success, routes the package by vendor:

![image](image/2.png)

On D-Link the handler jumps to the upgrade action at 0x1018D72F for any non-zero return value; only other vendors check `cmp esi,3`. The configuration/backup-restore handler (`/?Page=BackupAction`, 0x10151460) calls the same verifier at 0x1015148E and, on D-Link, calls the installer 0x1075D820 at 0x101514E4 for any non-zero return (other vendors: types 1 or 4 only).

### Installer and boot chain

`fwcore.cfx` VA `0x1075D820`, `int install(int handle, int *out, int *err)`. Package types 2 and 3, and a package without a type attribute, enter the same entry loop (types 1 and 4 use a separate branch at 0x1075E175 that only buffers data entries; other type values return without writing). Each data entry whose name is 1 to 12 characters long is written to the flash file system under that name: when the package fits in RAM (the normal case) the payload is staged in `odm.tmp` and committed with `0x10046C8D(name, "odm.tmp", 1)`, otherwise `remove(name)` + `fopen(name, "wb+")` is used directly. `change.log` entries are skipped. The official image uses the boot file names as entry names, so a type-2 package can replace `fwcore.cfx`, `fwloader.cfx`, `bootmenu.cfx`, `webui.rc`, `cli.cfx` and `editor.cfx`.

`fwloader.cfx` (Core Loader 2.01.20) and `bootmenu.cfx` (Boot Menu 2.00.04) contain no RSA, signature or public-key material; the loader opens `fwcore.cfx` from the FAT flash volume and runs it (strings `fwcore.cfx`, `Loading `, `FAT_*`). Whatever the installer wrote is what boots.

## Proof of Concept

1. Copy the official 12-byte header and TLVs, keep the model `DFL-870`, and set TLV 2 (package type) to 2.
2. Add data entries named `fwcore.cfx`, `fwloader.cfx` and `bootmenu.cfx` with arbitrary payloads (the PoC uses 4 KB / 1 KB `MZ` stubs carrying a text marker).
3. Append the `checksum` entry with the device CRC of everything before it and stop there — no signature entry.
4. Upload the file through the Web UI firmware-upgrade page (or the CLI `upload` / `upgrade` command) and reboot.

`poc/craft_pkg.py` builds the package; the result is `poc/pkg_forged_type2.fpkg` (6,367 bytes, SHA-256 `80d8458c170ad2d179ed4c36008e1d24a67cdf5c7986992c74d4de39af29c5bd`). The same script produces the control packages (type 3 with a garbage signature, type 7, Clavister platform attribute) and a copy of the official image with one byte of `fwcore.cfx` flipped and the CRC corrected.

![image](image/5.png)

## Impact

An attacker who can get an upgrade file installed obtains persistent arbitrary code execution on the firewall: the replaced core runs after the next reboot with the privileges of the firewall OS (traffic interception, credential and key theft, lateral movement, rule manipulation). The signature mechanism protects only type-3 packages, so a tampered or attacker-supplied update file is accepted as long as its type field is not 3 and its CRC entry matches — a value the attacker computes. There is also no anti-rollback: the verifier never compares the package version with the running version, and older signed images are publicly downloadable.

## Suggested Remediation

1. Require the RSA signature for every package that can write flash files. The gate at 0x1075D7BD should test the signature flag for all package types that reach the installer (2, 3 and "no type attribute"), and the Web UI and backup handlers should not route non-type-3 packages to the firmware installer.
2. Verify the firmware again in the boot chain: the Core Loader and Boot Menu should check `fwcore.cfx` / `fwloader.cfx` / `bootmenu.cfx` against a public key held in write-protected storage before executing them.
3. Replace the current scheme (raw RSA with SHA-1, only the last 20 bytes compared, hard-coded key) with a standard signature scheme such as RSA-PSS or PKCS#1 v1.5 with SHA-256, and add a signed version counter to prevent rollback.

## Emulation Verification

The vendor's own PE32 verifier and installer from `fwcore.cfx` were executed under `qemu-i386` 10.2.1 in a freestanding 32-bit harness (`poc/emu_fwcore.c`, no libc, raw syscalls) that:

- maps `fwcore.cfx` at its image base 0x10000000 and stubs the 39 `FWLoader.cfx` imports,
- provides a cOS memory handle (callback mode) that serves the package bytes to the vendor's own handle API (0x107595F0 lock, 0x10759710 read, 0x10759660 release),
- sets the runtime device identity (vendor class, model strings) in the BSS globals the firmware fills at boot,
- calls the real verifier at 0x1075CBA0 and, for the installer runs, the real installer at 0x1075D820 backed by an in-memory flash file system implementing the cOS file API (fopen/fwrite/fseek/ftell/fclose/remove/commit) and free-space query, seeded with the real file sizes.

Command (case 3 / case 8):

```
qemu-i386 ./emu_fwcore ext/fwcore.pe pkgs/pkg_forged_type2.fpkg 1 DFL-870 NetDefendOS [install]
```

| # | Package | Vendor class | Result |
|---|---|---|---|
| 1 | official image (type 3, valid signature) | D-Link | accepted, returns 3 |
| 2 | official image, one byte of fwcore.cfx flipped, CRC corrected | D-Link | rejected, `*err` = 0xC9 |
| 3 | forged type 2, no signature entry | D-Link | accepted, returns 2 |
| 4 | forged type 3 with a garbage signature | D-Link | rejected, `*err` = 0xC9 |
| 5 | forged type 2, platform attribute 2 | Clavister | rejected, `*err` = 0xCA |
| 6 | forged type 2, platform attribute 1 | Clavister | accepted, returns 2 |
| 7 | forged type 7, no signature entry | D-Link | accepted, returns 7 |
| 8 | forged type 2 → verifier + installer | D-Link | installer returns 1; `fwcore.cfx`, `fwloader.cfx`, `bootmenu.cfx` replaced (SHA-256 of the written files equals the payload) |
| 9 | official image → verifier + installer (control) | D-Link | installer returns 1; the ten data entries written, SHA-256 equal to the official payloads |

Between package acceptance and file commit, all verification and installation logic runs in the vendor's own unmodified code. The matrix also confirms that the CRC-only gate for non-type-3 packages resides in the shared verifier, while the D-Link-specific behavior is the unconditional Web UI and backup-handler routing to the installer combined with the skipped platform-attribute check.

![image](image/3.png)

![image](image/4.png)

## References

- Firmware URL: https://ftp.dlink.ru/pub/FireWall/DFL-870/Firmware/D-Link-DFL-870-2.27.32.05-upgrade.img
- Firmware ID: B13-06
- Clavister cOS Core documentation (upgrade packages): https://www.clavister.com/
