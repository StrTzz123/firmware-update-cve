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
   declared by the upload must be *already installed* (`dpkg -s`, line 625) — trivially true for `lsb-watchguard-dimension` on a Dimension.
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

## Emulation Verification

- **Level: full-system QEMU.** The artifact is an amd64 APT repository, not a bootable image, and the IotAgentQemu harness only provides
  mipsel/mipseb/armel/armhf kernels, so the appliance was assembled: official `ubuntu-base-20.04.5-base-amd64.tar.gz` (SHA-256
  `60e216b6…be5a426`) + the vendor tree copied verbatim to `/opt/watchguard/dimension` + four stock focal packages (`file`, `libmagic1`,
  `libmagic-mgc`, `lsb-release`). Everything is packed into an initramfs; PID 1 (`poc/vm/init`) runs `poc/payload/poc.sh` as root.
- **Command:** `qemu-system-x86_64 -enable-kvm -cpu host -smp 2 -m 4096 -kernel vmlinuz-5.4.0-216-generic -initrd rootfs.cpio.gz -append
  "console=ttyS0 rdinit=/init panic=-1 loglevel=3" -device isa-debug-exit,iobase=0xf4,iosize=0x04 -nographic -no-reboot -monitor none -nic none`
  (`poc/scripts/run_vm.sh`; the kernel comes from the signed Ubuntu package `linux-image-5.4.0-216-generic`, SHA-256 `9ab12303…601514`).
- **Vendor code under test, unmodified:** vendor interpreter `/opt/watchguard/dimension/bin/python2.7` (2.7.18) and the shipped bytecode —
  `wg_wsc/sys_info_api.pyc` SHA-256 `4996a32c…85ef19a`, `bin/wg_system_task.pyc` SHA-256 `4b4e025d…55516a` (printed by the guest) — plus
  `bin/wg_event.sh` and the distro `dpkg` 1.19.7ubuntu3.2 of the Ubuntu 20.04 base.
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

- **What the emulation models rather than reproduces** (stated for accuracy): (1) the factory image is not part of the firmware, so
  `lsb-watchguard-dimension 2.3.2-752514` is registered in the guest's dpkg database by a stub package carrying the genuine package identity,
  and `/etc/default/wg_system` is recreated from the values used by the shipped systemd units; (2) the WatchGuard product registry
  (`wgpr.builtins`, native `libwgpr.so`, populated on the real appliance) returns NULL in the guest, so `wgpr.builtins.get_path/get_info` are
  replaced by a small path table (`poc/payload/wgpr_stub.py`) using the paths the vendor code itself passes in — no vendor file is modified;
  (3) the CherryPy/Apache Web UI, the admin login and the inotify/D-Bus dispatcher are not booted: the upload stage is replayed through the
  vendor functions the handler calls and the task is started through `wg_event.sh` exactly as the event handler does; (4) nothing was tested on a
  real appliance. None of these affects the finding: the validator and the installer that accept and execute the package are the original ones.

## Impact

A Dimension administrator gains arbitrary code execution as **root** on the management appliance through a supported UI function: persistent
backdoor, tampering with the logging/reporting data of the managed Fireboxes, harvesting stored credentials/feature keys, or pivoting to the
managed firewalls. Because the version is never compared, an attacker can also re-install an old, vulnerable release after a patch
(anti-rollback bypass). The vendor's signed update format gives no protection here because the unsigned format is accepted by the same endpoint.
(The root executor itself trusts any JSON file that appears in `task-requests/`; the permissions of that directory belong to the factory image
and could not be checked.)

## Suggested Remediation

1. Authenticate every upgrade artifact before installation, in the root task executor (not only in the Web UI process): accept only the
   gpgv-verified "secure APT archive", or verify a detached vendor signature over the uploaded `.deb` with a key stored in the factory image and
   abort on failure. Remove the raw `dpkg -i` branch or make it fail closed.
2. Enforce a version floor / anti-rollback policy in `validate_upgrade_file()` and `dpkg_install()` (compare `${Version}` with the installed
   version; allow downgrades only through an explicitly signed downgrade artifact).
3. Make a failed `apt-get update` abort the APT-archive installation instead of only logging it (`wg_system_task.py` lines 386-389).

## References

- Firmware URL: https://cdn.watchguard.com/SoftwareCenter/Files/WSM/2_3_2/7987f94c8df4d2f2/watchguard-dimension_2_3_2_apt.tgz
- Firmware ID: B09-03 (APT repository snapshot; `Release.gpg` RSA/SHA-512, key id `EF0F2975C7A081FC`; `Packages` SHA-256 of the `.deb` matches)
- Static analysis report: `analysis_batch_09/runs/B09-03/report.md` (verdict VERIFY_BYPASS)
- Emulation building blocks: http://cdimage.ubuntu.com/ubuntu-base/releases/20.04/release/ (SHA256SUMS) and the Ubuntu focal archive

## Verification notes

- Re-verified against the firmware file (read-only): tarball SHA-256, `.deb` SHA-256 = `Packages` entry, package identity, and every quoted
  function/line by disassembling the shipped `.pyc` files with the vendor's own `python2.7` under `qemu-x86_64`
  (`marshal.load` + `dis`, the code is never executed — `poc/scripts/py2dis.py`, excerpts in `poc/disassembly/`).
- Line numbers and conclusions of the original report are confirmed; no contradiction found. Minor precision fixes: `get_package_type` body
  spans lines 93-107 (report: 93-104) and the `gpgv` call of `extract_apt_package` is on lines 213-220 (report: 210-221, which includes the
  construction of the file names).
- Added beyond the original report: (a) the "already installed" gate is `dpkg -s <Package>` (`dpkg_utils.is_package_installed`, lines 168-181),
  so any upload that declares `Package: lsb-watchguard-dimension` passes; (b) the upload is deleted after a successful install
  (`wg_system_task.py` 410-412); (c) the dynamic confirmation: the original report was static-only, this report adds the full-system
  emulation showing acceptance, root execution and the downgrade end to end (the downgrade was previously only inferred from the code).
- Not verified (not contained in the firmware): the factory-image trust anchors (`/etc/apt/trusted.gpg`, `/root/trustedkeys.gpg`,
  `/var/opt/watchguard/sig/wg_sig.sig`) and the runtime user of the Web UI process.
