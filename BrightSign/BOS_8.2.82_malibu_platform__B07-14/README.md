# BrightSign BOS 8.2.82 (malibu) — `check-for-update` applies an unsigned `.bsfw` when the player reports `Secure-keys: 0`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (verified path: USB stick on a `Secure-keys: 0` player; network variants in Impact) |
| Affected firmware | malibu-8.2.82-update.bsfw (BrightSign OS 8.2.82, malibu platform) |
| SHA-256 | 80697248e933e4a872e0d9e1c97f8b25b8a3b6f07d386ed93ae7789804384851 |
| Vendor | BrightSign |
| Firmware ID | B07-14 |
| Report date | 2026-12-28 |

## Summary

BrightSign OS update packages (`.bsfw`) are checked by `/usr/bin/check-for-update` against an RSA-2048 signature over a SHA-256 digest, but the check is only enforced when `/proc/boardid` reports `Secure-keys: 1`. When the line reads `Secure-keys: 0` and the package contains no `sig_*` member at all, the updater logs "Allowing unsigned firmware update since this device is insecure." and applies it: the package's `applyfw.sh` is written to `/var/run/apply-firmware-update.sh` and executed as root. An attacker who can put a file on a volume the updater scans — a USB stick (`lib/mdev/usbmount:318-324`), the onboard `/storage/flash`, or a download through the DWS `download-firmware` route — can therefore install arbitrary firmware, bootloader included, on such a player. Running the unmodified updater under qemu-user confirmed it: the unsigned PoC was accepted and its script ran with uid 0 on a `Secure-keys: 0` device state, while the same package was rejected on `Secure-keys: 1`.

## Vulnerability Details

Unless noted otherwise, addresses are virtual addresses in `/usr/bin/check-for-update` (member `v_ma_rootfs`; aarch64, stripped, non-PIE, file offset = VA − 0x400000).

**What is verified.** A `.bsfw` is a plain `ar` archive (18 members in the shipped image). `FirmwareUpdate::ArchiveHasher::OnFile` (0x428228) feeds every member except `hash_*` and `sig_*` into SHA-256 as `"\n<" + name + ">\n\n" + content` and takes `hash_sha256v` as the expected value. The routine at 0x4287f0 (called at 0x428cac) compares the two (0x4288fc) and throws `FirmwareUpdate::MalformedFileException("Firmware hash mismatch")` on a difference. The `sig_*` members are RSA-2048 PKCS#1 v1.5 signatures over that digest, verified with libgcrypt in the loop at 0x428910–0x4289bc against the two BrightSign keys embedded at 0x44e3a8 and 0x44e4d8. For the shipped image `poc/bsfw.py` recomputes the digest as `bea9d0a945655b86…44be82c2a` (equal to `hash_sha256v`) and verifies `sig_1v` with the key at 0x44e3a8. The digest is an unkeyed hash, so an attacker can always build a self-consistent package; only a valid signature is out of reach — and the absence of any signature is exactly what is not treated as an error.

**The fail-open branch.** After the digest comparison the routine inspects the list of `sig_*` members collected from the package. If that list is empty it does not fail. It loads the `HardwareConfig` singleton and tests one byte, the `Secure-keys` flag; when the flag is clear it prints the "Allowing unsigned firmware update…" message and returns success. Only when the flag is set does control reach the verification loop, which with no signature to check ends in `FirmwareUpdate::UnsuitableFileException("Firmware update lacks valid signature")` (0x428a2c).

![image](image/1_fail_open.png)

A package that carries a `sig_*` member which does not verify goes through the loop on both device states and is rejected (R4, R8 below). The bypass therefore needs the `sig_*` members removed, not forged.

**Where the flag comes from.** The `HardwareConfig` constructor (0x41c3e8) initialises both `Secure-keys` and `Secure-boot` to 1 and then parses `/proc/boardid` line by line; the value of the `Secure-keys:` line is stored at offset 0xC4.

![image](image/2_secure_keys_flag.png)

The kernel prints that line from the device-tree property `brightsign-secure-keys` (format string at 0xacccb0 of the decompressed `p_ma_kernel`), and BOLT (`p_ma_bolt`) carries both that property name and the variable `BS_SECURE_KEYS`, so the flag is ultimately a bootloader setting of the unit.

**Precondition and scope.** The weakness applies to players whose `/proc/boardid` reports `Secure-keys: 0`. BrightSign's own scripts treat such units as "not secure": `etc/init.d/S70servers.sh:5-6` starts a `/bin/sh` telnetd on them when a port is configured ("We can't start a /bin/sh telnetd if we're secure") and `usr/lib/mdev/hotplug-mount.sh:19-21` lets them load unsigned firmware blobs. The updater, however, runs as root and hands full control of the unit to whoever places a file on a scanned volume. Whether retail players leave the factory in this state cannot be read from the image, so it is stated here as a precondition rather than as a default (see Verification notes).

**How an attacker reaches the updater.** `check-for-update` runs as root whenever a storage volume is mounted by the hotplug script or at boot, and picks up every `*.bsfw` (also `.bos`, `.rok`) in the scanned directory:

- `lib/mdev/usbmount:318-324` — USB mass storage or SD card; `--ignore-version` in rescue mode.
- `etc/init.d/mount-storage.sh:30` — boot-time scan of the onboard `/storage/flash` (`root:storage`, mode 775).
- DWS `GET /api/v1/download-firmware?url=…` (supervisor bundle `2021-06-23T18-27-20.974Z.js`: route on line 405, handler `downloadFWFile` on line 350) — downloads a `.bsfw` from an `http`, `https`, `file` or `ftp` URL onto the storage volume and reboots; the start-up scan then picks it up. The route accepts a valid `x-api-key`, the DWS password, or no credential at all when the configured DWS password is blank.

![image](image/3_entry_usbmount.png)

**Execution as root.** On acceptance `Apply()` (0x429560) writes the `applyfw.sh` member to `/var/run/apply-firmware-update.sh` (mode 0777 as requested), sets `EXTRACT_UNSAFE_SYMLINKS=1`, logs "Applying update via fork+exec" and calls `SpawnProcess::Execute(0x123)` (0x434050). The constructor at 0x429078 initialises the object's drop-privileges member (+0x58) to false and nothing changes it, so the child skips the `setgroups/setgid/setuid/cap_set_proc` sequence at 0x4344ec–0x4345b4 and goes straight to `execvp` (0x434260) with the updater's credentials. The script receives the package path as `argv[1]`. In the official image it pivots into the package's own `fwup_fs_ma` and writes `p_ma_bolt`, `p_ma_kernel`, `v_ma_rootfs` and the other partitions; all of these come from the package and are attacker-controlled once it is accepted.

## Proof of Concept

`poc/build_poc.py` (Python 3, standard library only) builds the packages; `poc/unsigned-poc.bsfw` (1516 bytes, SHA-256 `4aabab4347a99bf29062e5e0720e693ba5f9cacd8206bf70a56c6eaac4dd9ab3`) is the ready-made unsigned package.

```sh
python3 poc/build_poc.py out/ malibu-8.2.82-update.bsfw        # six PoC packages, see poc/README.md
python3 poc/bsfw.py digest poc/unsigned-poc.bsfw              # FRAMED DIGEST MATCH (attacker's hash_sha256v)
python3 poc/bsfw.py digest malibu-8.2.82-update.bsfw          # FRAMED DIGEST MATCH (vendor's hash_sha256v)
python3 poc/bsfw.py verify malibu-8.2.82-update.bsfw <rootfs>/usr/bin/check-for-update
                                                               # sig_1 -> key[2] over legacy digest, sig_1v -> key[2] over framed digest
```

1. Build `unsigned-poc.bsfw`: an `applyfw.sh` that writes `/var/run/pwned_marker` with `id -u` and `uname -m`, a placeholder `v_ma_rootfs`, the four `info_*` members, and a recomputed `hash_sha256v` (`7797e3034e8cb7d61c452c7097cd16eea124fe7cf395f39fb8d243c9629d6f1b`). It has no `sig_*` member.
2. Copy the file to the root directory of a USB stick.
3. Insert the stick into a player whose `/proc/boardid` shows `Secure-keys: 0`. The hotplug script runs `check-for-update --scan /storage/usb`; the updater logs `Allowing unsigned firmware update since this device is insecure.` and runs the attacker's script as root, which creates the marker with `uid=0`.

Steps 1–2 are offline. Step 3 was not carried out on real hardware; the device-side behaviour is reproduced with the vendor's unmodified updater in the emulation below. No device or network was touched.

Control packages from the same script: `badhash-poc.bsfw` (wrong `hash_sha256v`), `fakesig-poc.bsfw` (garbage `sig_1v`), `tampered-original.bsfw` (official image with one byte of `info_version` changed), `patched-official-nosig.bsfw` (tampered image, hash recomputed, `sig_*` removed) and `patched-official-stalesig.bsfw` (tampered image, hash recomputed, old signatures kept).

## Emulation Verification

Level 2 (qemu-user component emulation); the image is aarch64, for which the Level-1 full-system harness has no kernel. `poc/emu/run_emulation.sh` copies the extracted `v_ma_rootfs` to a scratch directory, gives the copy a synthetic device state and runs the unmodified updater the way `usbmount` does — one run per case, each in its own user, mount, network and PID namespace with an empty network stack:

```sh
unshare -Urmnpf --kill-child /usr/bin/python3 poc/emu/chroot_exec.py <jailed rootfs> \
    --preload /tmp/ioctl_shim.so --bind /dev/null:/dev/null -- \
    /tmp/qemu-aarch64 -L / /usr/bin/check-for-update --scan /storage/usb
```

Emulation aids (none of them touches the verification code): `/proc/boardid` and `/proc/mtd` are text files written by `mkdevice.sh` (`Secure-keys` set to 0 or 1 per case); `/dev/mtdN` are plain files whose `MEMGETINFO`/`MEMGETBADBLOCK` ioctls are answered by an `LD_PRELOAD` shim (`ioctl_shim.c`); three symlinks (`/bin/sh`, `/usr/bin/id`, `/usr/bin/uname`) are repointed at a native trampoline because qemu-user 10.2 does not re-exec itself on a guest `execve`. Hashing, signature verification and the `Secure-keys` decision are executed by the vendor binary itself (SHA-256 `277a22daca5757407a00dfb549063bee40e6b56698fcdb2bd9513f72c06a617d`).

| Case | `Secure-keys` | Package | Result |
|---|---|---|---|
| R1 | 0 | `unsigned-poc.bsfw` | "Allowing unsigned firmware update…"; script executed, marker contains `uid=0 machine=aarch64` |
| R2 | 1 | `unsigned-poc.bsfw` | "Firmware update lacks valid signature"; file renamed `*_unsuitable` |
| R3 | 0 | `badhash-poc.bsfw` | "Firmware hash mismatch"; file renamed `*_corrupt` |
| R4 | 0 | `fakesig-poc.bsfw` | "Firmware update lacks valid signature" |
| R5 | 0 | `tampered-original.bsfw` | "Firmware hash mismatch" (calculated `4e47f695…`, expected `bea9d0a9…`) |
| R6 | 1 | original `malibu-8.2.82-update.bsfw` | accepted (valid signature); vendor `applyfw.sh` starts and exits 126 in the sandbox |
| R7 | 0 | `patched-official-nosig.bsfw` | "Allowing unsigned firmware update…"; accepted |
| R8 | 1 | `patched-official-stalesig.bsfw` | "Firmware update lacks valid signature" |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

The complete captures are in `poc/emu/output/` (`R1-…txt` to `R8-…txt`; `matrix.txt` is the output of `poc/emu/matrix.sh` over them). The synthetic device states keep `Secure-boot: 0` and vary only `Secure-keys` (0 or 1), the byte the fail-open branch reads. Not emulated: the flash writes and reboot performed by the vendor `applyfw.sh` (in R6 and R7 it exits with 126 because the sandbox cannot start every program the script calls, after the updater has accepted the package) and the DWS download route; both rest on the static analysis above.

## Impact

On a player with `Secure-keys: 0`, anyone who can place a `.bsfw` on a scanned volume installs arbitrary firmware with root privileges. The package's `applyfw.sh` runs as root and can replace the bootloader, kernel and root file system, which gives the attacker persistent code execution at the lowest level, full control over what the player shows, stores and sends, and the ability to brick it. What a boot chain with `Secure-boot: 1` would do with replaced images was not examined. Players reporting `Secure-keys: 1` are not affected: there every package must carry a valid BrightSign signature (R2, R8).

The CVSS vector scores the verified path, a USB stick inserted into such a player (AV:P, no privilege, no user interaction). Scored for the network path instead — `download-firmware`, reachable with the DWS password or API key, or without credentials when the DWS password is blank — the same impact gives 8.8 (`AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`) or 9.8 (`AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`); these variants were not exercised in emulation.

## Suggested Remediation

1. Require a valid `sig_*` member for every package on every unit: remove the branch at 0x4289c0–0x4289f8 so that a package without signatures ends in `Firmware update lacks valid signature`. If development units must stay open, make that an explicit per-device opt-in that is visible to the user and cannot be switched on from a package.
2. Treat a missing signature as an error where the package is parsed (`sig_*` is collected at 0x428330) rather than as a condition evaluated later against device state, and keep the existing fail-closed default for an unreadable `/proc/boardid`.
3. For players already in the field with `Secure-keys: 0`, ship a signed update that turns signature enforcement on, and restrict `download-firmware` to authenticated downloads of signed packages.

## Verification notes

Re-verified against the original `.bsfw` (read-only) with independent tooling: archive parsing and digest recomputation (`poc/bsfw.py`), RSA verification with the keys extracted from the binary, capstone disassembly of the updater (`poc/disasm.py`), the vendor scripts with their line numbers, and the emulation above. The analysis report `analysis_batch_07/runs/B07-14/report.md` is confirmed in its main finding. Differences and additions:

1. Scope: the report's "factory default (most players)" for `Secure-keys: 0` is an inference that the image cannot prove; this report states it as a precondition. What the image shows is that vendor scripts classify `Secure-keys: 0` units as not secure (`S70servers.sh:5-6`, `hotplug-mount.sh:19-21`) and that BOLT has a one-way `disable-secure-boot` command.
2. Address labels: the report's "VA 0x46640–0x46658, 0x465b0, 0x46500, 0x46549" are file offsets; those strings lie at VA 0x446640 (`scan`), 0x4465b0, 0x446500 and 0x446549. 0x480a88 is the address of the data symbol `shimmer::Singleton<HardwareConfig>::sm_instance`, not a GOT slot (the binary is non-PIE; `.got` is at 0x47ffd8).
3. The `HardwareConfig` constructor starts at 0x41c3e8 (the report cites 0x41c408, an instruction inside it), and the report does not mention that both flags default to 1.
4. Keys: the binary embeds six RSA-2048 public keys (0x44c818, 0x44c948, 0x44e3a8, 0x44e4d8, 0x454f80, 0x4550b0); the firmware path loads the pair at 0x44e3a8/0x44e4d8, and both `sig_1` and `sig_1v` verify under the key at 0x44e3a8.
5. Added by emulation: a present-but-invalid signature is rejected on `Secure-keys: 0` as well; the legacy `hash_sha256` is ignored (R7 was accepted with a stale one); `SpawnProcess::Execute` can drop privileges but `Apply()` does not request it; `applyfw.sh` lands with mode 0755 (0777 masked by the umask).
6. DWS: the report's remark that the default DWS password may be blank or the serial number was traced in code (API routes accept a valid `x-api-key`, the DWS password, or nothing when the password is blank), but the factory default of that password could not be determined and was not tested.
7. Not re-verified: the customer-key selection logic noted in the report (it lies downstream of the fail-open branch), the rescue-mode updater and the legacy `.rok` format.

## References

- Firmware URL: https://bsncloud.s3.amazonaws.com/public/malibu-8.2.82-update.bsfw
- Firmware ID: B07-14
- Analysis report: `analysis_batch_07/runs/B07-14/report.md` (verdict `VERIFY_BYPASS`)
- Reproduction material: `poc/` (see `poc/README.md`), emulation captures in `poc/emu/output/`
