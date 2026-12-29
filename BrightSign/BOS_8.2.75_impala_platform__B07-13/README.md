# BrightSign BOS 8.2.75 (impala platform) — `check-for-update` skips RSA signature verification for `sig_*`-less `.bsfw` packages when `/proc/boardid` reports `Secure-keys: 0`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 7.0 `CVSS:3.1/AV:L/AC:H/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `impala-8.2.75-update.bsfw` (BOS 8.2.75, `info_machine` = `impala`) |
| SHA-256 | `f72cce53fdcff178f0afde2eac9ce22dbe3b44602f38c48c40ea625d75014777` |
| Vendor | BrightSign, LLC |
| Firmware ID | B07-13 |
| Report date | 2026-12-28 |

## Summary

The BrightSign updater `/usr/bin/check-for-update` verifies every firmware package (`.bsfw`, a Unix `ar`
archive) with RSA-2048 signatures stored in `sig_*` members. The routine that performs this check contains a
fail-open branch keyed on a device flag: when `/proc/boardid` reports `Secure-keys: 0`, a package that carries
**no `sig_*` member at all** is accepted without any cryptographic verification — the updater itself logs
`Allowing unsigned firmware update since this device is insecure.` — and its `applyfw.sh` member is written to
`/var/run/apply-firmware-update.sh` and executed as root. The updater runs as root from the USB hot-plug
handler and at boot for `/storage/flash` (group-writable by `brightsign` on models with Onboard Storage),
subject to three important verification boundaries (`partially_confirmed`):
1. Vendor scripts (`hotplug-mount.sh:19`, `S70servers.sh:5-10`) treat `Secure-keys: 0` as an explicit
   insecure/development mode (which also exposes an unsigned update directory and a root `telnetd`), and
   whether production units ever ship with `Secure-keys: 0` could not be verified from the firmware image.
2. In QEMU, the extracted `applyfw.sh` ran as root up to its chroot `checks.sh` board-ID check, exited with
   code `1` (`*_incompatible`), and did not reach NAND flashing.
3. Because the derivation formula of the `hash_sha256v` manifest digest compared by `check-for-update` was
   not reproduced, dynamic testing used a genuine release with `sig_1`/`sig_1v` stripped rather than an
   attacker-modified payload.

## Vulnerability Details

**Verifier.** `v_im_rootfs` (SquashFS) → `/usr/bin/check-for-update`, ARM EABI5 Thumb, sha256
`8afd70fa96b36c6935f8dd91b257c02f322934ff73e05c9453381365648710ab`. Addresses below are virtual addresses of
the ET_EXEC image (file offset = address − 0x8000); full listings in `poc/logs/check-for-update_disasm_*.txt`.

1. **Manifest gate and signature loop** (`0x25fe4`–`0x2604a`, `poc/cfu_disasm.py … region 0x25fe4 0x2605a`).
   After the SHA-256 manifest compare, the routine loads the list of `sig_*` members. The list is empty →
   branch to `0x260da`; otherwise each signature is checked against the embedded keys (`0x26044 bl 0x36870`; note that `0x36870`
   returns non-zero on a valid signature and `0` on failure, where `0x26048 cmp r0,#0; beq 0x2602c` advances to
   the next `sig_*` member — correcting the inverted inline comment in `image/2.png`); when no signature
   matches, `0x261d4` throws `Firmware update lacks valid signature`.

   ![image](image/2.png)

2. **The fail-open branch** (`0x260da`–`0x2611e`). `ldrb.w r3,[r1,#0x8c]` reads the `secure_keys` byte of the
   `HardwareConfig` object; a non-zero value jumps back into the verification loop, a zero value loads the
   string at `0x430f0` (`Allowing unsigned firmware update since this device is insecure.\n`), prints it and
   branches to the common success path at `0x26056` — no RSA operation is performed.

   ![image](image/1.png)

3. **Origin of the flag.** `HardwareConfig+0x8c` is populated from the `Secure-keys:` line of `/proc/boardid`
   (`0x1d4c6` calls `0x3b998` `std::string::compare("Secure-keys")`, returning `0` on an exact key match →
   `0x1d4d8 beq 0x1d590` → integer parse `0x3b9a8` on the value string at `sp+0x24` → `0x1d59e strb.w r0,[r6,#0x8c]`;
   note `image/3.png` mislabels `0x3b998` as `strstr`).
   The same line is used by the vendor's own scripts as the "insecure device" switch:
   `usr/lib/mdev/hotplug-mount.sh:19` (`grep -q '^Secure-keys: 0$' /proc/boardid` adds the unsigned
   firmware directory `/var/lib/brightsign`) and `etc/init.d/S70servers.sh:5-10` ("We can't start a /bin/sh
   telnetd if we're secure": a root telnet shell is started only when the flag is 0).

   ![image](image/3.png)

**Where the unsigned package is executed.** Having passed the check, `check-for-update` writes the cached
`applyfw.sh` member to `/var/run/apply-firmware-update.sh` and runs it as root ("Applying update via
fork+exec"). The vendor script then unpacks the package: `ar -p "$archive" fwup_fs_im` → `cpio` → chroot
`checks.sh` → `pivot_root` → `writefw.sh` → `nandwrite`/`ubiupdatevol` of every partition
(`applyfw.sh:41-189`, `writefw_im.sh`). All of this is attacker-defined content on a device that accepts an
unsigned package.

**Entry points (root).**
- USB/SD hot-plug: `usr/lib/mdev/usbmount:320` → `flock -x /var/lock/check-for-update check-for-update --scan "$fwup_point"`; rescue mode (`usbmount:323`) additionally passes `--ignore-version`.
- Boot scan of the onboard storage: `etc/init.d/mount-storage.sh:30` → `check-for-update --scan /storage/flash`; the directory is made `root:storage` mode 775 (`mount-storage.sh:24-25`, models with the "Onboard Storage" feature) and group `storage` contains the `brightsign` application account (`etc/group:50`).

**Scope of the bypass.** It applies to packages with no `sig_*` member. A package that carries an invalid
`sig_*` member still goes through the loop and is rejected (`0x2604a` → next signature, `0x26034 beq.w 0x261d4`
when all of them failed); this was established from the disassembly only. Devices with `Secure-keys: 1` reject the signature-less package
(verified dynamically below).

## Proof of Concept

1. Take a release for the platform, e.g. `impala-8.2.75-update.bsfw`. It is an `ar` archive whose last two
   members are the signatures (`sig_1`, `sig_1v`).
2. Remove both `sig_*` members with `poc/make_poc_disk.py` (which also packs the signature-stripped archive
   and the untouched release into a disk image when passed `--disk`). Note: while `hash_sha256` is the plain
   SHA-256 over the payload members, `check-for-update` compares `hash_sha256v`, whose exact formula has not
   yet been reproduced (see Verification notes #4); editing payload members without updating `hash_sha256v`
   triggers `Firmware hash mismatch`, so this PoC demonstrates signature bypass on a stripped vendor release.
3. Copy the file onto a USB stick / SD card as `<name>.bsfw` and plug it into a player whose
   `/proc/boardid` shows `Secure-keys: 0` (or write it into `/storage/flash` as the `brightsign` user). The
   updater logs `Allowing unsigned firmware update since this device is insecure.` and runs the package's
   installer as root.

What was actually executed is the emulation below: the real release with only `sig_1`/`sig_1v` removed
(sha256 of the result `5881c48ff631c1568f0c354a23131953183f1445c3a2462bb67ed1e0ac634bef`), run with the
vendor's own `--ignore-version` argument because the emulated device already runs 8.2.75.

## Emulation Verification

- **Level:** full-system QEMU (the generic `emu_boot_probe.py` reports `BootFail` for this firmware only because
  no web server listens on port 80; the vendor rootfs, its shell and its binaries run). The unmodified vendor
  rootfs is the read-only root of `qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 1024`, kernel
  `vmlinuz-6.1.0-50-armmp` (Debian 6.1.176-1), IotAgentQemu live harness, user networking with `restrict=on`.
- **Emulated hardware facts** (the VM has no BrightSign board): `/dev/mtd0` = Linux `nandsim` (official Debian
  module for that kernel, sha256 `b238b8b0…252c`), labelled `flash0.devid` in a mirrored `/proc/mtd`;
  `/proc/boardid` = a file whose `Secure-keys:` line is the only difference between the two runs.
- **Command** (host): `~/.conda/envs/iotverify/bin/python poc/emu_b07_13.py --rootfs <rootfs> --kmod nandsim.ko
  --guest-script poc/guest_emu.sh --extra-drive poc_disk.img --work-dir /tmp/b0713vm/r4 --log run.json --transcript run.txt --script poc/logs/guest_steps_run2.json`
  and in the guest: `check-for-update --ignore-version --scan /var/tmp/case` (`poc/logs/`).

| Case | `/proc/boardid` | Package | Result |
|---|---|---|---|
| S1 | `Secure-keys: 1` | release without `sig_1`/`sig_1v` | `Upgrade unsuitable: Firmware update lacks valid signature (renaming)` |
| **S0** | `Secure-keys: 0` | same file | **`Allowing unsigned firmware update since this device is insecure.` → `Applying update via fork+exec`** |
| G1 | `Secure-keys: 1` | original signed release | accepted (`Applying update via fork+exec`), no "Allowing unsigned" line |

![image](image/4_emulation.png)

In S0 the installer taken from the unsigned package really ran as root: `/var/run/apply-firmware-update.sh`
(5881 bytes) has sha256 `7ac93dc831972dc57149f31c03dbabc66757c562f7123424e9eb94faf8c1962a`, identical to the
`applyfw.sh` member inside the package, and the package was renamed `*_incompatible` — a suffix that only
`applyfw.sh:105` (`Checks failed` → `maybe_rename incompatible`) produces in this firmware, a point the
installer reaches after its own unpacking and digest steps (`applyfw.sh:48-57`) when the chroot `checks.sh`
rejects the emulated board ID. The control cases S1 and G1 are shown here:

![image](image/5_emulation_control.png)

Not exercised in the VM: an attacker-modified payload (see Verification notes), the NAND write stage, and a
real device.

## Impact

If any deployed or improperly provisioned field units run with `Secure-keys: 0` (unverified; on units where
`Secure-keys: 0` is strictly an intentional factory/development mode that already enables unsigned updates and
`S70servers.sh` root `telnetd`, the vendor may treat this behaviour as by design), `check-for-update` accepts a
`sig_*`-less `.bsfw` and executes its `applyfw.sh` as root once `hash_sha256v` matches. Achieving arbitrary
payload execution rather than re-running a signature-stripped vendor script additionally requires reproducing
the key-less `hash_sha256v` digest formula. CVSS `7.0` (`CVSS:3.1/AV:L/AC:H/PR:L/UI:N/S:U/C:H/I:H/A:H`) uses
`AC:H` for the required and unverified `Secure-keys: 0` provisioning precondition (and `PR:L` for local
`brightsign` group write access to `/storage/flash`); the physical USB/SD variant is `6.4`
(`CVSS:3.1/AV:P/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).

## Suggested Remediation

1. Treat a missing `secure_keys` flag as "secure" (fail-closed) in `check-for-update` and require a valid
   `sig_*` member for every package; if an unsigned development mode must exist, bind it to a physical
   confirmation (e.g. a service button held during the scan) instead of a flag in `/proc/boardid`.
2. Provision secure keys on all shipped units and do not derive the updater's behaviour from
   `Secure-keys: 0` in `hotplug-mount.sh` / `S70servers.sh`.
3. Add an anti-rollback counter so that a validly signed old release cannot be re-applied via
   `--ignore-version` / rescue mode.

## References

- Firmware URL: https://bsncloud.s3.amazonaws.com/public/impala-8.2.75-update.bsfw
- Firmware ID: B07-13 (analysis: `analysis_batch_07/runs/B07-13/report.md`)

## Verification notes

Re-verified against the real firmware file (read-only; sha256 matches): ar layout and member sizes, manifest
digest (`hash_sha256` = SHA-256 of the concatenated payload member data, `2a1b0d7e…1329`, reproduced by
`poc/make_poc_disk.py`), the disassembly of `0x25fe4`–`0x26290` and `0x1d4a0`–`0x1d5b0`, the three strings and
the script line numbers. Emulation transcripts: `poc/logs/emulation_run2_S1_S0_G1.txt` and
`emulation_run3_S0_installer.txt` (S0 reproduced twice). Corrections / refinements to the original report:

1. `/storage/flash` ownership and mode are set at `mount-storage.sh:24-25` (not `:32-33`), inside the
   `has-feature "Onboard Storage"` block started at line 19.
2. The bypass needs a package **without any `sig_*` member** (`0x25ff0`–`0x25ff2`); an invalid signature does
   not take this path. The original wording ("any unsigned .bsfw") holds for stripped packages.
3. The report mixes virtual addresses and file offsets (e.g. the six key locations are listed as "file
   offsets"); in this ELF vaddr = file offset + 0x8000. The reported code addresses are virtual addresses and
   were confirmed as such.
4. The updater compares the calculated digest with the **`hash_sha256v`** member: a hand-built archive that
   only contains `hash_sha256` produced `Firmware expected hash: ` (empty), with both members the printed
   expected hash was the `hash_sha256v` content. The formula behind `hash_sha256v` (`7a6c09da…47f` in the
   release) was not reproduced, so an attacker-modified package could not be built for the VM; the emulation
   therefore used the genuine release with the signatures removed. That the hash is key-less (plain SHA-256
   over package content, recomputable by an attacker) follows from the binary, not from a dynamic test.
5. Not verified: whether production units ship with `Secure-keys: 0`. The code and the vendor scripts treat
   the flag as the "insecure device" switch, so the vendor may regard unsigned updates on such units as
   intended behaviour; the security relevance depends on that provisioning state.
6. The report's other findings (no anti-rollback, dropbear `-B`, write-after-verify residues) were not
   re-verified and are not part of this report.
