# Epiphan Pearl Mini — Firmware update package is never signature-verified: `up2date` trusts a self-declared MD5 manifest, runs the unlisted `up2date.post` hook as root and stages an attacker-chosen kernel/rootfs

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (secondary: CWE-345 Insufficient Verification of Data Authenticity, CWE-494 Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `frm-4-24-7-PearlMini-261110_79698d4-G3.bfrm` (Firmware 4.24.7, revision 261110_79698d4, G3 platform, x86_64) |
| SHA-256 | `a3d8735f4a2f5a8fe04ace357a3404a69be7cba9877a27898088cf2ee5724a9c` |
| Vendor | Epiphan Video |
| Firmware ID | B05-06 |
| Report date | 2026-12-29 |

## Summary

The Pearl Mini firmware package (`.bfrm`) is a plain, unsigned tar archive. The installer `/sbin/up2date`
(`etc/scripts/unlocked/up2date`, run as root) has exactly one gate: `md5sum -c` against a manifest that is
carried inside the very same archive. There is no cryptographic signature at install time, none at
activation time (GRUB and the initramfs `/init` load whatever the installer staged), and the manifest does
not even cover itself or files it does not list — such a file (`up2date.post`) is copied to `/boot` and
sourced as root. Anyone able to hand a package to the updater — a Web UI account with read-write
*system maintenance* rights through `POST /api/system/firmware`, or an attacker who controls the update
server response of the OTA client — therefore gets arbitrary commands as root during the installation and
an attacker-chosen kernel and root file system on the next reboot. Both were reproduced in QEMU with the
unmodified vendor kernel, initramfs, rootfs and updater.

## Vulnerability Details

**Package format.** The sample is a GNU tar with seven members: `VERSIONS`, `bootlogo.ppm`, `grub.cfg`,
`linux` (bzImage 4.19.325 with a built-in initramfs), `rootfs.sfs` (SquashFS 4.0/zstd), `up2date.pre` and
`md5sum`. The last 1 KiB is zero (tar end blocks): no detached or embedded signature exists.
`md5sum` lists six files (`VERSIONS`, `bootlogo.ppm`, `grub.cfg`, `linux`, `rootfs.sfs`, `up2date.pre`)
and not itself.

**Installer — the only check.** `rootfs/etc/scripts/unlocked/up2date` unpacks the archive (line 163),
then verifies (line 170):

```sh
awk -v WORK_DIR="$WORK_DIR" '{print $1"  "WORK_DIR"/"$2}' "$WORK_DIR"/md5sum | md5sum -c || err 5 "Failed to verify firmware"
```

The hashes come from the package, so they only detect accidental corruption: recomputing them authorises any
content. Lines 172–186 compare `FIRMWARE_PLATFORM`/`HARDWARE_PLATFORM`/`DEVICEID` with the package's own
`VERSIONS` (a compatibility check, attacker-controlled as well). The optional plugin directory
`/etc/up2date.d` does not exist in this firmware (`run_plugins`, line 104, returns 0). Afterwards the
package controls the root shell: line 197 sources `up2date.pre`, line 218 moves **every** top-level file to
`/boot` — listed or not — and line 224 sources `up2date.post` as root.

![image](image/1.png)

**Entry points.** (1) Web UI / REST: `POST /api/system/firmware` requires read-write access to the
`system.maintenance` feature (`API::RW`, `wui/wwwroot/api/app.php:1073`) and executes the uploaded file
through `msudo` as root; the default is an immediate reboot, so the staged kernel/rootfs is activated
without further user action. (2) OTA: the resident `frm_updater` service downloads to
`/tmp/updater/firmware-update.bfrm` and calls `/sbin/up2date` (`service/frm_updater/updater:306`); its only
post-download check is an MD5 taken from the same server response and only if that field is present
(`updater:286`). TLS verification is on (`updater:266`), which protects transport, not the authenticity of
the package. Only the OTA path compares versions (`updater:609`); the upload path has no anti-rollback.

![image](image/2.png)

**Activation.** `grub.cfg` has no `check_signatures`. The initramfs `/init` (inside `linux`) sources the
permissive `boot.cfg` from the boot partition (line 166) and its `upgrade_rootfs()` copies
`/boot/rootfs.sfs` onto the raw root device with no verification at all — the vendor left a reminder in the
code: `#TODO: check md5sum before proceeding` (line 231) right before `cat "$ROOTFS_UPGRADE" >"$ROOTDEV"`
(line 244). The kernel config has `CONFIG_MODULE_SIG is not set` and no dm-verity, lockdown or IMA entries.

![image](image/3.png)

## Proof of Concept

`poc/build_poc.py` (Python stdlib) builds two packages from the official image without touching it:

| Package | Content | Purpose |
|---|---|---|
| `b05-06-poc.bfrm` | all seven official members byte-identical **except** `bootlogo.ppm` (last pixel byte `0f`→`f0`, its line in the package manifest recomputed) **plus** a new `up2date.post` that is absent from the manifest | listed file + recomputed MD5 passes; unlisted file is executed as root |
| `b05-06-control.bfrm` | `VERSIONS`, modified `bootlogo.ppm`, `grub.cfg`, `up2date.pre` and the *official* manifest entries for them | negative control: stale MD5 must be rejected |

The unlisted hook (629 bytes) is benign — it prints its identity and leaves a marker file:

```sh
echo "B05-06-POC up2date.post: running as $(id) on $(cat /proc/sys/kernel/hostname), uptime $(cut -d' ' -f1 /proc/uptime)s"
mount -o remount,rw /boot
echo "up2date.post ran as $(id -u) (uid) at ..." > /boot/b05-06-poc-post-ran.txt
mount -o remount,ro /boot
```

(`cleanup` at line 222 has already remounted `/boot` read-only when line 224 runs; root simply remounts it.)

```sh
cd <report_dir>
bash poc/reproduce.sh            # builds both packages, a virtual disk, boots it twice in QEMU (~50 s)
```

Expected (serial console of the emulated device, `emulation_evidence/up2date_run/boot1/console.log`):
control → `/tmp/update/bootlogo.ppm: FAILED` … `Failed to verify firmware`, exit code 5;
PoC → six times `OK`, `Substituting files. Do NOT interrupt...`,
`B05-06-POC up2date.post: running as uid=0(root) gid=0(root) on PLM00050601`,
`Update completed successfully. You can reboot the system.`, exit code 0.
In the real device the same two commands are issued by `system.firmware.php:44` (Web upload) or
`updater:306` (OTA); the web response for exit code 5 is `Bad firmware: integrity check failed`, for 0 `OK`.

## Emulation Verification

- **Level:** full-system QEMU (`qemu-system-x86_64` 10.2.1, q35, KVM, 2 vCPU, 2 GiB). The standard helper
  `tools/emu/emu_boot_probe.py` answers `UnsupportedArch` for x86_64, so the vendor `linux` bzImage —
  with its own initramfs — is booted directly and mounts the unmodified vendor rootfs; vendor updater,
  init and services are untouched (MD5 of the updater scripts inside the guest equals the extracted ones).
- **Command** (one VM at a time; `poc/run_vm.py`):
  `qemu-system-x86_64 -name B05-06-boot1 -machine q35 -accel kvm -cpu host -smp 2 -m 2048 -nodefaults -no-reboot
  -serial stdio -smbios type=2,manufacturer=Lab,product=PearlMini -kernel <linux>
  -append 'console=ttyS0,115200 loglevel=7 BOOTDEV=/dev/sda1 ROOTDEV=/dev/sda2 panic=5'
  -drive if=none,id=disk0,file=<sata.raw>,format=raw -device ide-hd,bus=ide.0,drive=disk0
  -device pcie-root-port,bus=pcie.0,id=rp3,addr=13.3 -netdev user,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:<p>-10.0.2.15:80
  -device igb,bus=rp3,addr=0.0,netdev=...` — isolated `restrict=on` network, port 80 forwarded to host
  loopback only. The disk holds the seven stock members, the two crafted packages and two lab files.
- **Lab hook (disclosed):** the stock `/init` sources `boot.cfg` from the boot partition (vendor feature,
  line 166); this file only starts `poc/lab.sh` in the vendor root, which waits for `sysinit.done` and runs
  the vendor `/sbin/up2date` on the packages. No vendor file was modified.
- **Observed, boot 1 — updater (`up2date_run/boot1/console.log:344-428`):**

| Step | Real output | Exit |
|---|---|---|
| [A] `/sbin/up2date /boot/b05-06-control.bfrm` | `/tmp/update/bootlogo.ppm: FAILED` · `md5sum: WARNING: 1 of 4 computed checksums did NOT match` · `Failed to verify firmware` | 5 |
| [B] `/sbin/up2date /boot/b05-06-poc.bfrm` | six lines `OK` incl. modified `bootlogo.ppm` · `Substituting files. Do NOT interrupt...` · `B05-06-POC up2date.post: running as uid=0(root) gid=0(root) on PLM00050601, uptime 20.27s` · `Update completed successfully. You can reboot the system.` | 0 |

  Afterwards `/boot` contains `up2date.post` (root:root 0755) and the marker written by the payload, and
  `GET /` on the forwarded port answers `HTTP/1.1 302 Found` (vendor Apache alive).

![image](image/4_emulation.png)

- **Observed, boot 2 — activation (cold boot of the same disk, `up2date_run/boot2/console.log:321-382`):**
  the stock `/init` prints `Upgrade rootfs (/.boot/rootfs.sfs) found` and `Writing new rootfs to device
  /dev/sda2: OK` for the image the updater had just staged from the crafted package — no check is run —
  the system boots to sysinit (12.9 s) and answers `302` again; the marker of the root payload is still in
  `/boot`. Host-side read-back (`up2date_run/readback.txt`): `/dev/sda2[0:174972928]` sha256
  `652a11b0…4884680` = `rootfs.sfs` of the package; `/boot` has `up2date.post` (629 B, uid 0) and the marker.

![image](image/5_emulation.png)

- **Static vs. dynamic:**

| Static claim | Dynamic result |
|---|---|
| `md5sum -c` of the in-package manifest is the only gate (line 170) | confirmed: stale MD5 rejected (exit 5), recomputed MD5 accepted (exit 0) |
| files absent from the manifest are neither checked nor rejected; `up2date.post` is sourced as root (218/224) | confirmed: unlisted hook ran as `uid=0(root)` and wrote to `/boot` |
| staged files are activated without verification (`/init` 228–248) | confirmed for the staging/activation path: `/dev/sda2` rewritten from the staged `rootfs.sfs`, system boots |
| Web upload requires an authenticated read-write session; OTA uses TLS | not exercised (no login, no upload, no HTTPS) |

- **Not verified:** the HTTP upload itself and the OTA download; a *content-modified* SquashFS or kernel
  (the PoC package carried the vendor's `linux`/`rootfs.sfs` byte-for-byte; only `bootlogo.ppm` and the added
  hook differed); G3 FPGA/GPIO hardware is not modelled by Q35 (vendor tools log assertion failures, boot
  continues). A stock-boot record made earlier is in `emulation_evidence/` (two boots, `GET /admin/passwords.cgi`
  → 200 `Reset passwords`).
- **Cleanup:** each VM is terminated by its own launcher (`qemu exit 0`), no QEMU process left, `_work/` removed.

## Impact

A user of the Web UI who is allowed to maintain the device — but is not an OS administrator (`sshd` is
key-only) — or an attacker who can answer the OTA client's update check obtains: command execution as root
on the running encoder **during** the installation (`up2date.pre`/`up2date.post` are sourced by the root
shell), full control of the operating system afterwards (attacker kernel + SquashFS rootfs are written to the
boot partition and activated by the next reboot, which the upload endpoint triggers by default), a persistent
foothold on the boot/config partition, and the ability to downgrade to any older release (no anti-rollback on
the upload path). On a video-capture/appliance product this means intercepted or altered audio/video streams,
captured streaming, LDAP/SAML and NTP credentials, and a foothold on the production network. Integrity and
availability of the device are total (I:H/A:H); confidentiality is limited only by what the appliance handles.

## Suggested Remediation

1. Sign the package (e.g. an Ed25519/RSA-PSS signature over a canonical manifest that lists every file by
   name and SHA-256, including `up2date.pre`/`up2date.post` and the manifest itself) and verify it with a
   vendor public key stored in the boot image **before** anything is unpacked or sourced; fail closed.
2. Verify the same signature in the initramfs before writing `rootfs.sfs` to the root device (resolve the
   `#TODO` at `/init:231`), and chain trust from firmware (UEFI secure boot / signed GRUB and kernel).
3. Reject any archive member that is not listed in the signed manifest, add an anti-rollback version floor,
   and make the OTA client require the signature instead of an optional MD5 from the server response.

## References

- Firmware URL: https://updates.epiphan.com/downloads/firmware/G3_PearlMini/frm-4-24-7-PearlMini-261110_79698d4-G3.bfrm
- Firmware ID: B05-06
- Evidence: `emulation_evidence/` (stock boot), `emulation_evidence/up2date_run/` (updater run), `poc/` (scripts)

## Verification notes

Re-verified on the real image (read-only): tar members and manifest; `etc/scripts/unlocked/up2date` lines
170/197/218/224; `/etc/up2date.d` absent; `wui/wwwroot/api/system.firmware.php:39-46`; `service/frm_updater/updater:266/286/306/609`;
kernel config; built-in initramfs `/init` extracted from `linux` (gzip payload at 0x42C8, initramfs at
vmlinux offset 0x1571B50). Corrections to the original analysis report:
- "SRC_DIR shift at lines 207-212" is actually lines 204-206; the MD-15832 downgrade comment is at lines
  212-216 (report: 202-208). Conclusions unchanged.
- New evidence for "activation has no verification": direct code in the initramfs `/init` (`upgrade_rootfs()`,
  lines 214-262, `#TODO: check md5sum before proceeding`), previously inferred from GRUB/kernel strings only.
- New detail: `up2date.post` runs after `cleanup` has remounted `/boot` read-only; being root it can remount.
- The lab used a vendor feature (`/init` sourcing `boot.cfg`) as its command channel; this is not part of the
  vulnerability and is not claimed as one.
