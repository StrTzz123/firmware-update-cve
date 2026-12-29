# WatchGuard Dimension 2.3.2 — Unsigned .deb accepted by the Web UI upgrade path and installed as root (no signature verification)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary: CWE-345 (Insufficient Verification of Data Authenticity), no anti-rollback |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `watchguard-dimension_2_3_2_apt.tgz` (WatchGuard Dimension 2.3.2, package `lsb-watchguard-dimension` 2.3.2-752514, amd64 / Ubuntu 20.04) |
| SHA-256 | `6e0b32a5cf242eb31f6cf46d3fa45ba0211a1ff750edcb83194387b9e2a220d1` |
| Vendor | WatchGuard |
| Firmware ID | B09-03 |
| Report date | 2026-12-28 |

## CVE Submission Summary

WatchGuard Dimension 2.3.2 fails to verify the cryptographic signature of uploaded Debian packages on its Web UI upgrade path. Although a signed APT-archive format exists, the same upload endpoint also accepts plain `.deb` files and passes them to a root task executor running `dpkg -i`, letting a Dimension administrator execute arbitrary code as root. The vulnerability was confirmed statically and dynamically by running the vendor's unmodified Python 2.7 bytecode and root installer under full-system QEMU.

- **Affected Product & Firmware:** WatchGuard Dimension 2.3.2 (`watchguard-dimension_2_3_2_apt.tgz`, package `lsb-watchguard-dimension` 2.3.2-752514, amd64 / Ubuntu 20.04); SHA-256 `6e0b32a5cf242eb31f6cf46d3fa45ba0211a1ff750edcb83194387b9e2a220d1`.
- **Vulnerability Type & CWE:** CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-345 (Insufficient Verification of Data Authenticity) and missing anti-rollback protection. CVSS 3.1: 7.2 (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `sys_info_api.pyc` `validate_upgrade_file()` (accepts any `.deb` named `lsb-watchguard-dimension`) and `wg_system_task.pyc` `dpkg_install()` (runs `['dpkg', '-i', package_file]` as root).
- **Attack Vector & Preconditions:** Remote authenticated attacker with Dimension *admin* Web UI credentials (which do not otherwise provide an OS shell) uploads a crafted `.deb` via *System > Upgrade* (CVSS `PR:H`).
- **Confirmed Impact:** Arbitrary code execution as `root` via attacker-controlled `postinst` maintainer scripts, persistent compromise of the management appliance, and downgrade to older vulnerable versions. Emulation confirmed `uid=0` execution and downgrade acceptance.

## Summary

WatchGuard Dimension is a Ubuntu 20.04 virtual appliance whose application lives in the Debian package `lsb-watchguard-dimension`.
Its management Web UI has a "System > Upgrade" file upload. The product has a real, fail-closed signed update format (a "secure APT archive" whose
`Release` file is checked with `gpgv --keyring /etc/apt/trusted.gpg` and then installed through apt), **but the very same upload endpoint also
accepts a plain `.deb` file, and for that branch nothing is verified at all**: the only checks are a `file` magic test and a comparison of the
`Package` name read with `dpkg-deb -W`. The file is then handed to a root task executor that runs `dpkg -i <file>`; the maintainer scripts of the
attacker-supplied package run as root. An attacker who holds Dimension *admin* Web UI credentials (a role that does not grant an OS shell) therefore
gets arbitrary code execution as root on the appliance, and can also downgrade it to any version (no anti-rollback). This was confirmed statically
and dynamically in a full-system QEMU emulation of the Ubuntu 20.04 amd64 appliance using the vendor's unmodified Python 2.7 bytecode.

## Vulnerability Details

All paths are inside `pool/main/watchguard_dimension_2_3_2_amd64.deb` (data.tar.xz), prefix `/opt/watchguard/dimension/`. The application is
shipped as Python 2.7 bytecode only; line numbers below are the source line numbers embedded in the `.pyc` files (`dis` output, `poc/disassembly/`).

1. **Entry point** — `share/wsserver/htdocs/web_ui/modules/system.pyc`, `upgrade_system(self, upgrade_file, disk_error)` (line 642): after the
   permission check `_has_permissions()` (line 646 → `user_permissions.user_has_dimension_admin_perm`, line 373) the upload is validated by
   `ws_system_scripts.upgrade_validate_file` (line 674) and finally `_upgrade_system(fname)` (line 687).
2. **"Validation"** — `lib/python2.7/site-packages/wg_wsc/sys_info_api.pyc`, `validate_upgrade_file(filename, logfunc)` (lines 2071-2117).
   Its own docstring says *"Must be either a secure APT archive or a Debian package for the current product"* — only the archive is "secure".
   For a `.deb` (`dpkg_utils.get_package_type()`: `file <path>` contains `Debian binary package`) it runs `dpkg -S /opt/watchguard/dimension` to
   learn its own package name, then `dpkg-deb -W --showformat='${Package}\t${Version}\t${Description}\t${Maintainer}' <upload>` and compares
   **only `toks[0]` (the Package name)** with it. `Version`, hashes and signatures are never looked at.

   ![image](image/1.png)

   ![image](image/2.png)

3. **Task creation** — `system_task_upgrade()` (lines 2042-2055) writes
   `{"task-type": "dpkg-install", "task-data": {"package-file": "/var/opt/watchguard/dimension/upload/upload.<uuid>.deb"}}` into
   `/var/opt/watchguard/dimension/system/task-requests/`. `wg_system/check_task_data.pyc _check_dpkg_install` (lines 83-88) only requires the
   field to be non-empty.
4. **Root executor** — the request directory is watched by `wg_systemd` (inotify) and dispatched through D-Bus to
   `wg-systemd-event-handler` (systemd unit `share/wg_system/systemd/wg-systemd-event-handler.service`, no `User=` → root), which runs
   `bin/wg_event.sh task-request <file> <op>` → line 97: `"${WG_PYTHON_BIN}" "${WG_TASKREQ_PYC}" "${WG_FILE}"` =
   `bin/wg_system_task.pyc`. There, `dpkg_install()` (lines 350-420) takes the `DEB_PACKAGE` branch (line 355) and executes what
   `_get_dpkg_install_cmd()` (lines 616-628) returns: `['dpkg', '-i', package_file]`. The only gate is `upgrade-only=True`: the Package name
   declared by the upload must be *already installed* (`dpkg -s`, line 625, via `dpkg_utils.is_package_installed`, lines 168-181) — trivially true for `lsb-watchguard-dimension` on a Dimension.
   No signature, hash or origin check exists anywhere between the upload and `dpkg -i` (a package-wide search finds `gpgv`/`apt-key` only in
   `wg_apt_update.sh`, `wg_system.sh:5-9` and `dpkg_utils.pyc`, all on the APT-archive path). On success the upload is deleted (lines 410-412).

   ![image](image/3.png)

5. **Why the existing crypto does not help** — (a) the signed path (`dpkg_utils.extract_apt_package`, lines 213-220) is only reached for
   `APT_PACKAGE`; (b) the shipped `preinst` contains `echo "Checking WatchGuard signature"; gpgv --homedir /root
   /var/opt/watchguard/sig/wg_sig.sig` (control archive, lines 39-40), but that verifies a static appliance-local file, has no byte binding to
   the `.deb` being installed, and is itself part of the package — an attacker-built package simply omits it. `dpkg` itself verifies nothing.
6. **Related weaknesses on the same path** — no anti-rollback: `Version` is never compared (`postinst` lines 25-31 even has an explicit
   `downgrade` task type); on the APT-archive path a failed `apt-get update` is only logged (lines 386-389) before `apt-get install` runs (fail-open).

## Proof of Concept

The PoC (`poc/`) builds three unsigned packages of about 830 bytes with `dpkg-deb` (`poc/scripts/make_debs.sh`) and drives the vendor code with them:

1. Build an unsigned package `lsb-watchguard-dimension` version `9.9.9-attacker` (and `1.0.0-attacker` for the downgrade test, plus a control
   package named `lsb-watchguard-other`). Its `postinst` prints `id -u` and writes `/etc/watchguard_dimension_poc_proof`.
2. Log in to the Web UI as a Dimension admin, open *System > Upgrade*, upload the `.deb`. `validate_upgrade_file()` returns `None`
   ("Upgrade file info: lsb-watchguard-dimension 9.9.9-attacker ... Attacker <attacker@example.invalid>" is logged, then accepted).
3. Wait for the task: the root executor prints "Local Package Installation task complete"; the attacker's `postinst` has run with uid 0.

In the emulation the HTTP upload itself is replayed by calling exactly the functions the handler calls (`poc/payload/ui_stage.py`), and the root
side is started through the vendor's own entry point (`wg_event.sh task-request … <task-request json> create`). Reproduce with
`poc/reproduce.sh <watchguard-dimension_2_3_2_apt.tgz> <work_dir>` (about one minute with KVM); the complete serial console output is in
`poc/emulation/console_full_system.log`.

![image](image/4_emulation.png)

## Impact

A Dimension administrator gains arbitrary code execution as **root** on the management appliance through a supported UI function: persistent
backdoor, tampering with the logging/reporting data of the managed Fireboxes, harvesting stored credentials/feature keys, or pivoting to the
managed firewalls. Because the version is never compared, an attacker can also re-install an old, vulnerable release after a patch
(anti-rollback bypass). The vendor's signed update format gives no protection here because the unsigned format is accepted by the same endpoint.

## Suggested Remediation

1. Authenticate every upgrade artifact before installation, in the root task executor (not only in the Web UI process): accept only the
   gpgv-verified "secure APT archive", or verify a detached vendor signature over the uploaded `.deb` with a key stored in the factory image and
   abort on failure. Remove the raw `dpkg -i` branch or make it fail closed.
2. Enforce a version floor / anti-rollback policy in `validate_upgrade_file()` and `dpkg_install()` (compare `${Version}` with the installed
   version; allow downgrades only through an explicitly signed downgrade artifact).
3. Make a failed `apt-get update` abort the APT-archive installation instead of only logging it (`wg_system_task.py` lines 386-389).

## Emulation Verification

- **Level: full-system QEMU (x86_64).** The guest was assembled from official `ubuntu-base-20.04.5-base-amd64.tar.gz` (SHA-256
  `60e216b6…be5a426`) with the vendor tree copied verbatim to `/opt/watchguard/dimension` and stock focal packages (`file`, `libmagic1`,
  `libmagic-mgc`, `lsb-release`), packed into an initramfs whose PID 1 (`poc/vm/init`) runs `poc/payload/poc.sh` as root. The installed-package
  database registers the baseline identity `lsb-watchguard-dimension 2.3.2-752514`, `/etc/default/wg_system` is populated from the shipped
  systemd unit defaults, and the product registry path lookups (`wgpr.builtins.get_path/get_info`) use the vendor's own default paths
  (`poc/payload/wgpr_stub.py`).
- **Command:** `qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 -kernel vmlinuz-5.4.0-216-generic -initrd rootfs.cpio.gz -append
  "console=ttyS0 rdinit=/init panic=-1 loglevel=3" -device isa-debug-exit,iobase=0xf4,iosize=0x04 -nographic -no-reboot -monitor none -nic none`
  (`poc/scripts/run_vm.sh`; the kernel comes from the signed Ubuntu package `linux-image-5.4.0-216-generic`, SHA-256 `9ab12303…601514`).
- **Vendor code under test, unmodified:** vendor interpreter `/opt/watchguard/dimension/bin/python2.7` (2.7.18) and the shipped bytecode —
  `wg_wsc/sys_info_api.pyc` SHA-256 `4996a32c…85ef19a`, `bin/wg_system_task.pyc` SHA-256 `4b4e025d…55516a` (printed by the guest) — plus
  `bin/wg_event.sh` and the distro `dpkg` 1.19.7ubuntu3.2 of the Ubuntu 20.04 base. The upload stage invokes the exact vendor functions called
  by the Web UI handler (`poc/payload/ui_stage.py`), and the install stage runs through `wg_event.sh task-request … create` as the event
  handler does.
- **Observed (real serial console output):**
  - guest: `uid=0(root)`, `PRETTY_NAME="Ubuntu 20.04.5 LTS"`, `Linux 5.4.0-216-generic x86_64`, `Hypervisor detected: KVM`;
  - validator on the attacker package: `dpkg_utils.get_package_type: 1` (DEB_PACKAGE) → `validate_upgrade_file : None` →
    `=> ACCEPTED, task request written: …/task-requests/dpkg-install.poc-uuid-aaaa1.json`;
  - negative control: same package with another name → `validate_upgrade_file : 'Incorrect .deb package file'`, `=> REJECTED by the Web UI`;
  - root executor: `Beginning Local Package Installation task` … `Unpacking lsb-watchguard-dimension (9.9.9-attacker) over (2.3.2-752514) …`
    `PoC: attacker postinst running as uid=0 (root) on dimension, argv=configure 2.3.2-752514` … `Local Package Installation task complete`,
    status file `{"task-type":"dpkg-install","task-status":{"percent-complete":100,"state":"complete"}}`,
    `lsb-watchguard-dimension 9.9.9-attacker install ok installed`;
  - downgrade: `Unpacking lsb-watchguard-dimension (1.0.0-attacker) over (9.9.9-attacker) …`, postinst again `uid=0 (root)`, `complete`;
  - control: `dpkg-query: no packages found matching lsb-watchguard-other` (the rejected upload never reached root).

![image](image/5_emulation.png)

## References

- Firmware URL: https://cdn.watchguard.com/SoftwareCenter/Files/WSM/2_3_2/7987f94c8df4d2f2/watchguard-dimension_2_3_2_apt.tgz
- Firmware ID: B09-03 (APT repository snapshot; `Release.gpg` RSA/SHA-512, key id `EF0F2975C7A081FC`; `Packages` SHA-256 of the `.deb` matches)
- Emulation building blocks: http://cdimage.ubuntu.com/ubuntu-base/releases/20.04/release/ (SHA256SUMS) and the Ubuntu focal archive
