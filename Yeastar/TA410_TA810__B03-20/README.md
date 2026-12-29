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

## Summary

The TA410/TA810 update package is a single-entry ZIP archive encrypted with legacy ZipCrypto. The
password (`qazxcvvfrewsd321`) is not a secret: it is hard-coded in the device-side loader
`/bin/firmware_detect`, which runs `ysunzip -q -P qazxcvvfrewsd321 <image> -d /ramdisk1` at every boot
when an image is staged. Nothing in the update path verifies a vendor signature: after decryption the loader
executes the updater *shipped inside the package*, and that updater only compares plain MD5 digests that are
stored in the same package (`firmware_info`). Anyone who knows the password can therefore build an update
image with an arbitrary root filesystem that the device accepts and flashes to NAND. The same string has been
public since February 2021 in the PoC of CVE-2021-27328 (Yeastar NeoGate TG400, same loader binary).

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

## Emulation Verification

**Level: user-mode QEMU (`qemu-arm` 10.2.1), arch ARM (EABI5), status: partially confirmed.** The full-system
harness was not used: the userland needs NAND/yaffs2 (`/persistent`, `/package`), an I2C eeprom and a reboot
cycle, none of which the `arm_virt` kernel offers. Instead the *unmodified* vendor binaries are run in a private
namespace jail (a copy of the vendor rootfs; 106 vendor ELFs and 208 busybox applets are fronted by a static
trampoline that re-enters `qemu-arm -L /`; no binfmt_misc on the host):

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
carries an ext2 ramdisk with `/etc/rcS.d/S99zz_b0320_poc`; the vendor image does not. Controls:

![image](image/5_emulation.png)

| Claim | Static evidence | Dynamic evidence |
|---|---|---|
| Password hard-coded in device loader | `firmware_detect` offset `0x10fc` | confirmed (vendor `ysunzip`/`firmware_detect` decrypt with it) |
| Repacked image with modified rootfs accepted by the loader | — | confirmed (`poc.bin` behaves like `official.bin`) |
| Password is the only gate at the container level | — | confirmed (`poc_wrongpw.bin`: `incorrect password`, `Unable to found firmware`) |
| Updater has no signature check, only package-internal MD5 | disassembly of `main`, `verify_info`, `verify_files_md5` | **not executed** (see limits); MD5 values verified on the host |
| Flash write (`nand_update`) of the attacker image | `flash_eraseall`/`nandwrite` strings, calls at `0xc6d4` | not emulated (no NAND) |

Limits, stated plainly: `firmware_update` could not be started under `qemu-arm` on this host — the emulator
exits with status 1 before translating a single guest instruction for this ELF (cause not identified; the
sibling binaries `firmware_detect`, `ysunzip`, `verity_osver` run), so `PASS` / `Verify files MD5 failed` /
`nand_update` were not observed dynamically. The I2C eeprom stand-in (`poc/emu/i2cshim.c`, `LD_PRELOAD`) was
prepared for that step and is loaded, but never reached. `/bin/busybox reboot` cannot exec in the jail, so the
chain ends where the device would reboot. The `poc_stalemd5.bin` control is therefore only meaningful against
`firmware_update` and is not claimed as a dynamic result.

## Verification notes

- The original analysis (`analysis_batch_03/runs/B03-20`) could not open the package and recorded the hard-coded
  password as an inference. It is now verified in this firmware's own `/bin/firmware_detect` (offset `0x10fc`).
- Correction: the report concluded the password was ">= 7 characters containing characters outside
  `[A-Za-z0-9@#$_!]`". It is a 15-character lowercase/digit keyboard walk (`qaz`-`xcv`-`vfr`-`ewsd`-`321`); the
  search spaces were simply too short. Check byte `0x8c` (DOS time MSB, flag bit 3) was confirmed.
- The original issue text ("no MAC, password fixed in device firmware, re-packable") holds and is strengthened:
  the updater itself comes from the package and its MD5 digests are attacker-controlled. ZipCrypto known-plaintext
  (bkcrack) is not needed.
- Not verified: the web upload request format and authentication of `WebCGI` (only its strings were read); the
  2026 release `41.19.0.53` (same file name pattern and size, password not re-tested); behaviour on hardware.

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

## References

- Firmware URL: https://data.nag.wiki/Yeastar/FXO/FW/Firmware_Yeastar_TA410_810_41.19.12.23_0616.bin
- Firmware ID: B03-20
- CVE-2021-27328 PoC (same loader binary and password, TG400): https://github.com/SQSamir/CVE-2021-27328 ,
  https://packetstormsecurity.com/files/161560/Yeastar-TG400-GSM-Gateway-91.3.0.3-Path-Traversal.html
- Biham & Kocher, "A Known Plaintext Attack on the PKZIP Stream Cipher" (bkcrack)
- Raw outputs: `emulation_evidence/` (`l2_*.txt`, `make_poc.log`, `firmware_update_main_trace.txt`,
  `firmware_detect_strings.txt`)
