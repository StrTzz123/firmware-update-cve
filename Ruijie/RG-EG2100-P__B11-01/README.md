# Ruijie RG-EG2100-P — RGOS firmware update packages are never cryptographically verified (unsigned RPM accepted, bootloader replaceable)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `RG-EG2100-P_RGOS11.9(4)B12P3_08181723.zip` (RGOS 11.9(4)B12P3, Release 08181723) |
| SHA-256 | `5057f8f0fb4b3bcc8dbae72eb41795c0d0d96d889d5983224575de9a7f09acea` |
| Vendor | Ruijie Networks |
| Firmware ID | B11-01 |
| Report date | 2026-12-28 |

## CVE Submission Summary

Ruijie RG-EG2100-P firmware upgrade packages are never cryptographically verified: the vendor RPM carries only unkeyed digests and the main firmware installer extracts it directly via `rpm2cpio | cpio` without any signature or trust-anchor check. Any attacker able to submit an upgrade package can flash an arbitrary kernel, rootfs, and U-Boot bootloader, gaining persistent control below the operating system. Running the vendor's own `rpm2cpio` binary under QEMU user-mode emulation confirmed that it accepts unsigned and tampered packages with exit code 0.

- **Affected Product & Firmware**: Ruijie RG-EG2100-P gateway, RGOS 11.9(4)B12P3, Release 08181723 (`RG-EG2100-P_RGOS11.9(4)B12P3_08181723.zip`, SHA-256 `5057f8f0fb4b3bcc8dbae72eb41795c0d0d96d889d5983224575de9a7f09acea`).
- **Vulnerability Type & CWE**: CWE-347 (Improper Verification of Cryptographic Signature); CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `/lib/libupgrade.so.1.1` — `pkg_mgmt_install_pkg()` (`0x344b0`, extraction routine at `0x325a4`) and `rpmlib_upgrade_cmn()` (`0x46f68`, `rpmReadPackageFile` at `0x45794` where `NOTFOUND`/`NOTTRUSTED`/`NOKEY` only log and continue).
- **Attack Vector & Preconditions**: Network-delivered malicious upgrade package via an authenticated admin Web/CLI session, a compromised or rogue TR-069 ACS, or an on-path attacker intercepting a cleartext `install tftp:` transfer; no user interaction beyond initiating/accepting the upgrade.
- **Confirmed Impact**: Persistent arbitrary code execution (kernel and rootfs replacement) and replacement of the U-Boot bootloader, yielding control that survives official firmware reinstallation; no anti-rollback protection.

## Summary

The RG-EG2100-P gateway is upgraded with a Ruijie-customised RPM v3 package
(`EG_RGOS11.9(4)B12P3_EG2100-P_08181723_install.bin`) whose payload carries the kernel, the
rootfs image and even the U-Boot bootloader. Neither the official package nor the device
contains anything that could authenticate a package: the signature region of the official
package holds only unkeyed digests, no RSA/DSA/PGP tag and no public key exists in the
firmware. The installer library `libupgrade.so.1.1` extracts the payload with
`system("rpm2cpio %s | cpio -idv")` and writes the resulting files raw to the eMMC/MTD
partitions, so an attacker who can supply an upgrade package (admin Web/CLI session, a
compromised/active TR-069 ACS, or an on-path attacker during a cleartext `install tftp:`)
installs arbitrary code, including a replacement bootloader, with no integrity or
authenticity check.

## Vulnerability Details

**1. The official package is unsigned.** `poc/rpm_parse.py` parses the lead, the signature
header (file offset `0x60`, 5 index entries) and the main header (`0x118`, 43 entries) of the
vendor package. The signature region contains only `RPMSIGTAG_SIZE` (1000), `RPMSIGTAG_MD5`
(1004), `RPMSIGTAG_SHA1HEADER` (269), `PAYLOADSIZE` (1007) and the region trailer (62) — all
plain digests that whoever builds a package computes himself.

![image](image/2.png)

The header SHA-1 matches, but the payload MD5 tag `643d76d1…` equals neither the MD5 of the
compressed payload (`62c65c86…`) nor of the decompressed cpio stream (`f87d2913…`): the
shipping release already violates its own only payload digest, so that digest cannot be
enforced on the device.

**2. No trust anchor.** The rootfs (`rootfs.ext3`, ext3, MIPS32r2 little-endian) has no rpm
keyring and no public key used by the update code. The only public key file,
`/etc/rg-license/publicKey.dat`, is not referenced by `rg-upgrade`, `webmaster` or
`libupgrade.so.1.1`. (`/usr/bin/rpmsign` exists in the image, so packages *could* be signed.)

**3. The installer treats every signature problem as a warning.** The only rpm-verification
code in the update library is the embedded copy of rpm's `rpmInstall()` at `0x451e8` in
`/lib/libupgrade.so.1.1` (stripped; addresses are image offsets). It ORs bit `0x2` into the transaction's
verify flags (`0x4525c`), calls `rpmReadPackageFile()` (`0x45794`) and dispatches on the
result at `0x457e4`:

![image](image/1.png)

| `rpmRC` | value | code path | result |
|---|---|---|---|
| OK | 0 | `beqz $v0, 0x45944` | install continues |
| NOTFOUND | 3 | `0x45804` prints `0x79ee8` `"[%s,%d]%s Signature is OK, but key is not trusted."` | **install continues** (`0x45920 -> 0x45944 -> 0x459d4 -> 0x45acc`) |
| NOTTRUSTED | 4 | `0x45894` prints `0x79f20` `"[%s,%d]%s Public key is unavailable."` | **install continues** |
| NOKEY | 5 | `0x45940` (no message at all) | **install continues** |
| FAIL / BADMAGIC | 2 / 1 | `"%s cannot be installed"` (`0x79f48` / `0x79f64`), header pointer cleared | package skipped |

"Key missing" and "key not trusted" therefore never stop an installation; only a malformed
package is rejected.

**4. The main firmware path has no verification call at all.** Cross-referencing the GOT
(`poc/callgraph.py`) shows that `rpmReadPackageFile` has exactly one call site in
`libupgrade.so.1.1` (`0x45794`, reached only from `rpmlib_upgrade_cmn()` at `0x46f68`, the
RPM component/patch path). The firmware installation entry `pkg_mgmt_install_pkg()`
(`0x344b0`, used by `rg-upgrade`'s `install` handler and by `webmaster`'s
`web update install`) never calls it: the static routine at `0x325a4` builds
`"rpm2cpio %s | cpio -idv >/dev/null 2>&1"` (rodata `0x70378`, `snprintf` at `0x32798`),
`chdir()`s to the extraction directory (`0x328bc`) and runs it through
`pkg_mgmt_system_sh()` -> `system()` (`0x4ea54` / `0x4eaa4`). No `rpmtsRun()` either, so rpm's
own payload-digest check is bypassed too. What is extracted is then written unmodified:
`"dd if=%s of=%s >/dev/null 2>&1"` + `"resize2fs -f %s"` onto `/dev/emmcblk0p%d`
(`upgrade_write_block_dev` `0x3e470`), MTD writes via `write_file_to_mtd` (`0x24a18`) and the
bootloader through `write_bootfile_to_dev` (`0x40188`, open/lseek/write).

**5. The bootloader is part of the package.** Main header tag 1005 describes the members and
ends with `[boot1] name=u-boot-nbr900e-emmc.bin … upgrade_master_boot=y`; the device flashes
that member to the boot partition. U-Boot itself only does a CRC32 check
(`"Verifying Checksum ..."`, `"Bad Data CRC"`), so a package with a hostile U-Boot persists
below the OS.

## Proof of Concept

Scripts are in `poc/` (Python 3 standard library only; nothing from the device is executed on
the host outside the jail described below).

1. Unpack (read-only) the vendor ZIP -> RPM -> gzip/cpio: `python3 -I poc/unpack.py <zip> <work>`
   (`rootfs.ext3`, `kernel.ext3`, `vmlinux-*`, `u-boot-nbr900e-emmc.bin`); extract the rootfs
   with `debugfs -R "rdump / <dir>" rootfs.ext3`.
2. Parse the package: `python3 -I poc/rpm_parse.py <install.bin> --dump-tag 1005` (output in
   `poc/evidence/rpm_parse_official.txt`).
3. Build two unsigned packages — `python3 -I poc/build_poc.py <install.bin> <outdir>`:
   * `poc_lazy.bin` — the `u-boot-nbr900e-emmc.bin` member is patched in place (marker
     `"B11-01 POC: attacker-controlled u-boot replaces the vendor bootloader"` at offset
     0x800), payload re-gzipped, headers left untouched (all digests stale).
   * `poc_restamped.bin` — same payload, but the "attacker" also re-computes every unkeyed
     digest (`RPMSIGTAG_MD5`, `RPMSIGTAG_SIZE`, `FILEMD5S`, header SHA-1). It is byte-for-byte
     self-consistent and still carries no signature, exactly like the vendor release:

   ![image](image/4.png)

4. Install it through any authenticated entry point (Web "system upgrade" upload ->
   `web update install <path>`, CLI `install flash:/usb0:/tftp:…`, or TR-069
   `Download` + `X_RUIJIE_COM_CN_ExecuteCliCommand`). After the automatic reboot the
   attacker's kernel/rootfs/bootloader runs with full control of the device.

## Impact

An attacker with any upgrade capability obtains persistent full control of the gateway:
arbitrary kernel/rootfs (root on a device that sits on the network edge) and, because the
bootloader is replaceable, persistence that survives re-installation of an official firmware
and no trust anchor below it (U-Boot checks a CRC32 only). The same absence of version
signing means there is no protection against downgrade/replay of old vulnerable releases
(`rollback package`, `install … force`, `/tmp/target_ignore` debug switch).

## Suggested Remediation

1. Sign every upgrade package (e.g. RSA/ECDSA over a digest of the header **and** the raw
   payload bytes) at build time and verify it in `pkg_mgmt_install_pkg()` *before* extracting
   anything, against a vendor public key stored in the device (not only in the upgradable
   rootfs).
2. Stop using `system("rpm2cpio | cpio")` for extraction; verify the extracted files against
   the signed manifest before any `dd`/MTD/bootloader write, and refuse (not log) on
   `RPMRC_NOTTRUSTED/NOKEY/NOTFOUND` in `rpmlib_upgrade_cmn()`.
3. Enable secure boot / bootloader verification of the kernel and rootfs (U-Boot verified
   boot) so a replaced bootloader or image cannot be booted, and add anti-rollback
   (monotonic version counter) to signed packages.

## Emulation Verification

The update path shells out to the firmware's own `/usr/bin/rpm2cpio` (linked against
`librpm.so.2.0.0`, reports `RPM version 4.9.0`), which performs `rpmReadPackageFile()` and
refuses to emit the payload on `RPMRC_FAIL`. It was run under `qemu-mipsel` inside a
bubblewrap jail whose `/` is the vendor rootfs, so the host userland is not visible:

```
poc/emu/run_emulation.sh <rootfs> <packages_dir> <work_dir>      # log: poc/emu/emu_log.txt
bwrap --unshare-user --unshare-pid --unshare-net --uid 0 --gid 0 --ro-bind <rootfs> / \
      --dev /dev --ro-bind /proc /proc --tmpfs /tmp --ro-bind <packages> /tmp/pkg \
      -- /tmp/qemu-mipsel -cpu 74Kf /usr/bin/rpm2cpio /tmp/pkg/<package>.bin
```

(qemu-mipsel 10.2.1 with `-cpu 74Kf`.)

| package | payload digest | signature | `rpm2cpio` exit | bytes emitted | bootloader member |
|---|---|---|---|---|---|
| official | stale (`643d76d1…` ≠ `62c65c86…`) | none | 0 | 236168816 | `6b3058b9…` (vendor) |
| `poc_lazy.bin` | stale | none | 0 | 236168816 | `928b4ac3…`, marker at 0x800 |
| `poc_restamped.bin` | consistent | none | 0 | 236168816 | `928b4ac3…`, marker at 0x800 |
| control: 4 bytes flipped in payload, digests not re-stamped | wrong | none | 0 | 236168817 | — |

![image](image/3_emulation.png)

The device-side RPM reader accepts every unsigned package, including one whose payload digest
does not match its tag, and streams the attacker-modified bootloader out unchanged.

## References

- Firmware URL: https://www.ruijie.com.cn/application/Article/GetArticleFile?id=87238&attachmentNo=1&download=true
- Firmware ID: B11-01
- Evidence and scripts: `poc/` (`rpm_parse.py`, `build_poc.py`, `dis_annot.py`, `callgraph.py`,
  `emu/run_emulation.sh`, `emu/emu_log.txt`, `evidence/`, `shots/`)
