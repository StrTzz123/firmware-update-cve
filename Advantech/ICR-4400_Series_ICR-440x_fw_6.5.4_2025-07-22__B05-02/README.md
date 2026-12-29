# Advantech ICR-4400 Series — Firmware signature check bypassed through a symlink that the updater leaves in /tmp

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-59: Improper Link Resolution Before File Access ('Link Following') — secondary: CWE-347 |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `icr-440x.zip` → `ICR-440x.bin` (ICR-440x 6.5.4, 2025-07-22) |
| SHA-256 | `a314704ffb2fbb15a253b17dbed1652c9daae0ee2fef64dabafc99bfd2418266` |
| Vendor | Advantech |
| Firmware ID | B05-02 |
| Report date | 2026-12-28 |
| Status | Confirmed by emulation (vendor `fwupdate`, qemu-aarch64 user mode) |

## CVE Submission Summary
The ICR-440x firmware updater (`fwupdate`) verifies firmware signatures only after extracting the submitted archive as root into `/tmp`, and its failure cleanup removes only `/tmp/rootfs*`. Two consecutive update packages can therefore overwrite `/etc/ssl/pubkey.pem` through a leftover symlink and bypass RSA-4096 signature verification. Dynamic testing with the unmodified vendor `fwupdate` binary under QEMU user mode confirmed both the trust-anchor overwrite and acceptance of an attacker-signed image.

- **Affected Product & Firmware:** Advantech ICR-4400 Series (ICR-440x), firmware 6.5.4 (2025-07-22; `icr-440x.zip` → `ICR-440x.bin`).
- **Vulnerability Type & CWE:** CWE-59 (Improper Link Resolution Before File Access / Link Following); secondary CWE-347 (Improper Verification of Cryptographic Signature). CVSS 3.1: 8.1 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/usr/sbin/fwupdate` (`/usr/bin/abox`, `sub_90e0`) executing `tar -xzf %s -C /tmp/` prior to `openssl dgst -sha512 -verify /etc/ssl/pubkey.pem`.
- **Attack Vector & Preconditions:** Two update submissions within one uptime (before reboot), via an authenticated web/CLI operator, control of the USB auto-update source, or a network man-in-the-middle against auto-update when enabled (disabled by default; auto-update defaults to plain HTTP with `AUTOUP_SKIP_TLS=1`).
- **Confirmed Impact:** Replacement of the firmware trust anchor and acceptance of attacker-signed firmware for flashing, enabling persistent full control of the router.

## Summary
The firmware updater of the ICR-440x routers (`/usr/sbin/fwupdate` → multi-call binary `/usr/bin/abox`)
unpacks the submitted update package with `tar -xzf <pkg> -C /tmp/` as root **before** it checks anything,
and when the package is rejected it removes only `/tmp/rootfs*`. A package whose single member is a symlink
`x -> /etc/ssl` therefore leaves that symlink behind. A second package then carries a regular member
`x/pubkey.pem`, which BusyBox tar writes through the leftover link onto `/etc/ssl/pubkey.pem` — the RSA-4096
key the updater uses for `openssl dgst -sha512 -verify`. From that moment on, an image signed with the
attacker's own key passes the check and is written to the flash partition. No vendor key is needed.
An attacker needs two update submissions within one uptime: a network man-in-the-middle on the auto-update
channel (when auto-update is enabled), anyone controlling the USB auto-update source, or the web/CLI operator.

## Vulnerability Details
### The updater (abox) — extract first, verify later
`fwupdate -i <pkg>` is handled by `sub_90e0` of `/usr/bin/abox` (87,208 bytes, ARM aarch64, stripped; file
offsets equal virtual addresses in the first load segment). `/usr/sbin/fwupdate` and `umupdate` are symlinks
to `/usr/bin/abox`, and `/var/run` (holding the PID lock file) is created at boot.

| Offset | What happens |
|---|---|
| 0x9120–0x9148 | re-creates the empty staging files `/tmp/rootfs` and `/tmp/rootfs.sig` via `openat` (`O_WRONLY\|O_CREAT\|O_TRUNC`, helper 0x8c60); failure → rc 2 |
| 0x9160–0x9178 | `__snprintf_chk(cmd, "tar -xzf %s -C /tmp/", pkg)` (string 0xff70) then **`system(cmd)`** — no member allow-list, no destination confinement |
| 0x9180–0x91c8 | `__realpath_chk(pkg)` under `/tmp/` → `unlink(pkg)` |
| 0x91d0–0x9204 | optional AES layer for `/tmp/rootfs.bin` (hard-coded passphrase `~ICR-440x`, 0xff90) |
| 0x9208–0x9214 | `file_size("/tmp/rootfs") == 0` → rc 4 ("invalid image") |
| 0x9230–0x9244 | `system("openssl dgst -sha512 -verify /etc/ssl/pubkey.pem -signature %s.sig <%s >/dev/null 2>&1")` (0xfff0) |
| 0x924c–0x9258 | exit code 0 → return 0, anything else → rc 4 |

The caller (`main`, 0x9970 `bl 0x90e0`, 0x99b4 `cbnz w19, 0x9bc0`) is fail-closed: a non-zero result runs
`/bin/sh -c "/bin/rm -f /tmp/rootfs*"` (0x9bc0–0x9bdc) and stops; only rc 0 reaches "Backing up
configuration..." and the flash routine 0x8f20 (`cat /dev/zero > %s`, `cat %s > %s` with `/tmp/rootfs`).

![image](image/1.png)

### Root cause
1. **Unchecked root extraction of attacker data before verification.** Everything the archive places in `/tmp`
   stays there, whatever the signature check later says.
2. **Incomplete cleanup.** The failure path deletes `/tmp/rootfs*` only, so a planted symlink persists in the
   tmpfs until the next reboot (`/tmp` is a tmpfs, `chmod 1777`, `etc/rc.d/rc.sysinit` lines 13–15).
3. **BusyBox tar follows links that already exist in the destination.** `/bin/tar` is BusyBox v1.36.0. For a
   regular member it does `unlink(name)` and then `open(name, O_WRONLY|O_CREAT|O_EXCL)`; both resolve
   intermediate directory symlinks, so `x/pubkey.pem` becomes `/etc/ssl/pubkey.pem`.
4. **The trust anchor is a plain file on a writable filesystem.** `/etc/ssl/pubkey.pem` (800 bytes, RSA-4096)
   is the only key abox consults (no pinned hash); after `rc.preinit` remounts the image read-only (line 43)
   it is overlaid with a writable upper layer (line 48, `upperdir=/mnt/upper`, `pivot_root` line 61).

![image](image/2.png)

### Entry points that reach `fwupdate -i`
- Web upload: `/usr/share/www/update_exec.cgi` → `cbox` saves `/tmp/upload%d.bin` (cbox 0x36c78) and execs
  `/usr/sbin/fwupdate` (cbox 0x56438) with `-i`, `-h`, `-n`.
- Auto-update daemon `/usr/sbin/autoupd`: `curl` download to `/tmp/temp.bin`, then `/usr/sbin/fwupdate`.
  Defaults in `/etc/defaults/settings.autoup`: `AUTOUP_FIRMWARE=0` (**disabled by default**),
  `AUTOUP_SOURCE=web`, `AUTOUP_SKIP_TLS=1` (plain HTTP), `AUTOUP_USE_CUSTOM_CERT=0`.
- USB auto-update (`/mnt/%s.ver`, `/mnt/%s.bin`) and the CLI.

## Proof of Concept
`poc/build_evil_pkg.py` builds the two packages (GNU tar + gzip, same container as the vendor package); the
RSA-4096 key is generated by the attacker (`openssl genrsa`), the payload is signed with
`openssl dgst -sha512 -sign`. The default payload is a 64 KiB marker; a real attack passes an ext4 image.

| Package | Members | Effect of `fwupdate -i` |
|---|---|---|
| 1 (`stageA`) | `x` → symlink `../etc/ssl` | "invalid image" (exit 4) — but `/tmp/x` is now a link to `/etc/ssl` |
| 2 (`stageB`) | `x/pubkey.pem` (attacker key), `rootfs`, `rootfs.sig` | key written onto `/etc/ssl/pubkey.pem`, signature verifies → flash |

```sh
openssl genrsa -out attacker.key 4096 && openssl rsa -in attacker.key -pubout -out attacker_pub.pem
python3 poc/build_evil_pkg.py stageA.bin attacker.key stageA
python3 poc/build_evil_pkg.py stageB.bin attacker.key stageB
fwupdate -i /tmp/stageA.bin      # fails as expected; leaves /tmp/x behind
fwupdate -i /tmp/stageB.bin      # "Checking firmware validity... ok" -> backup -> flash -> reboot
```
Both runs must happen before a reboot (tmpfs). On the device, `rm -f /tmp/rootfs*` matches `rootfs*` only:

![image](image/5_syscall_trace.png)

## Impact
An attacker who can supply two update packages gets persistent full control of the router: the image written
to the inactive rootfs partition and booted afterwards is entirely attacker-controlled (backdoor, modified
credentials, intercepted traffic). The RSA-4096 signature scheme that is meant to guarantee that only
Advantech-signed firmware runs is defeated.

## Suggested Remediation
1. Extract into a fresh, empty, private directory (e.g. `mkdtemp` under `/tmp`) and remove it completely on
   every exit path; extract as a non-root user and never follow symlinks during extraction.
2. Verify before trusting anything the archive produced: take the key from a read-only location (or pin its
   digest in the updater), and verify the package file itself rather than members extracted from it.
3. Remove `/tmp` contents created by the updater after each run, and consider anti-rollback and a signed
   transport for auto-update.

## Emulation Verification
The unmodified vendor updater (`fwupdate`, ARM aarch64) was run under `qemu-aarch64` (10.2.1) user mode inside
a bubblewrap sandbox whose `/` is an extracted copy of the firmware 6.5.4 rootfs (device-identical paths,
uid 0, tmpfs mounts on `/tmp`, `/etc/ssl`, and `/var`, and `/etc/ssl/pubkey.pem` initialised with the shipped
key). The harness script `poc/emulate_fwupdate.sh` executes the vendor updater once per package:

```sh
sh poc/emulate_fwupdate.sh <rootfs> work attacker_pub.pem stageA.bin stageB.bin
# inside the sandbox, per package:  qemu-aarch64 -L / /usr/sbin/fwupdate -i /tmp/pkgN.bin
```
Observed output (full log in `poc/logs/emulation_fwupdate_two_stage.log`):

![image](image/3_emulation.png)

- Package 1: `Checking firmware validity... invalid image`, exit code 4. abox ran
  `tar -xzf /tmp/pkg1.bin -C /tmp/` and `/bin/rm -f /tmp/rootfs*`; `/tmp/x -> ../etc/ssl` survives.
- Package 2: `Checking firmware validity... ok`. abox ran
  `openssl dgst -sha512 -verify /etc/ssl/pubkey.pem -signature /tmp/rootfs.sig </tmp/rootfs >/dev/null 2>&1`
  and accepted the attacker-signed image. SHA-256 of `/etc/ssl/pubkey.pem` changed from
  `9c964c77…f28a070` (shipped key) to `c16e203d…4b08f5b` (attacker key).

Negative controls run with the same harness (`poc/logs/emulation_fwupdate_*.log`):

![image](image/4_emulation_control.png)

- A single archive holding both the symlink and `x/pubkey.pem` is **not** exploitable: BusyBox 1.36.0
  pre-creates `x` as a directory, so `tar: can't create symlink 'x'` and the result is "invalid image".
- An attacker-signed package alone is rejected ("invalid image"), with the anchor unchanged.
- Component level (`poc/logs/component_level_vendor_tar_openssl.log`): the vendor `openssl` prints
  `Verified OK` for the attacker signature once the key was swapped and `Verification failure` against the
  shipped key. Path-traversal members (`../etc/ssl/pubkey.pem`, `a/../../etc/…`) are also neutralised by
  BusyBox ("removing leading '../' from member names").

## References
- Firmware URL: https://icr.advantech.com/model-selection/router-models/download/1666/icr-440x.zip
- Firmware ID: B05-02
- PoC and evidence: `poc/` in this directory
