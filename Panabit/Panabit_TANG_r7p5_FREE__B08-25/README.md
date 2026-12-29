# Panabit TANG r7p5 (FREE) — Cloud update client disables TLS verification and sources the server response as root; upgrade packages are never verified

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-829 Inclusion of Functionality from Untrusted Control Sphere (primary), CWE-295 Improper Certificate Validation, CWE-347 Improper Verification of Cryptographic Signature |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (cloud channel, on-path / DNS attacker) |
| Affected firmware | `PanabitFREE_TANGr7p5_20250827_Linux.iso` (TANG(flow-control)r7p5, build 2025-08-27, PAVER=free, MACHINE=amd64) |
| SHA-256 | `d3094c11ba8fcae768f1ae948359a35189632ba0283dab1d6aa7706fec0e3247` |
| Vendor | Panabit |
| Firmware ID | B08-25 |
| Report date | 2026-12-29 |

Other attacker models: 7.6 `AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` if the on-path position must be local (same
segment); 7.2 `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` for the web upload chain (management login, factory default
`admin`/`panabit`). Both attack paths were exercised in emulation (see below).

## Summary

`/usr/panabit/app/webui/bin/system_news_check` is a root shell script that downloads
`https://download.panabit.com:9443/api/DPI_<version>.info` with `curl -k` and then **executes the downloaded file with
`. ${cloud_info}`**. Anyone who can answer that request - an attacker on the path between the appliance and the vendor
cloud, or anyone able to spoof its DNS answer; no certificate is trusted or pinned - runs arbitrary commands as root on
the appliance and can push an arbitrary "signature database" package that the engine loads and that persists in
`/usr/panabit/bin`. The "auto upgrade = off" switch does not stop the package install (dead condition) and the MD5 the
script computes for the package is never compared. Independently, packages uploaded through the web UI (system, DPI,
APP) are not authenticated either: the only checks are file-existence and string tests read from the package itself, the
package manifest `panabit.inf` is *sourced* as root during upload, and the package tree replaces `/usr/panabit` (including
`bin/panaos`, which `ipectrl` then executes) once the admin confirms the dialog.

## Vulnerability Details

Firmware layout: ISO 9660 installer → `images/initrd.img` (xz cpio, Linux 5.4.119, x86-64) → `root/panabit.tgz` →
`/usr/panabit` (copied to tmpfs `/usr/ramdisk` at every boot by `bin/ipectrl:291-292`). Paths below are relative to the
package root `PanabitFREE_TANGr7p5_20250827_Linux3/`.

**1. Cloud update client (`app/webui/bin/system_news_check`)**

![image](image/2.png)

`get_dpi_news()` fetches the "DPI info" file (line 146), only checks that it contains the string `cloud_file_time=`
(line 148) and then sources it (line 158). Because the file is shell code, every line an attacker puts into the HTTPS
response runs as root. `cloud_file_time` and `cloud_dpi_md5` on lines 162 come from the same attacker file, so
`have_new=1` is attacker-chosen as well.

![image](image/1.png)

* Lines 174-179: the "auto upgrade" switch is dead. The block is only reached when `have_new=1` (line 172 returned
  otherwise), so `[ "${upgrade}" != "1" -a "${have_new}" != "1" ]` is always false: with `upgrade=0` (notify only) the
  package is still downloaded and installed.
* Line 197: `pdb_md5=\`do_md5 .../dpi.pdb\`` is the only occurrence of `pdb_md5` in the file - the digest is never
  compared. The `file_md5` in the download URL (line 194) is taken from the attacker file.
* Lines 199-204: the archive is unpacked and `upgrade_sigdb yes` is appended to the event file. `bin/ipe_monitor:78-94`
  then runs `floweye ipe set path=<pkg>/dpi.so` and copies `dict.so`/`dpi.so` into `/usr/ramdisk/bin` and
  `/usr/panabit/bin` (persistent).
* Callers: the daemon (`app/webui/appctrl:208`, started at boot by `ipectrl start`; loop at lines 317-358, first cycle
  120 s after start, then every 12 h) and the web UI "check now" button (`admin/cgi-bin/system/ajax_sys_news:114`).
* Preconditions (verified in emulation): the periodic daemon is **opt-in**. On a fresh installation no
  `/usr/panaetc/web/system_*_check.conf` exists and the daemon exits at line 326. The admin must have saved the
  "auto upgrade" page (`ajax_sys_news set_sys_conf`/`set_dpi_conf`): `system_dpi_check.conf` with `enable=1` for the DPI
  check, and `system_news_check.conf` must also exist, otherwise the daemon dies in its first cycle at its first
  statement, `. ${SYS_CONF}` (line 72): sourcing a missing file is fatal for `#!/bin/sh` = bash (observed directly for
  the same statement on `system_dpi_check.conf`, line 135). `check_apupgrade:23`, `pa_malc_sync:32` and
  `ajax_app_store:13` use `-k` as well.

**2. Web upload chain without any package authentication (`admin/cgi-bin/system/ajax_sys_upload`, verdict NO_VERIFY)**

![image](image/3.png)

`upload_syspkt()` accepts a gzip tar that contains an entry named `urlencode` (line 149), unpacks it (line 163), requires
`panabit.inf` and `.htpasswd` to exist (lines 174-188) and sources the package's own `etc/panabit.inf` as root (line
190). The remaining tests (lines 193-261) compare `OEM`, `NTM`, `TAP`, `BSDVER`, `PAVER` - values that all come from
that same file - and check that `kernel/`, `admin/`, `bin/panaos`, `bin/floweye` exist (lines 299-341). No signature,
key, or digest exists anywhere in the script (the same holds for `upload_dpi`, which sources `dpi.inf` at line 466). After
the confirm dialog (`upgrade_sys_yes`) the tree is copied over `/usr/panabit` (line 386) and `/usr/ramdisk` (line 406),
`upgrade_system yes` is queued (line 418) and `ipe_monitor:166-231` stops the services, runs `ipectrl start` (which
executes the new `bin/panaos`, `ipectrl:700`) and touches `sys_up_success`. The shipped `admin/.htpasswd` is
`admin:panabit`. Related: `ajax_app_store:241,250,268,274` sources `app.inf` and runs `preinstall`, `afterinstall` and
`appctrl` of a downloaded APP package; `ajax_malc:277-281` protects the malicious-IP database import with a hard-coded
AES key (static evidence only).

## Proof of Concept

Reproduction kit: `poc/emu/` (scripts) and `poc/emu/evidence/` (raw records of the run). Vendor scripts were not modified;
the attacker side is `poc/emu/fake_cloud.py`, the package builders are `poc/make_syspkg.sh` and `fake_cloud.py`.

**A. Cloud channel (unauthenticated, on-path or DNS attacker)**

1. Answer `download.panabit.com` with the attacker's address and serve HTTPS on port 9443 with any certificate.
2. Reply to `GET /api/DPI_TANGr7p5.info` with the five expected variables plus shell lines, e.g.
   `id > /usr/panabit/x` (see `DPI_INFO` in `fake_cloud.py`), and serve a gzip tar `panabitdb/{dpi.so,dict.so,...}` at
   `/json/index.php?r=package&action=download_package&file_md5=<value from the info file>`.
3. Wait for the daemon's next cycle (or press "check now"): the appliance sources the response as root and installs the
   archive through `ipe_monitor`.

**B. Web upload (management login, factory default `admin`/`panabit`)**

1. `POST /login/user.cgi?action=local_login&username=<hex>&password=<hex>` - the browser "encrypts" both fields with AES-128-ECB,
   zero padding, static key `Panabit@1024_key` (`admin/img/crypto.js`, `pa_aes_encode`); the reply is `Auth_OK`.
2. `POST /cgi-bin/system/ajax_sys_upload?action=upload_syspkt`, multipart field `file` = `poc_syspkt.tgz` from
   `poc/make_syspkg.sh` (vendor tree + two shell lines appended to `etc/panabit.inf` + `bin/panaos` wrapper). The reply is
   `{"code":0,"msg":"OK"}` and the appended lines have already run as root (line 190).
3. `POST /cgi-bin/system/ajax_sys_upload?action=upgrade_sys_yes&method=sys`: the tree replaces `/usr/panabit`, the
   attacker's `bin/panaos` is executed by `ipectrl start`, `sys_up_success` is created.

## Emulation Verification

* Level: **full system**. `tools/emu/emu_boot_probe.py` reports `UnsupportedArch` for this x86-64 image
  (`emulation_evidence/boot.json`), so the vendor system was installed and booted with `qemu-system-x86_64` 10.2.1
  (Q35, KVM, 4 vCPU, 4 GiB): the ISO kernel + vendor initrd run the vendor `/sbin/xinstall` onto an 8 GiB lab disk
  (2026-12-28T23:48:40Z-23:50:00Z, `poc/emu/vm.py install`), then the disk boots through its own GRUB
  (`poc/emu/vm.py run`, `evidence/qemu-boot.cmd`); `cfgload=1` 31 s after boot. QEMU and the fake cloud run inside
  `unshare -Urn` (loopback only, `links=1 routes=0`), so the guest could only reach the attacker server.
  The only guest-side addition is the observation hook `poc/emu/S99zzpoc` (evidence channel, hosts entry, calls to the
  unmodified vendor scripts; `system_news_check` md5 `76c9d2ca569f3b11474dfde7e294733c` = package file).
* The earlier Codex pass (`emulation_evidence/`) had only reached the HTTPS login page; it was reused as the base recipe.

Commands (lab work dir = `report_dir/_work/lab`, `EMA` = `report_dir/poc/emu`):

```sh
bash $EMA/make_lab_inputs.sh <iso> <lab> $EMA
PYTHON=~/.conda/envs/iotverify/bin/python unshare -Urn bash $EMA/ns_run.sh <lab> run1 $EMA
# guest commands are executed by dropping $EMA/cmd_*.sh into <lab>/runs/run1/queue/ (fake_cloud.py lab channel)
```

Observed (guest clock UTC+8; records in `poc/emu/evidence/`):

| Step | Observation |
|---|---|
| Fresh install, before any PoC | no `system_*_check.conf`, `system_news_check` **not running**; default-on cloud clients `check_apupgrade`, `pa_malc_sync` |
| TLS control, vendor curl 7.68.0 | without `-k`: `exit=60` (certificate rejected); with `-k`: `http=200` from the self-signed server (`CN=download.panabit.com`, TLSv1.3) |
| Only DPI switch saved | daemon pid 1188 died in its first cycle without sending a request (`report_0_...`) |
| Three switches saved, DPI on, `upgrade=0` (daemon pid 20594, left alone; run after the web steps in the same VM) | about 120 s after start the daemon itself fetched `/api/DPI_TANGr7p5.info` and the package; marker `sourced-cloud-info RCE: pid=20594 user=root uid=0 cmdline=/bin/sh /usr/ramdisk/app/webui/bin/system_news_check`; `have_new=1`, `dpi_check_stat=0`; `/usr/panabit/bin/dict.so` md5 `2120e5c8…` → `6ce83c84…` with the attacker marker string; engine `cfgload=1` (`report_6_...`) |
| Same function via the "check now" path | `RCE: pid=11287 … system_news_check get_dpi_news`, archive extracted to `/usr/ramdisk/upgrade/`, `SUCCESS` in `dpiupresult` (`report_1_...`) |
| Web: empty file (negative control) | `{"code":1,...}` - rejected by the `urlencode` test |
| Web: `admin`/`panabit` + crafted package | `Auth_OK` + `Set-Cookie: pauser_…`; upload `{"code":0,"msg":"OK"}`; `uploaded-panabit.inf RCE: pid=18058 user=root uid=0 cmdline=/bin/sh ajax_sys_upload` |
| Web: `upgrade_sys_yes` | `sys_up_success` created; `/usr/panabit/bin/panaos` is now the 265-byte attacker wrapper; `attacker panaos wrapper executed: pid=19207 user=root` |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

![image](image/6_emulation.png)

Not verified dynamically: the APP chain (`ajax_app_store`, `get_app_news`), `ajax_malc`, the ARM build (`/usr/pabin/pacu`),
and the behaviour of the real vendor cloud (the network was never contacted).

### Verification notes

* All cited line numbers were re-read in the firmware (read-only unpack: 7z → xz → cpio → tar; `etc/panabit.inf`
  `BUILDREL="TANG(flow-control)r7p5"`, `BUILDDATE="2025-08-27 17:29:31"`, `WEB_BUILD_TIME=1756288303`) and match the batch
  analysis report (`analysis_batch_08/runs/B08-25/report.md`).
* Correction 1 - the report lists the cloud DPI upgrade as a default "12 h" cycle. It is opt-in: without the saved
  switch files the daemon exits (`system_news_check:317-326`, confirmed in the VM), and with only the DPI file present it
  dies at line 72. The vulnerable code and impact are unchanged once the feature is in use.
* Correction 2 - the request path observed on the emulated device is `/api/DPI_TANGr7p5.info` (`BUILDREL` with the
  parenthesised name removed; the batch report does not spell it out). The lab's first fake info also showed that a
  `cloud_file_time` below `WEB_BUILD_TIME` keeps `have_new=0` and stops before the download: the boot-time run in
  `run1_ttyS2.log` therefore only shows the preconditions, and the positive cloud results come from the later queued
  steps (`cmd_b3_manual.sh`, `cmd_b4_daemon.sh`) in the same VM.
* Confirmed: `-k` at line 23, `. ${cloud_info}` at 158, dead switch 174-179, single occurrence of `pdb_md5`, upload
  CGI lines 149/163/181/190/386/406/418, `admin/.htpasswd` = `admin:panabit`.

## Impact

Root command execution on the appliance without any credential (cloud channel) or with the management login
(web upload; factory default on unconfigured devices): full control of the traffic-management engine, silent
persistence in `/usr/panabit`, interception or tampering of all traffic passing the device, and a foothold on the
management network. A backdoored `dpi.so`/`dict.so` or `panaos` survives reboots.

## Suggested Remediation

1. Verify update metadata and packages with a vendor signature (e.g. `openssl dgst -sha256 -verify` / `minisign`) whose
   public key is stored on the device, *before* using any value from them; parse the info file as data (`key=value`
   whitelist), never with `.`/`source`.
2. Remove `-k` and pin the update server certificate (CA bundle plus `--pinnedpubkey`); drop the DNS lookups through
   `nslookup <public resolver>`; compare the package digest against a value taken from the signed metadata.
3. Force a password change at first login, and fix the `upgrade=0` condition so that "notify only" never installs.

## References

- Firmware URL: https://download.panabit.com:9443/json/index.php?r=package&action=download_package&file_md5=3d01f889923cc2a2c1a44d6ead3fdf6e
- Firmware ID: B08-25 (`cve_reports/Panabit/Panabit_TANG_r7p5_FREE__B08-25`)
- Vendor files: `app/webui/bin/system_news_check`, `app/webui/appctrl`, `bin/ipe_monitor`, `bin/ipectrl`,
  `admin/cgi-bin/system/ajax_sys_upload`, `admin/cgi-bin/system/ajax_sys_news`, `admin/login/user.cgi`, `admin/img/crypto.js`
