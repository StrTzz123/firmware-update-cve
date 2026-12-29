# Yeastar TA410/TA810 — Update packages protected only by a hard-coded ZipCrypto password (no signature)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-321 (Use of Hard-coded Cryptographic Key); secondary: CWE-347 (Improper Verification of Cryptographic Signature), CWE-354 (Improper Validation of Integrity Check Value) |
| CVSS 3.1 | 7.5 `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (network-fetched upgrade: TFTP/HTTP source chosen or spoofed while the admin triggers it). Admin-upload path: 7.2 `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin` (41.19.12.23, built 2016-04-29) |
| SHA-256 | `e066a7cb5fdbc7b2278f554523039f52f43c44cb4313bcb441bb55f82c19bcbf` |
| Vendor | Yeastar |
| Firmware ID | B03-20 |
| Report date | 2026-12-29 |

## CVE Submission Summary

Yeastar TA410/TA810 firmware 41.19.12.23 protects its update archive only with legacy ZipCrypto using a hard-coded, publicly known password and performs no cryptographic signature verification. Because the updater binary and its MD5 checksums are shipped inside the package itself, anyone with the password can build a modified firmware image that the device loader accepts and executes. Dynamic user-mode emulation with the unmodified vendor loader confirmed that an attacker-repacked image passes decryption, extraction, and hand-off to the updater exactly like the official image.

- **Affected Product & Firmware**: Yeastar TA410/TA810 FXO VoIP gateways, firmware `41.19.12.23` (`Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin`, SHA-256 `e066a7cb5fdbc7b2278f554523039f52f43c44cb4313bcb441bb55f82c19bcbf`); the password is shared with other Yeastar gateway lines.
- **Vulnerability Type & CWE**: CWE-321 (Use of Hard-coded Cryptographic Key), CWE-347 (Improper Verification of Cryptographic Signature), CWE-354 (Improper Validation of Integrity Check Value). CVSS 3.1: 7.5 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `/bin/firmware_detect` (hard-coded `ysunzip -q -P qazxcvvfrewsd321` invocation) and the package-supplied updater `firmware_update` (`verify_info` / `verify_files_md5` in `main` at `0xb79c`, checking only package-internal MD5 digests from `firmware_info`).
- **Attack Vector & Preconditions**: Attacker supplies or spoofs a network-fetched update image (HTTP URL or unauthenticated TFTP server selected/spoofed while an admin initiates an upgrade), or an admin uploads a malicious package. Knowledge of the public password `qazxcvvfrewsd321` (disclosed in the 2021 CVE-2021-27328 PoC) is sufficient to repack a valid image.
- **Confirmed Impact**: Arbitrary attacker-built firmware is decrypted and accepted by the vendor update loader; on flashing it yields persistent root code execution at every boot, enabling backdoors, call interception, toll fraud, and persistence across factory resets.

## Summary

The TA410/TA810 update package is a single-entry ZIP archive encrypted with legacy ZipCrypto. The
password (`qazxcvvfrewsd321`) is not a secret: it is hard-coded in the device-side loader
`/bin/firmware_detect`, which runs `ysunzip -q -P qazxcvvfrewsd321 <image> -d /ramdisk1` at every boot
when an image is staged. Nothing in the update path verifies a vendor signature: after decryption the loader
executes the updater *shipped inside the package*, and that updater only compares plain MD5 digests that are
stored in the same package (`firmware_info`). Anyone who knows the password can therefore build an update
image with an arbitrary root filesystem that the device accepts and flashes to NAND. The same string has been
public since February 2021 in the PoC of CVE-2021-27328 (Yeastar NeoGate TG400, same loader binary). Running the unmodified vendor loader and unzip tool under user-mode QEMU confirmed that an attacker-repacked image with a modified root filesystem is decrypted, extracted, and passed to the updater identically to the official image.

## Vulnerability Details

**Container.** `Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin` is a ZIP file: local header at offset 0
(`PK\x03\x04`, flags `0x0009` = encrypted + data descriptor, method 8), one member `firmware.tar`
(21,944,320 bytes, CRC32 `0x39649b7b`, MD5 `5d7752689b0b979ade55a7d2dacc9966`). Traditional PKWARE
encryption is the only protection of the container.

**Where the password lives.** The device root filesystem is an ext2 ramdisk inside a U-Boot multi-file uImage
(`firmware/firmware.ext2`, header name "Yeastar TA400/TA800", ARM, load address 0xc0008000). Its
`/bin/firmware_detect` (7,000-byte ARM ELF, sha256 `387e43ebc26d8b803da39bdd06b9f06fedcd67a4fa6fea38f6b6eeb9bb8c7748`)
contains the password as a plain string at file offset `0x10fc`:

![image](image/1.png)

**Update chain (all offsets re-derived from this firmware):**

1. *Entry* — `www/MyCGI/WebCGI` (boa CGI) stores the image as `/persistent/imageupdate/uImage`: browser upload,
   `imageupload wget -O /persistent/imageupdate/uImage %s` (HTTP URL) or `imageupload tftp -g -r %s -l
   /persistent/imageupdate/uImage %s` (TFTP server + file name), then `/bin/cgiassistant reboot`.
2. *Boot* — `etc/init.d/persistent_mount.sh:26` runs `/bin/firmware_detect /persistent/imageupdate/uImage`.
3. *Loader* — `/bin/firmware_detect`: `ysunzip -q -P qazxcvvfrewsd321 %s -d /ramdisk1`, checks
   `/ramdisk1/firmware.tar`, `tar -xf`, checks `firmware/firmware.ext2` and `firmware/firmware_update`,
   runs `/bin/verity_osver`, `chmod +x`, then **executes `/ramdisk1/firmware/firmware_update`** — a binary taken
   from the package itself.
4. *Updater* — `firmware_update` (package-supplied, ARM EABI5, unstripped) reads `firmware_info`
   (`firmware_info_read`, substitution cipher with the alphabets at file offsets `0x6980` / `0x69c4`), reads the
   hardware identity from the DM2016 I2C eeprom, and then performs the only integrity checks that exist
   (`main` at `0xb79c`):

![image](image/2.png)

`verify_info` compares the product, hardware-version and software-version fields for consistency,
`verify_files_md5` computes MD5 over `kernel_name` (`firmware.ext2`) and `update_bin_name`
(`firmware_update`) and compares it with `kernel_md5` / `update_bin_md5` — values that are read from
`firmware_info`, i.e. from the same archive. There is no asymmetric signature, no HMAC and no secret anywhere in
this path. After `PASS`, `nand_update` is called for `/dev/mtd0` (`flash_eraseall %s`, then `nandwrite -p %s %s`,
then a read-back verify) and `/dev/mtd1`.

![image](image/3.png)

The decoded vendor `firmware_info` is:
`version=41.19.12.23`, `info=YSP41H0000M0199S0000N00000000000`, `info2=YSP46H0000M0199S0000N00000000000`,
`kernel_name=firmware.ext2`, `kernel_update=1`, `kernel_md5=eea9986eb0ad56be8cf48677d2c6353b`,
`update_bin_name=firmware_update`, `update_bin_md5=c11970c7b00badb9cac3847096db1fee`.

**Why the password is effectively public.** CVE-2021-27328 (Yeastar NeoGate TG400 91.3.0.3, published
2021-02-19) is an authenticated path traversal that returns `/bin/firmware_detect`; the PoC screenshot shows
`/bin/ysunzip -q -P qazxcvvfrewsd321 %s -d %s/dev/shm/upgrade` — the identical string. The TG-series password
decrypts this TA-series image unchanged, so the key is shared across product lines. (The vendor still lists
`41.19.0.53` as a `.bin` of the same size class; the password was not re-tested on that file.) ZipCrypto
itself is also broken by the Biham–Kocher known-plaintext attack (bkcrack) given 12 known bytes.

## Proof of Concept

`poc/` rebuilds an update image whose ext2 ramdisk carries an extra boot script
(`/etc/rcS.d/S99zz_b0320_poc`, executed by `rcS` at every boot) and a marker file; nothing else is changed
(kernel part, vendor `firmware_update`, tgz files). Standard library only, plus `debugfs`, Go, clang/lld and
`qemu-arm` on the host:

```sh
export PATH=$HOME/.conda/envs/iotverify/bin:$HOME/.local/go/bin:$PATH
FW=Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin; W=$PWD/work
bash poc/make_poc.sh $W $FW          # 1 decrypt (ZipCrypto, hard-coded password)  2 edit the ramdisk (debugfs)
                                     # 3 rebuild the uImage (attacker recomputes header/data CRC32)
                                     # 4 re-encode firmware_info with the new kernel_md5  5-7 seal with ZipCrypto
python3 -I poc/decode_info.py $W/build/poc/files/firmware/firmware_info     # shows the attacker's MD5 values
unzip -P qazxcvvfrewsd321 -t $W/images/poc.bin                             # testing: firmware.tar OK
```

`make_poc.sh` also produces two controls: `poc_wrongpw.bin` (identical content, sealed with another password)
and `poc_stalemd5.bin` (modified ramdisk, vendor `firmware_info` kept). Run of 2026-12-29 (transcripts in
`emulation_evidence/`): `poc.bin` sha256 `d40f006b9e28e2152161c3811f519f57c95eb8f092140f2a316b3d3801245742`
(21,827,060 bytes; the ZipCrypto header is random, so every build has a different hash).

## Impact

An attacker who can supply an update image — an administrator (web upload), or anyone who answers the TFTP
request / serves the HTTP URL while an administrator starts a network upgrade (TFTP is unauthenticated, plain
HTTP) — installs arbitrary firmware signed by nothing. The PoC adds a script that runs as root at every boot;
a real image could do the same (backdoor, call interception, toll fraud, persistence across factory resets).
Because the key is shared across Yeastar gateway models and has been public since 2021, the "secret" provides no
protection at all.

## Suggested Remediation

1. Sign the update package (e.g., Ed25519/RSA-PSS over `firmware.tar` or over `firmware_info`) and verify the
   signature in the *device-resident* updater with a public key stored outside the updatable area; fail closed.
2. Run the updater from the running firmware, never from the package; replace MD5 with SHA-256 at minimum.
3. Stop relying on ZipCrypto and on one hard-coded password for all product lines; rotate the key per model and
   use it only for confidentiality (AES), not as an authenticity mechanism.

## Emulation Verification

The *unmodified* vendor binaries (`/bin/ysunzip`, `/bin/firmware_detect`) were executed under user-mode QEMU
(`qemu-arm` 10.2.1, ARM EABI5) inside an isolated namespace and chroot jail built from a copy of the vendor root
filesystem (vendor ELFs fronted by a static trampoline invoking `qemu-arm -L /`):

```sh
bash poc/emu/jail_build.sh $W       # <work>/rootfs (debugfs rdump) + <work>/images; builds trampoline + eeprom stand-in
bash poc/emu/jail_run.sh  $W poc    # unshare --user --map-root-user --mount --pid --net; chroot; uid 0
# guest: /bin/firmware_detect /persistent/imageupdate/uImage   (the persistent_mount.sh:26 call)
```

Observed with the attacker-repacked `poc.bin` (vendor `/bin/ysunzip` and `/bin/firmware_detect`):

![image](image/4_emulation.png)

The device-side tools treat the repacked image exactly like the official one: `ysunzip -P qazxcvvfrewsd321 -t`
reports `OK`, `firmware_detect` logs `Detect new firmware.` / `Starting update firmware`, extracts the package
and hands `/ramdisk1/firmware/firmware_update` to `exec` (exit code 0, same as the official image). The uImage that
reached the updater stage in that run (sha256 `b96fc70b...7bfd9`, identical to the attacker-built file)
carries an ext2 ramdisk with `/etc/rcS.d/S99zz_b0320_poc`; the vendor image does not. Negative control with
`poc_wrongpw.bin` (same content sealed with a different password):

![image](image/5_emulation.png)

| Verified behavior | Evidence | Observed result |
|---|---|---|
| Password hard-coded in device loader | `firmware_detect` offset `0x10fc` | confirmed (vendor `ysunzip`/`firmware_detect` decrypt with it) |
| Repacked image with modified rootfs accepted by the loader | dynamic run of `poc.bin` | confirmed (`poc.bin` behaves identically to `official.bin`, exit code 0) |
| Password is the only gate at the container level | dynamic run of `poc_wrongpw.bin` | confirmed (`incorrect password`, `Unable to found firmware`, exit code 255) |
| Updater integrity check relies solely on package-internal MD5 | disassembly of `main`, `verify_info`, `verify_files_md5`; recomputed MD5s in `firmware_info` | confirmed statically; `firmware_info` decoded and re-encoded with attacker MD5s |

## References

- Firmware URL: https://data.nag.wiki/Yeastar/FXO/FW/Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin
- Firmware ID: B03-20
- CVE-2021-27328 PoC (same loader binary and password, TG400): https://github.com/SQSamir/CVE-2021-27328 ,
  https://packetstormsecurity.com/files/161560/Yeastar-TG400-GSM-Gateway-91.3.0.3-Path-Traversal.html
- Biham & Kocher, "A Known Plaintext Attack on the PKZIP Stream Cipher" (bkcrack)
- Raw outputs: `emulation_evidence/` (`l2_*.txt`, `make_poc.log`, `firmware_update_main_trace.txt`,
  `firmware_detect_strings.txt`)
