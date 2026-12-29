# Orion Networks A28X — Firmware update packages are accepted without any signature verification (keyless MD5 only)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (secondary: CWE-354, CWE-328) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `Orion-A28X_OS11.4(1)B72P0T1_12162415_install.bin` (NAG_RGOS 11.4(1)B72P0T1, Release 12162415) |
| SHA-256 | `7147a75bf4710de44d665fb5a4f5538dceb7c1c2876f21a822a1d6f5056476bb` |
| Vendor | Orion Networks (Ruijie NBS5700 OEM: `nbs5700*` packages, `ruijie_test` strings) |
| Firmware ID | B10-26 |
| Report date | 2026-12-29 |

## Summary
The update path of the Orion A28X switch (MIPS32 BE, RGOS 11.4(1)B72P0T1) never verifies a digital signature.
`install.bin` is an RPM-style container whose signature header carries only two keyless digests (MD5 over main
header + payload, SHA-1 of the header), and the device-side gate `rpm_pkg_valid()` in `lib/libupgrade.so.1.1`
just recomputes that MD5 and compares it with the copy stored in the same file. No key, certificate or
signature is involved anywhere between the entry points (`upgrade` CLI, Web `upload.do`, TR-069 `Download`,
`upgrade_mgmt`) and the flash write (`flash_erase` + `write_file_to_mtd`). Anyone who can hand a package to one
of these entry points therefore controls what is written to the kernel, rootfs and U-Boot partitions and which
root scripts the updater runs. The emulation below shows the vendor updater accepting a package whose
U-Boot and rootfs images were altered, as soon as the MD5 is recomputed.

## Vulnerability Details
**Package format.** The file is a big-endian variant of the RPM layout (standard RPM is little-endian): lead
(magic `edabeedb`, name `main-1.0.0.850a0645-1`), signature header at 0x60 (5 index entries), main header at
0x118 (43 entries), and at 0xA4C a 30,071,841-byte gzip member that inflates to a 42,458,592-byte newc cpio
archive with eight files: `kernel.ubi`, `rootfs.ubi`, `u-boot-nbs5700e.bin`, `u-boot-nbs5700s.bin`,
`vmlinux-3.10.18.34a70d15766c7f`, `Config-…`, `System.map-…`, `components`. Main-header tag 1005 holds the
component list that drives the flash writes (`[kernel] name=vmlinux-… target=nag`, `[rootfs] name=rootfs.ubi`,
`[boot1]/[boot2] name=u-boot-nbs5700{e,s}.bin … upgrade_master_boot=y`, `[softver] ver=NAG_RGOS 11.4(1)B72P0T1`).
The signature header has no PGP (1002), GPG (1005), DSA (267) or RSA (268) tag:

![image](image/2.png)

**Device-side "verification".** `rpm_pkg_valid` @0x25458 (`lib/libupgrade.so.1.1`, sha256
`822f11cf…abc055`, stripped, 263,004 bytes) checks a stored size against the file size, copies the 16-byte
digest of tag 1004, seeks to the main header and hashes everything up to EOF with `MDFile` @0x24e44 (a
`read()`/`MD5Update()` loop over 0x1000-byte chunks), then `memcmp()`s the two values. The only failure
value is `-0xb5` (-181, printed as `Invalid package file`). Both the hash algorithm and the expected
value come from the package itself, so this is a corruption check, not authentication:

![image](image/1.png)

**No signature check anywhere else.** `readelf --dyn-syms` on `sbin/upgrade`, `sbin/httpd.elf`, `sbin/cwmp.elf`,
`sbin/upgrade_mgmt` and `lib/libupgrade.so.1.1` (the four binaries that import `pkg_mgmt_install_pkg`) shows no
RSA/DSA/ECDSA/X.509/`EVP_*Verify*` import; the only hash imports are `MD5_Init/Update/Final`. The SHA-1 helper
`get_sha1_from_file` @0x2b7a8 has exactly two call sites (0xdfe0 and 0x2c54c, device-class detection and
U-Boot bookkeeping), never the package. In the whole rootfs only `libcrypto/libssl/libcurl` contain
`RSA_verify`/`EVP_Verify` code (the TLS stack). U-Boot itself only reports CRC32 errors.

**Write path.** `pkg_mgmt_install_pkg` @0x1e7d4 → `creat_pkg` 0x1c530 → `record_pkg_pre` 0x19a14
(writes `/boot/.up_monitor`) → `parse_pkg` 0x1c744 → `upgrade_pkg` 0x1d32c → `upgrade_cmpnt` 0x9410 →
`upgrade_write_mtd_kernel_or_rootfs_dev` 0x2a414 (`flash_erase` called at 0x2a494, `write_file_to_mtd` at
0x2a4b8, device `/dev/mtd%d`) and `write_bootfile_to_dev` 0x2bdec for the boot loaders, then
`system("rm -rf /data/*")`, `upgrade_switch_kernel/rootfs` and reboot. The strings `/rootfs/patch_pre/patch_install`,
`/rootfs/patch_pre/rpm` and `pkg_mgmt_system_script` 0x1c064 show that package-carried scripts are run as root too.

**Hidden switches around the policy checks.** `parse_pkg` sets flag bit 0x1000 of the package structure when the
package name is `ruijie_test`/`ruijie_test_ver` or the file `/etc/vir_upgrade` exists, and
`upgrade_check_cmpnt_uppolicy` skips the target/sup_list matching when `/tmp/target_ignore` exists. These are
test-mode leftovers shipped in the release; they are local files and not an entry point by themselves, but
they remove the last model-compatibility check for anyone who can create them.

![image](image/3.png)

## Proof of Concept
`poc/forge_pkg.py` builds a forged package from the genuine file with public information only:

1. inflate the payload, edit the cpio: overwrite the first `"U-Boot "` banner string of
   `u-boot-nbs5700e.bin` (file offset 0xAE68) and 10 bytes at offset 0x180000 of `rootfs.ubi` with
   `B10-26-PoC`; 0x400 NUL bytes are written into `System.map` (not a flash target) so the re-compressed
   member cannot grow;
2. deflate again and pad the stream with empty deflate blocks so the gzip member keeps exactly its original
   length — no size field changes;
3. recompute MD5 over main header + payload and store it in signature tag 1004 (16 bytes at file offset 0xC4).

The per-file MD5 strings of main-header tag 1035 are left stale on purpose, and a second variant keeps the
tag-1004 MD5 stale as well (`forged_stalemd5.bin`); `badmagic.bin` only damages the lead magic.

```sh
bash poc/extract.sh 'Orion-A28X_OS11.4(1)B72P0T1_12162415_install.bin' <work>        # read-only unpack
cp 'Orion-A28X_OS11.4(1)B72P0T1_12162415_install.bin' <work>/pkgs/stock.bin         # genuine file as the reference
python3 -I poc/forge_pkg.py 'Orion-A28X_OS11.4(1)B72P0T1_12162415_install.bin' <work>/pkgs
bash poc/mkfake.sh <work>/fake                                                     # sysfs/procfs nodes for the jail
R=$(ls -d <work>/ubi/*/rootfs)
bash poc/run_l2.sh "$R" <work>/pkgs forged.bin <work>/l2/forged.txt <work>/fake     # vendor /sbin/upgrade -f
```

## Emulation Verification
**Level 1 — full-system QEMU (`full_system`, supporting evidence; record in `emulation_evidence/`).** The
vendor kernel is built for the Realtek platform and does not start on QEMU, so the Codex pass booted the
unmodified vendor rootfs as an initramfs with a stock Debian `vmlinux-4.19.0-21-4kc-malta`
(`qemu-system-mips -M malta -cpu 24Kf -m 256 … rdinit=/lab/boot`, run `webmac`, 2026-12-29 05:23–05:25 CST).
With the two hardware-dependent init scripts (`S20dm_app`, `S51ssa_proc`) renamed in the guest's rc directory
and a start script that sets the guest MAC added, SysV init reaches run level 3:
`Starting rg-upgrade...`, `Starting httpd.elf...`, and `ps` shows `/sbin/rg-upgrade 0 7` (pid 573),
`/sbin/upgrade_mgmt` (574) and `/sbin/httpd.elf` (666); `rg-telnetd` listens on TCP 23. `httpd.elf` never
opened TCP 80/443 (28 HTTP and 28 HTTPS attempts received no HTTP response), so the Web upload entry could not
be driven and the harness reports `NoWebDaemon`.

![image](image/5_emulation.png)

**Level 2 — qemu-user, vendor updater (`user_mode`, decisive test).** The original `/sbin/upgrade` and the
original libraries of the rootfs were run under the static `qemu-mips` (10.2.1) inside a bubblewrap jail
(user/pid/net/ipc/uts namespaces, vendor rootfs as read-only `/`, tmpfs on `/tmp`, `/data`, `/boot`, no host
binary except qemu, `PATH=/no-such-dir`). The sysfs/procfs nodes the upgrader reads on hardware
(`/sys/rgos/boot_version`, `/proc/cmdline ker_name=`, `/proc/setmac/ProductID`, `/etc/rootfs_ver`) were plain
files describing a device running an older build. No vendor byte was patched.

```sh
bwrap --unshare-user --unshare-net --unshare-ipc --unshare-uts --unshare-pid --die-with-parent --new-session \
  --ro-bind <rootfs> / --dev /dev --tmpfs /tmp --tmpfs /data --tmpfs /boot --tmpfs /mnt \
  --ro-bind qemu-mips /mnt/qemu --ro-bind <pkgs> /mnt/pkg --tmpfs /sys --ro-bind <fake>/sys/rgos /sys/rgos \
  --tmpfs /proc --ro-bind <fake>/proc/setmac /proc/setmac --ro-bind <fake>/proc/cmdline /proc/cmdline \
  --ro-bind <fake>/etc/rootfs_ver /etc/rootfs_ver --clearenv --setenv PATH /no-such-dir --setenv HOME /root --chdir / \
  -- /mnt/qemu -L / /sbin/upgrade -f /mnt/pkg/forged.bin
```

Observed (full transcripts in `poc/evidence/l2_summary.txt` and `poc/evidence/l2/`):

| package | vendor output |
|---|---|
| `stock.bin` (genuine) | `Upgrade info [OK]` · `Boot version[1.0.1.00000001->1.0.2.3d88f750c2]` · `Reload system to take effect!` |
| `forged.bin` (U-Boot + rootfs changed, tag-1004 MD5 recomputed) | identical to the genuine package: `Upgrade info [OK]` · same boot-version line |
| `forged_stalemd5.bin` (same payload, tag-1004 MD5 stale) | `Upgrade info [ERR]` · `Reason:Invalid package file(181)` · `Upgrade failure: Invalid package file(181)` |
| `badmagic.bin` (lead magic damaged) | `Upgrade info [ERR]` · `Reason:Invalid package file(181)` |

![image](image/4_emulation.png)

**Static vs. dynamic.** 181 is `-0xb5`, the value `rpm_pkg_valid` returns at 0x25588 after the `memcmp`; the
two forged variants differ only in the 16 tag-1004 bytes, so the rejection of the stale one is the MD5 gate and
the acceptance of `forged.bin` shows that recomputing one unkeyed MD5 is sufficient to pass the only integrity
check on the install path. The stale per-file MD5s (tag 1035) were not consulted. The vendor debug log
(`/tmp/.debug_upgrade_log`, enabled by its presence) confirms `parse_pkg` → `upgrade_pkg` → `upgrade_cmpnt`
→ "Upgrade patch package u-boot-nbs5700e.bin" for the forged package, and shows that the stale variant is
rejected right after the same-OS check, before any component is looked at.

**Not verified.** The emulated device has no MTD devices, and for the simulated identity the updater logs
`cmpnt 1 not support`, `cmpnt 2 not support`, `type:1 not processing`, `type:2 not processing`: only the
U-Boot component is taken through the policy step (`Upgrade boot [OK]`), so the run ends before any flash
access — the `flash_erase`/`write_file_to_mtd` calls are established statically, not executed. The forged
image was not booted. `emulation.status` is therefore `partially_confirmed`.

## Impact
An attacker who can supply an update package obtains persistent, kernel-level control of the switch: arbitrary
kernel, rootfs (RGOS with all credentials and configuration) or U-Boot images are erased into flash and booted
on the next reset, and package scripts run as root during the update. The same control allows a permanent
backdoor that survives factory reset and firmware re-installation, or a bricked device. Preconditions: one of
the update entry points — management privilege (CLI `upgrade`, Web `upload.do`), or control of the TR-069 ACS
or of the configured TFTP/FTP upgrade server (`upgrade_mgmt`, `rg-upgrade`; TFTP itself has no authentication,
not exercised here). CVSS assumes the management-privileged case (`PR:H`, network, no user interaction).

## Suggested Remediation
1. Sign every release with an asymmetric key (e.g. RSA-3072 or ECDSA P-256 over a manifest that lists and
   hashes each component with SHA-256) and verify the signature in `libupgrade` with a public key stored in a
   read-only flash region, before `creat_pkg`/`parse_pkg` and before any package script is executed; fail closed.
2. Extend the chain to the boot loader: U-Boot (and the SoC boot ROM) should verify the kernel/rootfs images
   before jumping to them, with anti-rollback versioning.
3. Remove the test-mode switches (`/etc/vir_upgrade`, `ruijie_test*`, `/tmp/target_ignore`) from release builds
   and replace the MD5 integrity value with the signed manifest.

## Verification notes
Everything below was re-derived from the firmware file itself (read-only) and from the unmodified binaries;
differences from the batch analysis (`state/batch_10_reports/B10-26/report.md`) are marked **corrected**.
- Signature-header tags were rescanned with the real RPM tag numbers: PGP=1002, GPG=1005, DSA=267, RSA=268,
  MD5=1004, SHA1=269. **Corrected:** the batch report scanned 263/264/277/272/268/273 and reported "no MD5/SHA1
  tag". The header does contain tag 1004 (binary MD5 over main header + payload, recomputed and matching) and
  tag 269 (SHA-1 of the main header, matching); only the asymmetric signature tags are absent. Conclusion unchanged.
- **Corrected:** `MDFile` @0x24e44 (called "MD5File" before) is not dead code. It has one caller,
  `rpm_pkg_valid` @0x25458 (call at 0x25550), and the stale-MD5 run proves the check is active. It is a
  keyless MD5 over attacker-controlled data.
- **Corrected:** tag 1007 (42,458,592) is the uncompressed cpio size; the gzip member is 30,071,841 bytes.
- Entry points: `pkg_mgmt_install_pkg` is imported by `sbin/upgrade`, `sbin/httpd.elf`, `sbin/cwmp.elf` and
  `sbin/upgrade_mgmt`; `sbin/rg-upgrade` and `sbin/auto_upgrade` import other `pkg_mgmt_*` functions only.
- Confirmed as stated: function addresses (`pkg_mgmt_install_pkg` 0x1e7d4, `parse_pkg` 0x1c744,
  `rpm_check_lead_magic_from_path` 0x25dc0, `rpm_pkg_valid` 0x25458, `upgrade_check_cmpnt_uppolicy` 0x29308,
  the test-switch sites 0x1caa4–0x1cafc and 0x29360, `get_sha1_from_file` callers, `flash_erase` +
  `write_file_to_mtd` in 0x2a414), the component INI, and the absence of signature-verification imports.
- Not re-verified: whether Web/TR-069 entry points are reachable without credentials; the execution flow of
  package-carried scripts.

## References
- Firmware URL: https://data.nag.wiki/Orion%20Networks/Firmwares/A28X/Orion-A28X_OS11.4%281%29B72P0T1_12162415_install.bin
- Firmware ID: B10-26 (batch analysis: `state/batch_10_reports/B10-26/`), emulation record: `emulation_evidence/`
- Tools: RPM tag numbers from rpm `rpmtag.h`; listing built with capstone 5.0.6 (`poc/mdis.py`)
