# Epiphan Pearl Nano — Unsigned firmware update: an attacker-modified `.bfrm` passes the vendor installer and runs package-supplied hooks as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (OTA path: the attacker must control or impersonate the update server); 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (administrator upload path) |
| Affected firmware | `frm-4-24-7-PearlNano-261110_79698d4-X3.bfrm` (Pearl Nano / X3, firmware 4.24.7, revision 261110_79698d4) |
| SHA-256 | `a34426e66894bd393a13d9d701b7505c6fe1d8f5ff3721e8c24900d793423582` |
| Vendor | Epiphan Video |
| Firmware ID | B05-05 |
| Report date | 2026-12-29 |

## Summary
The Pearl Nano firmware package (`.bfrm`) is a plain, uncompressed POSIX tar archive whose only integrity structure is an MD5 manifest (`md5sum`) stored inside the same archive; nothing in it is signed. The installer that every update entry point converges on (`/sbin/up2date` → `/etc/scripts/unlocked/up2date`) checks a package only with `md5sum -c` against that package-internal manifest and a string comparison of three platform fields, then copies every file of the package to the boot partition and sources the package-supplied `up2date.pre` / `up2date.post` as root. An attacker who can get a `.bfrm` onto the device — by controlling or impersonating `updates.epiphan.com` (OTA service, no device credentials needed), or with an administrator session on the Web/REST API — therefore installs boot images and a root filesystem of their choice and gains root code execution through `up2date.post`. This was confirmed in full-system QEMU emulation with the unmodified vendor updater: a repackaged firmware with a re-computed manifest was accepted ("Update completed successfully") and its `up2date.post` ran with uid 0, while the same modification with the original manifest was rejected.

## Vulnerability Details
**Package format.** `file` reports `POSIX tar archive (GNU)`. Members: `BOOT.BIN` (Xilinx Zynq UltraScale+ MPSoC boot image, reported *unencrypted*), `image.ub` (U-Boot fitImage), `rootfs.sfs` (SquashFS 4.0, zstd), `VERSIONS`, `uEnv.txt` (U-Boot boot arguments), `up2date.pre` and `md5sum`. There is no signature file, and the fitImage contains only `hash-1 { algo = "sha1" }` nodes — no `signature-*` node (`emulation_evidence/fit.txt`). The rootfs has no `gpg`/`swupdate`/`rauc`/`ucert`/`mender`; `openssl` exists but is not referenced by the installer, `sbin/up2date`, the firmware REST API or the OTA updater.

**Installer.** `rootfs/sbin/up2date:2` execs `/etc/scripts/run_with_boot_lock` (`exec flock /var/lock/boot..LCK "$@"`, line 3), which runs `rootfs/etc/scripts/unlocked/up2date`:
1. Line 148 remounts `/boot` read-write; line 163 unpacks the archive with `tar -C "$WORK_DIR" -xvf "$FRM_FILE"`.
2. **Line 170 is the only verification step:** `awk ... "$WORK_DIR"/md5sum | md5sum -c || err 5 "Failed to verify firmware"`. The manifest is read from the directory the package was just unpacked into, so it is supplied by whoever built the package.

![image](image/1.png)

3. Lines 172–186 call `compare_platform` (lines 53–60), a string comparison of `FIRMWARE_PLATFORM`, `HARDWARE_PLATFORM` and `DEVICEID` taken from `VERSIONS`. No version is compared.
4. Line 197 sources the package's `up2date.pre`; lines 206 and 218 move the unpacked directory to `/boot/update` and then **every top-level file** into `/boot`. Files that are not listed in `md5sum` are never checked (the stock manifest lists six files).
5. Line 224 sources `/boot/up2date.post` as root — a file the stock package does not even contain.

![image](image/2.png)

**Entry points (all end in the same script).**
- Web/REST: `POST /system/firmware`, `rootfs/wui/wwwroot/api/system.firmware.php:39-68`, gated by `API::RW(ACFeature::SystemMaintenance)` (administrator session). Line 44 calls `exec_ex('up2date', ...)`; exit codes 4/5/6 are reported as `Bad firmware: integrity check failed` (line 47), i.e. the API only ever promises integrity; lines 62–67 reboot the device.
- OTA service `frm_updater` (`null::respawn:/sbin/supervise.sh frm_updater` in `rootfs/etc/init/inittab_frm_updater`): `rootfs/service/frm_updater/updater` downloads the `link` of the JSON served at `UPDATEURL` (`https://updates.epiphan.com/`, `VERSIONS`) with Guzzle `verify => true` (lines 93, 99, 266). The only check of the downloaded file is a plain MD5 compared with the `md5` field of the same server response, and it is skipped entirely when that field is absent (line 286). `installFirmwareFile()` then calls `/sbin/up2date` (line 306) and reboots (line 313).
- CLI: `up2date <file>` over SSH.

![image](image/3.png)

**Related weaknesses in the same chain.** There is no anti-rollback: the only version gate is the plugin `rootfs/etc/up2date.d/x3-phy-check` (lines 33–34), which enforces a minimum version only when the `eth0` PHY is an `Intel XWAY PHY11G` or a `KSZ9131`. The OTA updater embeds the shared secret `$secret = 'fdeb8b01de0b89e2717ea927f8c5f3f6'` (`updater:90`) for its `x-epi-checksum` header; that header only makes serial-number scanning harder and does not authenticate firmware.

## Proof of Concept
`poc/make_poc.py` builds two packages from the original firmware with the Python standard library:

| Package | Contents | Expected |
|---|---|---|
| `control.bfrm` | `VERSIONS` and `uEnv.txt` with modifications, plus the **original** manifest lines for them | rejected |
| `evil.bfrm` | the six stock files, with `FIRMWARE_VERSION="0.0.0-b05-05-poc"` in `VERSIONS` and a comment appended to `uEnv.txt`; a new `up2date.post` that prints a line and writes `/tmp/poc/PWNED`; a **re-computed** `md5sum` that, like the stock one, does not list `up2date.post` | accepted |

`evil.bfrm` is 158,556,160 bytes, the size of the vendor package (sha256 `b4a4ff68b66451b50d187cf1eebea7a3ee6d9fe120ed54766d01b8c501ea429c`); `control.bfrm` is 10,240 bytes (sha256 `a6b3fe36f983053e3ba003b7b703a541145c7e273cb049d998ad1f98f5a07020`). Both are deterministic. Reproduce (one VM, about 4 minutes; everything is written below the scratch directory, which can be deleted afterwards):
```sh
bash poc/reproduce.sh /path/to/frm-4-24-7-PearlNano-261110_79698d4-X3.bfrm /tmp/b05-05
```
The emulated device runs `/sbin/up2date /boot/poc/control.bfrm` and then `/sbin/up2date /boot/poc/evil.bfrm` with its unmodified vendor scripts; the captured transcript is `emulation_evidence/poc_run/poc-transcript.txt` (shown below). The script was re-run once from an empty scratch directory after the report was written: same package hashes, same result, 206 s (`emulation_evidence/poc_run/replay-reproduce.log`).

## Emulation Verification
- **Level:** full-system QEMU — `qemu-system-aarch64 -M xlnx-zcu102 -accel tcg -smp 4 -m 2048` (QEMU 10.2.1), architecture aarch64. `tools/emu/emu_boot_probe.py` answers `UnsupportedArch` for this image (the IotAgentQemu harness has no aarch64 support), so the machine was assembled with the vendor kernel (`poc/emu/*.py`, same construction as the earlier lab run in `emulation_evidence/`).
- **Guest:** vendor ARM64 kernel 4.19.0-xilinx-v2019.2 and vendor DTB taken from `image.ub` (DTB reduced to the nodes QEMU implements), vendor initramfs, vendor rootfs (`rootfs.sfs` raw on partition 2, mounted read-only under a tmpfs overlay by the vendor `/init`), and a boot partition holding the files of the original `.bfrm` plus the two crafted packages in `/boot/poc`. The only guest-side change is an extra initramfs whose `init` is the vendor `init` plus a hook started by BusyBox `init` right after `rc.sysinit` (`emulation_evidence/poc_run/init.diff`, `poc/emu/guest-poc.sh`). No vendor binary, script or configuration was modified: inside the guest `md5sum /etc/scripts/unlocked/up2date` prints `7255e89e5d818ef7d029d843fdeb9561`, identical to the value computed on the host from the extracted rootfs.
- **Command** (full line in `emulation_evidence/poc_run/qemu.cmd`):
```
qemu-system-aarch64 -name B05-05-poc -M xlnx-zcu102 -accel tcg -smp 4 -m 2048 -no-reboot \
  -kernel Image -dtb qemu.dtb -initrd poc.cpio -drive file=sd.img,format=raw,if=sd,index=0,snapshot=on \
  -append 'console=ttyPS0,115200 ... BOOTDEV=/dev/mmcblk0p1 ROOTDEV=/dev/mmcblk0p2 loglevel=7 panic=-1' \
  -nic user,model=cadence_gem,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:45115-10.0.2.15:80 \
  -serial file:console.log -serial file:guest.log
```
- **Observed** (run of 2026-12-29 04:57:52–05:01:22 CST, 209 s; files in `emulation_evidence/poc_run/`):
  1. `control.bfrm`: `VERSIONS: FAILED`, `uEnv.txt: FAILED`, `md5sum: WARNING: 2 of 2 computed checksums did NOT match`, `Failed to verify firmware`, exit code 5. The MD5 manifest is the only gate.
  2. `evil.bfrm`: `Verifying update...` → six times `OK` → `partition size: 432013312` / `rootfs size: 135831552` → `Substituting files. Do NOT interrupt...` → `[up2date.post] ATTACKER HOOK EXECUTED: uid=0 on PLNXXXXXXXX` → `Update completed successfully. You can reboot the system.`, exit code 0.

![image](image/4_emulation.png)

  3. After the install `/boot` holds the attacker's `up2date.post` (310 bytes), `VERSIONS` with `FIRMWARE_VERSION="0.0.0-b05-05-poc"` (a downgrade was accepted; the emulated `eth0` has none of the two PHYs the plugin checks), the modified `uEnv.txt` and the attacker's `md5sum`, and the hook's marker file exists. The vendor Apache answered `302 Found → /admin/passwords.cgi` on the forwarded port 75 s after the install.

![image](image/5_emulation.png)

| Static finding | Dynamic result |
|---|---|
| Only check is `md5sum -c` against the package-internal manifest (line 170) | Confirmed: stale manifest → exit 5; re-computed manifest → accepted |
| No barrier besides three platform strings (lines 172–186) | Confirmed: `FIRMWARE_VERSION 0.0.0` accepted |
| All files moved to `/boot`, `up2date.post` sourced as root (lines 218, 224) | Confirmed: hook printed `uid=0`, marker file written |
| OTA check = MD5 from the server JSON, skipped if absent (`updater:286`) | Not exercised (needs the update server or a TLS man-in-the-middle) |
| REST upload requires an administrator session (`system.firmware.php:39`) | Not exercised (static only) |

**Not verified / lab limits.** The kernel was booted directly; `BOOT.BIN` (PMU/FSBL/U-Boot), the real boot chain, the ZynqMP secure-boot eFuses and the behaviour after the reboot were not exercised. QEMU's ZynqMP model has no eMMC boot partitions, video circuitry or PHY hardware (`emulation_evidence/README_run.md`), so the PHY-dependent downgrade gate cannot be evaluated in emulation. The packages were placed on the boot partition instead of being delivered over the network. A first attempt stopped with `mv: write error: No space left on device` because the emulated card was too small for a second copy of the package (`emulation_evidence/poc_run/attempt1-nospace-guest.log`); after enlarging only the emulated card the install completed.

## Impact
Whoever can supply a firmware image replaces `BOOT.BIN`, `image.ub` and `rootfs.sfs` on the boot partition and executes `up2date.post` as root during the install. After the reboot the device runs the attacker's operating system: on a Pearl Nano — a video encoder that captures presentation and classroom video and is typically joined to the LAN with RTMP/SRT/RTSP and cloud streaming credentials (Kaltura, Panopto, Zoom, YuJa) configured on it — this means full control of the device and of everything it captures or stores, and a foothold for lateral movement into the production network. `uEnv.txt` additionally controls the U-Boot boot arguments, which gives the attacker a hook at the earliest boot stage. Because TLS is the only protection of the OTA channel, a compromise of the update server (or of the storage it serves) would reach every device that checks for updates, and the absence of anti-rollback lets an attacker re-install an old, vulnerable firmware after a fix. A Web/REST administrator gets the same result through `POST /system/firmware`, i.e. the Web-UI role is effectively a firmware-level role.

## Suggested Remediation
1. Sign the firmware and verify the signature on the device before anything is written: e.g. a detached signature over a manifest of SHA-256 hashes (replacing the MD5 file), verified in `up2date` and additionally in `frm_updater` before the file is handed to the installer; for the boot stage use a signed FIT (`CONFIG_FIT_SIGNATURE`) and ZynqMP secure boot (RSA authentication of `BOOT.BIN`, key hash in eFuses). The public key must live outside the replaceable package.
2. Install only the files of a verified manifest: reject archives containing unknown files, and either drop `up2date.pre` / `up2date.post` or require them to be covered by the signature. Never source a file that was not verified.
3. Enforce a monotonic version (anti-rollback) on all hardware variants instead of two PHY types, remove the hard-coded HMAC secret from the image, and pin the update server's certificate as defence in depth.

## Verification notes
- The firmware was re-extracted on the server (tar, `unsquashfs` 4.7.5). SHA-256 and the in-package MD5 manifest match; `rootfs.sfs` has the same sha256 (`666fb7ff…`) as in the earlier lab run (`emulation_evidence/poc_run/static-evidence.txt`, `verification.txt`).
- All line numbers quoted by the analysis report were confirmed: `up2date` 53–60, 148, 167–170, 172–186, 197, 218, 224; `system.firmware.php` 39–68, 44, 47; `updater` 93/266, 286, 306; `x3-phy-check`.
- **Correction:** the hard-coded secret is at `service/frm_updater/updater:90` (HMAC on line 91), not line 84 as written in the analysis report and `verdict.json`; line 84 is a query-parameter line (`'v' => sysinfo_get_string('version')`). A second `'verify' => true` exists at line 99.
- Open point 1 of the analysis report (how `rootfs.sfs` reaches the root partition): the initramfs `init` embedded in `image.ub` contains `upgrade_rootfs()` (lines 214–264, `BOOT_STAGE=upgrade`), so the boot-partition handling lives in the initramfs as suspected; it was not analysed further and not exercised in emulation.
- The analysis verdict is `NO_VERIFY` (`keep=false`, meaning there is no signature check to bypass or to mismatch). This report documents the missing verification itself as the vulnerability, with the installer behaviour confirmed dynamically.

## References
- Firmware URL: https://updates.epiphan.com/downloads/firmware/X3_PearlNano/frm-4-24-7-PearlNano-261110_79698d4-X3.bfrm
- Firmware ID: B05-05
- CWE-347 Improper Verification of Cryptographic Signature: https://cwe.mitre.org/data/definitions/347.html
- CWE-345 Insufficient Verification of Data Authenticity: https://cwe.mitre.org/data/definitions/345.html
- Emulation evidence: `emulation_evidence/` (earlier boot to the Apache setup page) and `emulation_evidence/poc_run/` (this PoC run)
