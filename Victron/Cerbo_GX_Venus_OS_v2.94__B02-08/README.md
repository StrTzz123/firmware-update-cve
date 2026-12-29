# Victron Energy Cerbo GX (Venus OS v2.94) — Unauthenticated removable-media update runs attacker scripts as root; firmware images are installed without signature verification

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (also CWE-345 Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (finding 1; finding 2: 6.6 `AV:P/AC:L/PR:N/UI:R/...`, see below) |
| Affected firmware | venus-swu-cerbosgx-20230412212730-v2.94.swu (Venus OS v2.94, build 20230412212730) |
| SHA-256 | 1b6ea34bfd676958f1e070dbf2965c4c1eb2a95cb01a046df09454d64de9eedc |
| Vendor | Victron Energy |
| Firmware ID | B02-08 |
| Report date | 2026-12-29 |

## Summary

Venus OS v2.94 for the Cerbo GX updates its persistent data partition from any removable
medium without checking who produced the content. `/etc/init.d/update-data.sh`, started at
every boot, looks for `venus-data.tar.gz` (or `.tgz`/`.zip`) under `/media/*`, executes the
archive's `rc/pre-hook.sh` and `rc/post-hook.sh` with `sh` as root and unpacks the rest over
`/data`. An attacker who can plug a USB stick or microSD card into the device therefore gets
arbitrary root code execution at the next boot — no credentials, no confirmation — and can
leave files in `/data` that the vendor init executes as root on every later boot. The same
image ships a second, related weakness: the SWUpdate firmware path performs no signature or
hash verification, so any `.swu` reaching it (offline medium, update feed) is installed.

## Vulnerability Details

### Finding 1 — `update-data.sh`: root hook scripts and `/data` overwrite from USB/SD (primary)

`/etc/init.d/update-data.sh` (sha256 `44a26fd6…`) is enabled as `/etc/rc5.d/S30update-data.sh`
and sourced by `/etc/init.d/rc 5` as root. `unpack()` extracts the `rc/` directory of the
archive with `mktemp -d` and runs whatever is there:

![image](image/1.png)

- Line 48: `sh "$pre"` — `rc/pre-hook.sh`, taken from the unauthenticated archive, runs as root.
- Line 51: the archive is unpacked over `/data` (the persistent partition `/dev/mmcblk1p5`), replacing settings and files.
- Line 54: `sh "$post"` — `rc/post-hook.sh`, again as root.

No signature, hash, allow-list or confirmation exists anywhere in this path. The trigger is
automatic (image 2): `update_data()` takes the first `/media/<dir>/venus-data.<suf>`; if no
medium is mounted yet, `delayed_update` waits up to 30 s for one to appear.

![image](image/2.png)

`/media/<dev>` is populated by the vendor automounter: `/etc/udev/rules.d/automount.rules:17`
runs `/etc/udev/scripts/mount.sh` for every block device, which mounts it at `/media/$name`
(`mount.sh:24,31`); only the eMMC is blacklisted (`/etc/udev/mount.blacklist.d/machine` = `/dev/mmcblk1`).
Persistence needs no extra effort: the hook can create `/data/rcS.local` (run by
`/etc/init.d/custom-rc-early.sh:2-4`), `/data/rc.local` or `/data/initscript` (run by
`/etc/init.d/custom-rc-late.sh:5,9-10`) — executed as root at every boot.

**Preconditions / attacker model:** physical access to a USB port or the microSD slot of a Cerbo GX, and a boot (the attacker may simply power-cycle). No account, no user interaction.

### Finding 2 — firmware images are installed without any authenticity check (related, same CWE class)

- `sw-description` in the vendor `.swu` (924 B, sha256 `428b44a4…`) declares no `sha256`
  property, and the archive has no `sw-description.sig` (members: `sw-description`,
  `venus-image-cerbosgx.ext4.gz`, `u-boot-sunxi-with-spl.bin`).
- `/usr/bin/swupdate` ("Swupdate v2016.10.0", sha256 `d29184be…`) links only
  `libpthread.so.0, libcurl.so.4, libconfig.so.11, libz.so.1, libc.so.6`; its dynamic imports
  contain no `EVP_*`/`RSA_*`/CMS/X509/PEM function; the usage text has no key option
  (`getopt` string `pvhi:se:l:Lcf:`); the strings `public-key-file`/`aes-key-file` are bare
  long-option names of a build without the verification code.
- The wrappers call it bare: `machine.sh:17-20` (`do_swupdate() { unlock_env; swupdate "$@"; }`) and `check-updates.sh:283`.

![image](image/5.png)

All update entry points converge there: cron (`/etc/crontab:11`), boot (`/etc/init.d/check-updates.sh:14`),
on-screen GUI, VRM (`mqtt-rpc/swupdate.py:70,115`) and the offline / `-swu <url>` options of
`check-updates.sh` (`:85-90,152-183`). The only value swupdate compares is the check field of
the `070702` cpio container, which is the sum of the file's bytes stored in the archive
itself (vendor `sw-description`: `0xe7c4`), i.e. attacker-controlled.
A manual `-update`, `-force`, `-offline` or `-swu` also installs older builds (the build
comparison at `check-updates.sh:245` only guards `-auto`), enabling rollback to a release
with known flaws. Entry vectors: a `venus-swu*cerbosgx*.swu` on USB/SD installed through the
GUI's offline update (`check-updates.sh:158-183`, started by the user on the device: 6.6
`AV:P/AC:L/PR:N/UI:R/S:U/C:H/I:H/A:H`), or a manipulated update download (`AV:N/AC:H/…` = 7.1;
whether the libcurl downloader validates TLS was not verified and is not needed for the offline route).

## Proof of Concept

Scripts are in `poc/` (`poc/emu/run.sh <scratch dir> <vendor .swu>`); everything below was run in
QEMU, never against a real device.

1. Create `venus-data.tar.gz` containing `rc/pre-hook.sh`, `rc/post-hook.sh` and a marker file
   (`poc/emu/make_venus_data.py`; the hooks only record `id`, their process chain and the mount).
2. Put it in the root of a USB stick / microSD card and insert it into the Cerbo GX, then boot it.
3. Expected on the device: `Updating /data with /media/<dev>/venus-data.tar.gz` on the console,
   both hooks running as `uid=0(root)`, the archive content under `/data`, and — if planted —
   `/data/initscript` run by the vendor init later in the same boot and at every boot after.

## Emulation Verification

Run on the analysis server with QEMU 10.2.1 (TCG) on 2026-12-29; raw logs in `poc/emu/evidence/`,
commands in `poc/emu/evidence/l1/qemu.cmd` and `poc/emu/evidence/l2/transcript.txt`.
`tools/emu/emu_boot_probe.py` stops with `NoWebDaemon` for this image (the harness does not know
Hiawatha), so the boot recipe of the earlier baseline record `emulation_evidence/README_run.md`
was reused; that record only booted the system and did not exercise the update paths.

**Level 1 — full-system QEMU, finding 1 (`full_system`, armhf, confirmed).**

```
qemu-system-arm -M orangepi-pc -m 1024M -accel tcg,thread=single -kernel boot/zImage-5.10.109-venus-8 -dtb h3-poc.dtb \
  -drive file=card.img,format=raw,if=sd,snapshot=on -drive file=usb.img,format=raw,if=none,id=usbstick,snapshot=on \
  -device usb-storage,bus=usb-bus.0,drive=usbstick -append "console=ttyS0,115200 root=/dev/mmcblk1p2 ro rootwait rootfstype=ext4 loglevel=7 maxcpus=1 panic=-1" \
  -nic user,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15 -serial stdio -serial file:guest.log -no-reboot
```

- Guest: unmodified firmware — vendor kernel (sha256 `33b37cef…`), vendor `/sbin/init`
  (sysvinit 2.96), vendor udev rules and init scripts. `card.img` holds the vendor rootfs
  image `venus-image-cerbosgx.ext4` (sha256 `da55a912…`) in both A/B slots and a `/data`
  partition built from the image's own `data/` skeleton plus a lab observer (`/data/rcS.local`,
  which only prints state on the second serial port — instrumentation, not part of the attack).
- Observed (153 s, VM exited cleanly; the stick is an emulated USB mass-storage device holding
  the attacker's `venus-data.tar.gz`, 933 B): the kernel and udev load `usb-storage`/`sd_mod` and
  automount it; `S30update-data.sh` prints `Updating /data with /media/sda/venus-data.tar.gz`;
  `rc/pre-hook.sh` runs as `uid=0(root)` (parent: `/bin/sh /etc/init.d/rc 5`) at uptime 37 s and
  sees the archive at `/dev/sda /run/media/sda`; the marker file is unpacked into `/data`;
  `rc/post-hook.sh` runs as root; `/data/initscript`, planted by the pre-hook, is executed by
  the vendor init (`S99custom-rc-late.sh`) about 70 s later — persistence across boots.

![image](image/3_emulation.png)

**Level 2 — qemu-user, finding 2 (`user_mode`, confirmed).**

```
qemu-arm -L <rootfs> <rootfs>/usr/bin/swupdate -v -i poc.swu -e stable,copy1      # flags of check-updates.sh:283
```

`poc.swu` was built with `l2_make_swu.py` + GNU cpio `-H crc` (same container as the vendor
image): a new `sw-description` with `venus-version = "20991231235959 v9.99"`, no `sha256`, no
signature, and an attacker payload as the compressed rootfs image. The unmodified vendor
`swupdate` reports `checksum 0x46a6 VERIFIED`, `Software updated successfully`,
`SWUPDATE successful !` and writes the gunzipped payload to the target: the first 7900 bytes
of the stand-in for `/dev/mmcblk1p2` are identical to `gunzip(attacker-rootfs.ext4.gz)`
(same SHA-256). Control: flipping one payload byte without recomputing the archive check field
is rejected with `Checksum verification failed … 120f6 != 121d6` — the container's byte sum is
the only gate.

![image](image/4_swupdate_emulation.png)

| Static claim | Observed in emulation |
|---|---|
| `/media/*/venus-data.tar.gz` is picked up automatically at boot | `Updating /data with /media/sda/venus-data.tar.gz` (console) |
| `rc/pre-hook.sh` / `rc/post-hook.sh` run as root | `id : uid=0(root) gid=0(root)` for both, parent `/etc/init.d/rc 5` |
| Archive content is unpacked over `/data` | `poc-unpacked-marker.txt` present in `/data` |
| Planted `/data/initscript` is executed by the vendor init | `PERSISTENT-BACKDOOR-RAN-initscript` created by `S99custom-rc-late.sh` |
| `swupdate` installs an unsigned `.swu` | `Software updated successfully`, payload written, exit status 0 |

**Not verified / limits:** the guest runs on the QEMU `orangepi-pc` (Allwinner H3) model with a
hand-built device tree (plus one EHCI node), started with `-kernel` — no Cerbo GX hardware, no
SPL/U-Boot, no real A/B switching; the stick uses ext4 (the host has no `mkfs.vfat`; the script
is filesystem-agnostic and VFAT is built into the vendor kernel); finding 2 was not driven to a
reboot into the forged image, only the vendor installer in user mode with a regular file standing
in for `/dev/mmcblk1p2`; the downloader's TLS behaviour and the GUI's offline prompt were not exercised.

## Impact

Full compromise of the device by anyone with brief physical access: arbitrary code as root at
boot, plus persistent execution through `/data` hooks that firmware updates do not remove
(only the rootfs slots are replaced) and that the user does not see. The attacker can read or
alter everything stored on `/data` (settings and configuration), change what the GX reports to
the Victron VRM portal or to other Victron devices on its CAN/VE.Bus connections, and use the
device as a foothold on the LAN. Through finding 2 the complete firmware can be replaced by an
attacker-built image, or downgraded to an older release.

## Suggested Remediation

1. `update-data.sh`: only accept data archives signed by Victron (verify a detached signature
   with a public key stored in the rootfs before extracting anything), and drop the execution
   of `rc/pre-hook.sh`/`rc/post-hook.sh` from unauthenticated media or tie it to a service mode.
2. Build `swupdate` with signature verification (`CONFIG_SIGNED_IMAGES`, `-k <public key>`),
   ship `sw-description.sig` in every `.swu`, pass the key in `check-updates.sh`, and reject
   builds older than the installed one for manual and offline updates as well.
3. Do not execute `/data/rcS.local`, `/data/rc.local` and `/data/initscript` automatically on
   production units, or validate them (ownership/attributes/signature) before running them.

## Verification notes

- Re-verified against the real image (cpio → gunzip → `debugfs rdump`, read-only): every quoted
  line of `update-data.sh`, `custom-rc-early.sh`, `custom-rc-late.sh`, `mount.sh`, `automount.rules`,
  `machine.sh`, `check-updates.sh`, `crontab`, the archive member list, `sw-description`, and
  `readelf -d/--dyn-syms` / `strings` of `swupdate`.
- Corrections to `analysis_batch_02/runs/B02-08/report.md`: (1) the container check is not a
  "per-entry CRC32" — for the `070702` archive the check field is the sum of the file bytes
  (confirmed with the vendor `swupdate` output and the tamper control); the conclusion that it
  is attacker-controlled is unchanged. (2) The `bootloader:` section of `sw-description` is
  never selected by the vendor flow (`-e stable,copy<N>` only; `u-boot-sunxi-with-spl.bin` is
  reported "not required"), so `check-updates.sh` does not rewrite U-Boot. (3) The data update
  is not triggered by merely inserting a medium: it runs once per boot (`rc5.d/S30`) and only
  waits 30 s for a medium that is being mounted. (4) The U-Boot "no verified boot" statement
  was not re-verified here. The report's `OTHER_AUTH` data-partition issue is the primary finding
  of this document (confirmed in full-system emulation); its `NO_VERIFY` verdict is finding 2.

## References

- Firmware URL: https://updates.victronenergy.com/feeds/venus/release/images/cerbosgx/venus-swu-cerbosgx-20230412212730-v2.94.swu
- Firmware ID: B02-08
- PoC scripts and raw logs: `poc/`; earlier baseline boot record: `emulation_evidence/README_run.md`
