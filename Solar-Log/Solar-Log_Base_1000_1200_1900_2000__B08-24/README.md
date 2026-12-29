# Solar-Log Base (1000/1200/1900/2000) — Boot script installs a hard-coded root password; SSH accepts it

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-798 (Use of Hard-coded Credentials) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (`AC:H` stands for the precondition: the device must have booted with an empty root password field; on such a device the attack itself is `AC:L`, i.e. 9.8) |
| Affected firmware | `firmware_base_6.4.3_178_20261103.bin` (package manifest `06.04.03-178 03.11.26`; root image `deployment-image-solarlog-mx6ul-3.0.3-f394f9e`, Yocto `ktn-solarlog` 3.0.3) |
| SHA-256 | `59d4d7cc850c352755b908b8f872ab71fd81566a4aa4c35c6fa1a5e10e74b9c6` |
| Vendor | Solar-Log |
| Firmware ID | B08-24 |
| Report date | 2026-12-29 |

## Summary
`etc/init.d/checkrootlogin.sh`, run at every boot as `etc/rc5.d/S60checkrootlogin.sh`, reads root's password field from `/etc/shadow`; if the field is empty it pipes the fixed string `root:irX[T[g:wQkkH4Hia7Q_F` into `chpasswd`.
The constant is baked into the firmware (single occurrence in both file-system images), so every device that takes this path gets the same root password.
`sshd` is started at boot with `PermitRootLogin yes` and password authentication, so an unauthenticated attacker who reaches TCP/22 of such a device obtains a root shell.
A factory-fresh image ships `root:*:` (locked) and does not trigger the fallback; it is taken whenever `/etc/shadow` is missing or its `root:` line has an empty password field at boot — a state that the firmware's own first-boot merge (`/etc/shadow.new` carries `root::`) and its update carry-over logic produce.
Both branches were confirmed by booting the unmodified vendor root file system in QEMU: control boot → login refused; boot without `/etc/shadow` → `uid=0(root)` over SSH.

## Vulnerability Details
The update file is one gzip member (45,970,781 bytes) of records `[u8 name length][name][u32 LE size][payload XOR 0xd3]`: `b:/temp/root.ubifs` (31,363,072 B, the root file system), `b:/temp/slcore.ubifs` (14,602,240 B, the application, mounted at `/opt/slcore`), `b:/temp/fun.json`, `a://firmware.manifest`; 1,850 bytes follow the gzip member.

### 1. The hard-coded fallback — `etc/init.d/checkrootlogin.sh` (`root.ubifs`)
![image](image/1.png)
`-rwxr-xr-x root:root`, 357 bytes, sha256 `3cce5d63…0b328`. Line 3 takes the second field of the `root:` line; lines 7-13 install the default when it is empty (`chpasswd` reads `user:password` in clear text, line 12; the literal sits at byte offset 232 of the file).
A byte search of all 1,074 non-empty regular files of `root.ubifs` and 639 of `slcore.ubifs` finds the literal in this script only.
The script is part of the image recipe (`etc/buildinfo`: `IMAGE_INSTALL = … checkrootlogin …`).

### 2. How the root password field becomes empty
![image](image/2.png)
- Factory image: `etc/shadow` line 1 is `root:*:15069:0:99999:7:::` (locked) → "Root password set", fallback not taken.
- The same image ships `etc/shadow.new` with `root::15069:0:99999:7:::` — **empty** password field (plain Yocto account file).
- `etc/rc5.d/S02check-integrity.sh` → `check-integrity.sh:80-83` runs `patch_shadow_file()` (lines 9-45) on every boot that finds `/etc/shadow.new`: line 16 treats `""`, `*` and `!` as "no password", lines 18-31 copy the account's password from the existing `/etc/shadow`, lines 39-43 write the result to `/etc/shadow`. With no old `root:` entry to copy from, the empty field is kept.
- `S60checkrootlogin.sh` then sees an empty field and installs the default.
- Update path (`slcore.ubifs`, `vfs/b/script/patch_root_partition.sh:13-48`, applied to the newly installed root partition): for every account whose password in the new image is `""`, `*` or `!`, the password of the running system's `/etc/shadow` is copied over (lines 16-35, 43-47). An installation with an empty root password field hands that state to every future image.

### 3. Remote reachability
![image](image/3.png)
`etc/ssh/sshd_config` has 13 active lines; none disables passwords: `PermitRootLogin yes` (line 38), `UsePAM yes` (89), no `PasswordAuthentication` directive (OpenSSH default `yes`), `etc/ssh/sshd_config.d/` does not exist.
`etc/inittab:5` `id:5:initdefault:`; `etc/rc5.d` starts `S09sshd` before `S60checkrootlogin.sh`; `etc/init.d/iptables_init` has no rule for port 22.
The application `vfs/b/slcore` (`handle_ssh_daemon`, string at file offset 0x2b0f5) later starts or stops `/etc/init.d/sshd` depending on a license: strings `%s() SERVICE_ACCESS license is active` (0x18e558) and `… is not active` (0x18e5d4).

### Attacker model and preconditions
- Attacker: unauthenticated, on a network that can reach the device's SSH port (LAN side; port 22 has no filter). No user interaction.
- Device state: at least one boot in which root's password field was empty — `/etc/shadow` lost (flash corruption, interrupted update or reset), no `root:` line in it, or a cleared root password carried over from a previous installation.
- The state is not the factory state of this release. How often field units reach it was not measured; the vendor scripts explicitly handle it (`check-integrity.sh` header: "check whether the fw update script was too old to handle user management related files correctly").
- sshd is up from `S09sshd` until `slcore` stops it: in the lab that is roughly the first minute after boot; with an active `SERVICE_ACCESS` license the application (per the strings above) starts or keeps it instead.

## Proof of Concept
Static (read-only on the firmware, `poc/`):
```sh
python3 -I poc/unpack.py firmware_base_6.4.3_178_20261103.bin <scratch>          # 4 records + trailer
~/.conda/envs/iotverify/bin/python -I poc/verify_static.py firmware_base_6.4.3_178_20261103.bin <scratch>/out
#   [search] b:/temp/root.ubifs: 2037 index entries, 1074 non-empty regular files searched ... hits: [('etc/init.d/checkrootlogin.sh', 232, 357, '3cce5d63...')]
#   "grep -b -o 'root:irX'" -> 227 ; 38:PermitRootLogin yes ; rc5.d: S02check-integrity.sh S09sshd S60checkrootlogin.sh
```
Dynamic (full system, see next section): boot the vendor image without `etc/shadow`, then log in through the lab port forward (on a unit: `ssh root@<device-ip>`):
```sh
ssh -p <port> root@127.0.0.1        # password: irX[T[g:wQkkH4Hia7Q_F
# uid=0(root) gid=0(root) groups=0(root)
```

## Emulation Verification
Level: **full_system**. The vendor kernel `boot/zImage-6.12.85-solar-log-gbf51287352e8` and DTB `boot/imx6ul-sds-sl60.dtb` boot on `qemu-system-arm -M mcimx6ul-evk -m 512M -accel tcg` with both file systems as an initramfs (`rdinit=/lab/start` mounts proc/sys/devtmpfs and `exec /sbin/init`; init, rc scripts, `checkrootlogin.sh`, `chpasswd` and `sshd` run unmodified). `tools/emu/emu_boot_probe.py` reports `BootFail` for this image because lighttpd exits on a missing TLS pem (no listener on port 80, `emulation_evidence/boot.json`), so the vendor-kernel route was used.
```sh
sh poc/run_emulation.sh firmware_base_6.4.3_178_20261103.bin <scratch>
# qemu-system-arm -machine mcimx6ul-evk -m 512M -accel tcg -nodefaults -no-reboot -kernel <vendor zImage> -dtb <vendor dtb> \
#   -initrd boot_pristine.cpio|boot_dropshadow.cpio -append 'console=ttymxc0,115200 rdinit=/lab/start loglevel=4 panic=1' \
#   -nic user,restrict=on,ipv6=off,net=192.168.76.0/24,dhcpstart=192.168.76.10,hostfwd=tcp:127.0.0.1:<port>-:22
```
Run of 2026-12-29 08:32-08:41 CST, repeated from an identical run of 08:10-08:18 (same initramfs sha256 `151b97ba…` / `2aa9afdd…`; `emu/cmp_initramfs.py`: the two archives differ in `etc/shadow` only).

Control — pristine vendor image (`emulation_evidence/rerun_2026-12-29/run_control/`): `Patch password for user root`, field stays `*`, `Root password set`; sshd banner `SSH-2.0-OpenSSH_9.6` at 54.5 s; login with the hard-coded password → `Permission denied (publickey,password)`, exit 255.
![image](image/4_emulation.png)

Trigger — same archive without `etc/shadow` (`…/run_trigger/`): the vendor merge of the shipped `/etc/shadow.new` first produces `root::15069:0:99999:7:::` (console snapshot at 50 s uptime), `S60checkrootlogin.sh` prints `No root password set. Setting default pasword`, and root's line ends up as `root:$6$s8YB1DEF…:20816:0:99999:7:::`; the same SSH login returns `uid=0(root) gid=0(root) groups=0(root)`, exit 0; a wrong password is refused (exit 255).
`openssl passwd -6 -salt s8YB1DEF6TMG9h79 'irX[T[g:wQkkH4Hia7Q_F'` on the host reproduces the guest hash exactly (`emulation_evidence/rerun_2026-12-29/hash_check.txt`).
![image](image/5_emulation.png)

| Static claim | Observed in QEMU |
|---|---|
| `root:*` (factory) keeps the fallback silent | Control boot: field `*`, default password rejected |
| Empty root field after the merge | Trigger boot: `root::15069:0:99999:7:::` observed on the console |
| Empty field → `chpasswd` with the hard-coded constant | Trigger boot: message printed, final hash = SHA-512-crypt of the constant |
| `PermitRootLogin yes` + password auth | Root password login succeeds on the trigger boot only |
| sshd enabled by init at every boot | Listener on :22 in both boots ~50 s after boot |

Lab limits: initramfs instead of UBI volumes, no `/dev/mmcblk0p1` (`/opt/sldata`), web server not running; the lost-shadow state was produced by omitting the file; not exercised: the update itself, real flash damage, a device with an active `SERVICE_ACCESS` license (without it sshd was listening 50 s after boot but no longer running at the 95 s snapshot, as in §3).

## Verification notes
- Re-verified on the firmware file (sha256 as above), with an independent container parser and direct UBIFS reads (`poc/verify_static.log`): package layout, `checkrootlogin.sh` (17 lines, sha256 `3cce5d63…`), `check-integrity.sh`, `shadow`/`shadow.new`, `sshd_config`, `rc5.d`, `inittab`.
- Line numbers: the batch report cites `checkrootlogin.sh:6-9`; the decision is at lines 7-13 and `chpasswd` at line 12 (line 6 is blank).
- Trigger: not an "anomaly" of the merge — `/etc/shadow.new` line 1 is `root::` in this image, so the merge keeps an empty field whenever no old `root:` entry supplies a password.
- Package layout correction: the batch report ("20-byte header + 4-byte prefix + one raw UBIFS, no manifest / signature / trailer; slcore volume not in this file") missed three records and the 1,850-byte trailer (`SL` header, RSA-4096 public key, 1,026-byte tail); `slcore.ubifs` is record 2 and contains `checkPublicKey()` / `verifyFile()` / `File rejected: invalid signature`. Its `NO_VERIFY` verdict for the update path is therefore not supported by this file; the strength of that check was not assessed here.
- SSH precondition added: `slcore` stops sshd unless the `SERVICE_ACCESS` license is active.

## Impact
An attacker with network access to an affected device logs in as root without any credential guess: full read/write control of the data logger/gateway and of everything stored on it (configuration, network and service credentials entered by the operator, logged measurement data), plus a foothold on the network segments it connects (inverters, meters, building LAN). Root can also use the vendor flash tools present in the image (`ubiupdatevol`, `fw_setenv`), so the access can be made persistent.

## Suggested Remediation
1. Remove the hard-coded password from `checkrootlogin.sh`. An empty or missing root password must leave the account locked (`*`); if service access needs a password, generate a random per-device secret at provisioning.
2. Set `PermitRootLogin prohibit-password` (or `no`) and `PasswordAuthentication no`, and start sshd only while the service license is active instead of unconditionally at boot.
3. Make the account-file handling fail safe: never carry an empty password through `check-integrity.sh` / `patch_root_partition.sh`, and write the merged files atomically.

## References
- Firmware URL: https://www.solar-log.com/fileadmin/user_upload/Firmware/firmware_base_6.4.3_178_20261103.bin
- Firmware ID: B08-24
- Evidence: `emulation_evidence/` (run logs), `poc/` (unpack, verification and emulation scripts), `poc/verify_static.log`
