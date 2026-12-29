# Synology RT6600ax (SRM 1.3.2-9366-3) — claimed "unverified package install in the critical-update chain" is refuted: the device dpkg enforces every package's `_gpgorigin` signature

| Field | Value |
|---|---|
| CVE ID | None — finding not substantiated (`not_cve`) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (claimed; not substantiated) |
| CVSS 3.1 | n/a |
| Affected firmware | `synology_cypress_rt6600ax.pat` (SRM 1.3.2-9366 Update 3 critical-update package: 23 `.deb`, aarch64 code) |
| SHA-256 | `61f2939e91d47f744a74a397dfba5f3ff73b42266aadec4fbf5fe041e013d08e` |
| Vendor | Synology |
| Firmware ID | B02-15 |
| Report date | 2026-12-29 |

## Summary

The batch-02 analysis of this incremental update package concluded `NO_VERIFY`: the payloads "carry GPG
signatures (`_gpgorigin`) but they are never verified", and installation is "authorised only by an
unauthenticated file-name build number and version comparisons". The package really contains no
verification code of its own: its installer `/smallupd@ter` globs `/smallupd@te/*.deb`, filters the names
and runs `/usr/bin/dpkg -i`. The trust decision, however, is not made by the installer but by the system
that is already installed and runs it: the base SRM 1.3.2-9366 image keeps dpkg's signature verification
active (`debsig-verify`, policy `C42CCD870EBD11E7/smallupdate.pol`, Synology keyring), and the pre-installed
updater calls `debsig-verify` itself before staging a package. In full-system QEMU the unmodified vendor
boot chain rejected every tampered and every unsigned test package and installed only the vendor-signed
one. The claimed vulnerability does not exist; no CVE is requested.

## Vulnerability Details

### What the package ships (re-verified from the real file)
- gzip -> POSIX tar (9,666,560 bytes): `DSM-Security.json` (6343 bytes) + 23 `.deb`. End-of-archive marker
  at offset 9655808, followed only by zero padding (10,752 bytes). No `signature` member; the JSON has no
  digest fields (top-level keys `builddate, buildtime, dsmversion, smallupdate, unique`; every `proj` entry
  has only `name` and `url`).
- Every `.deb` carries a 4th ar member `_gpgorigin` (23/23): OpenPGP v4, type 0x00, RSA, SHA-1, issuer key
  ID `c42ccd870ebd11e7`, signer fingerprint `fa7c0227191830daab6e409fc42ccd870ebd11e7`.
- `smallupdate_5.2-9366-s3_all.deb` ships the installer itself: `./smallupd@ter` (7,613,384 bytes, sha256
  `6ac1f27998ecaf8c7b87ef35efd487e9544f1716e3552e67c9b2cf47b5fa69f8`, static AArch64 with DWARF from
  `small_update.cpp` / `debian_lib.cpp`) and `./configupdate`.

### The installer code behind the claim
`main()` @ `0x400ba0` of `./smallupd@ter` (full listing: `poc/disasm/smallupd@ter_disasm.txt`):
1. `SLIBCFileExist("/smallupd@te//.CriticalUpdateVersion")` (`0x400c2c`, string @ `0x514468`). If the file is
   **absent** the program logs `can't find new ciritcal update version` (sic) and returns -1
   (`0x401214`-`0x401250`). The marker is the go-ahead written by the device-side updater, not an
   "already installed" flag (see Verification notes).
2. `glob64("/smallupd@te/" "*.deb")` (`0x400c7c`); `rdtest-pre/post` are skipped by name.
3. `CheckDebian()` @ `0x401d90` (called @ `0x400cd0`): `FindSmallFixNumfromDeb` parses the build number out
   of the file name, then two `std::string::compare` calls against `"smallupdate_"` / `"flashupdate_"`
   (`0x401f74`, `0x401f90`). False -> `Unexpected Debian [%s], skip install.`; true -> collected.
4. `std::sort` with `DebianLib::InstallDebCompare` (`0x400d98`), then `DebianLib::ExecDpkg("-i", deb)` for
   each (`0x400e24` -> `0x405080` -> `0x404840`): `fork` (`0x404b58`), the child redirects output to
   `/var/log/dpkg_upgrade.log`, sets `HOME=/root` and calls `execl("/usr/bin/dpkg", …)` (`0x404bdc`).

There is no cryptographic call in the binary
(`strings | grep -icE 'gpg|debsig|signature|pubring|\.asc'` = 0). That is expected: an update package is
never its own verifier.

![image](image/1.png)

![image](image/2.png)

### Where the signature is actually verified
The verifier belongs to the image that is installed when the update is applied (`SRM_RT6600ax_9366.pat`,
sha256 `b33c8dba…43a703`, fetched by the earlier emulation pass from Synology's archive); excerpts in
`poc/base_srm_evidence.txt`:
- `us.tar:./etc/init/smallupdate.conf` — Upstart job that runs `/smallupd@te/smallupd@ter` at boot and then
  removes `/smallupd@te`.
- `us.tar:./etc/dpkg/dpkg.cfg` — `refuse-downgrade`, `log /var/log/dpkg.log`; `./etc/dpkg/dpkg.cfg.d/`
  exists and is empty (no `no-debsig` setting), so dpkg's built-in signature check stays active.
- `us.tar:./etc/debsig/policies/C42CCD870EBD11E7/smallupdate.pol`,
  `hda1.tar:usr/share/debsig/keyrings/C42CCD870EBD11E7/smallupdate.gpg`,
  `hda1.tar:usr/bin/debsig-verify` — a required `origin` signature by key `C42CCD870EBD11E7`.
- `hda1.tar:lib/libsynoinstallcpp.so` (pre-installed updater, `SmallUpdate::InstallDeb`) references
  `/usr/bin/debsig-verify`, `Failed to verify %s`, `/smallupd@te//smallupd@ter`, `/smallupd@te//.CriticalUpdateVersion`.
- None of the 23 packages of the audited update ships a file under `/etc/dpkg`, `/etc/debsig`,
  `/usr/share/debsig`, nor a replacement for `dpkg` / `debsig-verify` (238 data members scanned).

![image](image/3.png)

## Proof of Concept

Goal: make the vendor boot-time chain install attacker-controlled content. Test packages were built from
the real firmware with `poc/build_poc.py`; the injected `postinst` only creates `/tmp/POC_MARKER_*`.

| File staged in `/smallupd@te/` | Change | Expected if the claim were true |
|---|---|---|
| `selfcheck-cu3_5.2-9366-s3_all.deb` | none (vendor-signed original) | installs |
| `selfcheck-cu1_5.2-9366-s1_all.deb` | `postinst` extended, stale `_gpgorigin` kept | installs ("never checked") |
| `selfcheck-cu2_5.2-9366-s2_all.deb` | `postinst` extended, `_gpgorigin` removed | installs |
| `evil-cypress-bin_5.2-9366-s3_all.deb` | attacker-built, unsigned, payload-style name with the system build number | installs |
| `poc-cypress-bin_5.2-0001-s3_all.deb` | attacker-built, unsigned, foreign build number | installs |

Result in the emulated device: **the attack does not succeed.** Only the vendor original was installed;
`/tmp/POC_MARKER_*` count is 0 and no attacker payload file exists (`image/5_emulation.png`).

## Emulation Verification

- Level: **full-system QEMU** (QEMU 10.2.1, aarch64 `virt`, TCG, 4 vCPU, 2 GiB, no network device):
  `qemu-system-aarch64 -M virt -cpu cortex-a72 -accel tcg -smp 4 -m 2048M -nodefaults -display none -monitor
  none -no-reboot -kernel <Ubuntu 6.8.0-31-generic Image> -initrd <srm.cpio.gz + overlay.cpio.gz + poc.cpio.gz>
  -append 'console=ttyAMA0,115200 rdinit=/lab/init loglevel=4 panic=-1 net.ifnames=0' -serial file:<console.log>`
  (`poc/logs/qemu_run3.log`). `emu_boot_probe.py` reports `UnsupportedArch` for this aarch64 image
  (`emulation_evidence/boot.json`), so the vendor userland was booted from an initramfs made of the base
  image (`hda1.tgz`/`hda1_us.tgz`/`hda1_db.tgz`) plus the data of this update's 23 packages (103 files,
  sha256-verified inside the guest).
- Base boot (earlier pass, `emulation_evidence/`): vendor Upstart init and Apache start; TCP 80/443 answer
  `302 -> :8000/:8001`; the admin ports answer HTTP 500 for `/` (CGI is not functional under emulation);
  `GET /webman/modules/nsm-AdminCenter/NSMAdminCenter.js` returns HTTP 200, 852,509 bytes, byte-identical to
  the file shipped by this update (sha256 `12f37c67…9f43`).
- PoC run 3 (`poc/logs/console_run3_boot_time_flow.log`): `/smallupd@te/` was pre-staged with the five
  packages above plus `smallupd@ter`, `configupdate` and `.CriticalUpdateVersion` from this update. Nothing
  was invoked by hand: the vendor job `smallupdate` consumed the directory during boot.
- Observed (verbatim; the guest clock is unset, hence the 1969 dates):

![image](image/4_emulation.png)

![image](image/5_emulation.png)

- Cross-check, run 2 (`poc/logs/console_run2_direct_dpkg_tests.log`): `debsig-verify -v` exits 0
  (``Verified package from `Small patch from Synology Inc.' (Synology Inc.)``) for the vendor original, 13
  (`Failed verification`) for the stale-signature package and 10 (`Origin Signature check failed. This deb
  might not be signed.`) for the three unsigned ones; `dpkg -i` accepts only the first.
- Control, run 1 (`poc/logs/console_run1_no_marker.log`): without `.CriticalUpdateVersion` the installer
  exits without touching any package, confirming step 1 of `main()`.

| Static claim (batch-02 report) | Emulation result |
|---|---|
| `_gpgorigin` "never verified" | Refuted: dpkg/debsig-verify rejects stale and missing signatures in the vendor boot-time flow |
| Authorisation "only by file-name build number" | Refuted as the security decision; the name check exists (`invalid debian name […]`, `Unexpected Debian […]`) and is a filter in front of dpkg |
| The installer itself has no verification code | Confirmed, and harmless: the verifier is the installed dpkg |

Not covered by the emulation: the download path of the pre-installed updater (HTTPS to
`update.synology.com`, its own `debsig-verify` call, `unique`/`buildnumber` checks) was only read
statically; the vendor kernel, flash storage and AppArmor were not emulated.

## Impact

No attacker-controlled package could be installed and no impact was demonstrated. The original finding is
an artefact of auditing an incremental update in isolation: such a `.pat` contains only the packages and
the installer, while the signature policy, the keyring and the verifying dpkg belong to the base image.

## Suggested Remediation

No fix is required. Optional hardening:
1. Make `smallupd@ter` fail closed when dpkg signature verification is disabled; today the guarantee rests
   on `/etc/dpkg/dpkg.cfg.d/` staying empty and on `--force-bad-verify` not being used.
2. Sign `DSM-Security.json` (or add per-package digests) so that the package list is authenticated as well;
   each `.deb` is already verified individually.
3. Audit critical-update packages together with the base image they apply to.

## References
- Firmware URL: https://global.synologydownload.com/download/SRM/criticalupdate/update_pack/9366-3/synology_cypress_rt6600ax.pat
- Base image used for emulation: https://archive.synology.com/download/Os/SRM/1.3.2-9366 (`SRM_RT6600ax_9366.pat`)
- Firmware ID: B02-15

## Verification notes

Re-verified from the real firmware, read-only, with a stdlib unpacker (`poc/verify_static.py`, output
`poc/logs/static_facts.txt`), `llvm-objdump -d -l` on `./smallupd@ter`, and three QEMU boots.

Corrections to the batch-02 report:
1. **"GPG signatures are never verified" is wrong.** The verification point was invisible because only the
   incremental package was analysed. The base image contains the policy, keyring and `debsig-verify`, its
   dpkg is configured to verify, and the emulation shows every tampered/unsigned package being refused.
   The `NO_VERIFY` verdict therefore does not hold for the update chain.
2. **`.CriticalUpdateVersion` is inverted** in the original text ("already installed -> wrap up"). The
   installer returns -1 when the file is missing (`can't find new ciritcal update version`) and only
   proceeds when it exists; run 1 and run 3 show both cases.
3. Minor: 10,752 zero bytes follow offset 9655808 (the original's 9,728 counts from after the two 512-byte
   end blocks); the packages were signed on 2026-04-13, 2026-05-29 and 2026-09-11 (only `selfcheck-cu3`
   carries 2026-09-11T09:05:18Z); `main()` calls the two-argument `ExecDpkg` wrapper at `0x405080`, which
   reaches the three-argument function at `0x404840` cited by the original.

Confirmed as stated: package layout and member list, absent tar-level signature, unsigned JSON, 23/23
`_gpgorigin` members (RSA / SHA-1 / key `c42ccd870ebd11e7`), `main`/`CheckDebian`/`ExecDpkg` addresses and
the `tst x0,#0x7f` exit-status test at `0x404c10`, and zero verification-related strings in the installer.

Emulation evidence: the pre-existing `emulation_evidence/` snapshot stopped at 22:56, before the final
"steady" run finished; its missing outputs (`probes.steady.txt`, `http.steady.*.raw`, `netstat.steady.txt`,
`host-ss.steady.txt`, `console.steady.final.log`, `steady.final.log`, `steady-asset/`) were copied in
unchanged from the lab directory. The PoC runs are new.
