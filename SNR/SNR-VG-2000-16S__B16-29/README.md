# SNR SNR-VG-2000-16S — Update packages are never signed: the vendor installer runs package-supplied boot scripts as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `79831123.tar.gz` (package version 79831123, build 2024-05-31, product id 83) |
| SHA-256 | `767308a43b1d01c8aefe3eb43b4a2a4463f90679322a55c35009726f2e504952` |
| Vendor | SNR (NAG; OEM of the Dinstar DAG platform, Rockchip RK3308) |
| Firmware ID | B16-29 |
| Report date | 2026-12-29 |

## CVE Submission Summary
SNR-VG-2000-16S firmware update packages carry no cryptographic signature, and the update path checks MD5 only for 3 of 41 members against reference values supplied inside the same package. Because boot-time installation runs package-supplied scripts as root, an attacker who can submit a package can obtain persistent root execution; forged-package installation and root payload execution were confirmed under emulation.
- **Affected Product & Firmware:** SNR SNR-VG-2000-16S VoIP gateway; firmware `79831123.tar.gz` (build 2024-05-31, product id 83), SHA-256 `767308a43b1d01c8aefe3eb43b4a2a4463f90679322a55c35009726f2e504952`.
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); CVSS 3.1: 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`.
- **Vulnerable Component / Function:** `firmware` web update path (`load_package_proc_stage2` 0x147694, `load_check_all_package_file_md5` 0x146744, `load_file_upgrade_md5_check` 0x1462f8) and boot-time `startapp.sh` / `upgrade` installer.
- **Attack Vector & Preconditions:** Network delivery of a crafted package via the authenticated web upload `/goform/HttpPackageUpload` (default credentials `admin`/`admin` if unchanged); only `rc.start` needs modification, or manifest MD5 values can be updated for gated files.
- **Confirmed Impact:** Persistent arbitrary code execution as `root` at boot, enabling call/credential interception, network pivoting, or device denial of service.

## Summary
The firmware update package of the SNR-VG-2000-16S VoIP gateway carries no cryptographic signature or
MAC, and no step of the update chain verifies one. For an upload through the web interface the
application compares only three of the 41 package members against MD5 values that are read from the
manifest shipped *inside the same package*; the other 38 members — among them the boot script
`rc.start`, the installer `upgrade`, `startapp`, the kernel modules and `cli.lua` — are never looked at.
At the next boot the vendor `startapp.sh` executes the package's own installer as root, which installs
every member and moves `rc.start` to `/flash/etc/`. A package that differs from the official one only
in `rc.start` was accepted by the unmodified vendor chain in QEMU, and the injected lines ran as
`uid=0` on the following boot. The upload is a web form that normally needs an authenticated web user;
the only account the firmware ships is `admin` with password `admin`.

## Vulnerability Details
**Package format** (`poc/ldfcheck.py`). `79831123.tar.gz` is a `tar.gz` holding `package` (XML with 41
`<param name=... md5=...>` entries) and `snrpkgark.ldf`: a 0x30-byte header plus `gzip(tar)` with the 42
package files. Header: `+0x00` length, `+0x04` `0x00070053`, `+0x08` type `0x20`, `+0x14` version
79831123, `+0x18` a CRC-16/XMODEM (`0x628E`) over the stored gzip bytes — an unkeyed checksum that the
PoC simply re-stamps. The package carries no code-signing material (its PEM files are the TLS server
key/certificate and TR-069 CA anchors), and the update path of the application calls no signature or
MAC primitive: the MD5 comparison below is its only integrity check.

**Web upload path** (application `firmware`, ARM EABI5 hard-float, sha256 `894b4ac7…950f2e`, Thumb).
`FirmwareUpload.htm` uploads the `PackageFile` field (form L1081/L1086) to `/goform/HttpPackageUpload` (L626) →
`http_upload_save` 0x14179c. Upload type `0x20` (package) branches at 0x1417d6 to 0x141ae8, ahead of the
ldf header conversion (0x141874) and the CRC check `load_calc_crc` (0x141acc), so the application does
not even validate the container header for this type → `load_package_data_proc` 0x148b50 →
`load_package_proc_stage1` 0x14759c stores the upload as `/backup/apps/upgrade/package.tar.gz` and starts
a timer → `load_package_proc_stage2` 0x147694 (from `webs_timer_proc`) reads the `ver`/`rely`/`name`
attributes of the uploaded manifest, extracts the named container to `/backup/apps/package.ldf`, checks
its header type/cpu/os/product and finally calls `load_check_all_package_file_md5`.

![image](image/1.png)

**The only integrity gate** (0x146744 → 0x1462f8). The container is unpacked with
`/flash/apps/unzipapp` into `/tmp/package`, its own `/tmp/package/package` is parsed, and
`load_file_upgrade_md5_check` is called for exactly three names: `d_remote`, `firmware`, `web`.
For each it takes the expected digest from that manifest
(`aos_cfg_get_param_param(xml, "provision/product/package", name, "md5")`), hashes the file with plain
MD5 over `size + 1` bytes (0x1462ae) and compares the two strings. A missing file returns 6 and a
member without a `md5` attribute returns 8 — both are "accepted" (only values ≤ 3 fail). Whoever builds
the package therefore chooses the reference values: an attacker who modifies `firmware` just writes the
new MD5 into the manifest, and anyone who modifies any other member is not checked at all. For the
official package, hashing `size + 1` bytes (`md5(file + NUL)`) matches all 41 manifest digests; the flaw
is the untrusted source of those digests and the narrow three-file coverage, not a mismatch in the
vendor's own manifest.

![image](image/2.png)

**Activation**. The package ships `startapp` (installed as `/flash/apps/startapp.sh`) and `upgrade`
(gzip → shell). On the next boot `startapp` L512-543 takes the "old upgrade mode" branch:
`upgrade /tmp/package.ldf` → `unzipapp` → untar → L221 `/tmp/upgrade start`. The installer copies every
member (L18-34) and moves `rc.start` to `/flash/etc/` (L125-128); afterwards the device reboots and
executes that file as root. `rc.start` is not among the three gated members.

![image](image/3.png)

On this platform (`aos_get_platform()!=2`) web and download updates follow stage 1 → stage 2 into
`/backup/apps/package.ldf`; the separate `load_package_valid_and_process` branch with `upgradeflag`
applies only when `aos_get_platform()==2` (0x148b5a–0x148b68).

**Further entry points** (strings present in the ELF): `/goform/HttpKernelUpload`,
`HttpRootFSUpload`, `HttpUbootUpload`, `HttpPatchUpload`, `HttpBoardUpload`; plain-text provision URLs
`http://www.dmcld.com/provision/upgrade/` (0x5e0cd0), `http://iad.uccc.cc/provision/upgrade/` (0x5e1e18)
and `http://10.10.10.10/tftpboot/` (0x5e1f48). `load_package_data_proc` is also reached from the download
task code (0x145b70 in `load_task_process`) and from 0x165248, so network-delivered packages take the
same stage 1/stage 2 path. Factory credentials: `config_default` L635-640 (web) and L646-651 (CLI), both `admin`/`admin`.

## Proof of Concept
`poc/mkpoc.py` rebuilds the package from the official file. Exactly one member changes: three lines are
inserted after the shebang of `rc.start` (append a line to `/backup/apps/poc_marker.txt`); the manifests,
`upgrade`, `startapp`, `firmware`, `web` and `d_remote` stay byte-identical and the header length and
CRC-16 are re-stamped (`0x628E` → `0xF5AE`). Container `snrpkgark.ldf`: sha256 `4831cbbd…` (reproducible).
The outer `poc.tar.gz` of the recorded run is 4,423,875 bytes, sha256 `bf0d71864e11ee81f5302f1cc84912093abd8eba8fb0934160722dafb1487c43`
(its gzip header carries the build time, so a rebuild differs there). `rc.start` sha256 `e767a339…` → `3164ea2a…` (`poc/emu/evidence/mkpoc.log`).

1. `python3 -I poc/mkpoc.py <79831123.tar.gz> <out>` → `<out>/poc.tar.gz`.
2. On the device: log in to the web UI, upload the file on the firmware-upgrade page
   (`PackageFile` → `/goform/HttpPackageUpload`), then reboot. Stage 2 accepts it: the three gated
   members are untouched (`ret=4` in the qemu-user run below).
3. Next boot: `old upgrade mode` → `upgrade success...` → automatic reboot.
4. Boot after that: `/flash/etc/rc.start` is the attacker's file; its lines run as root before anything else.

The same holds for `d_remote`, `firmware` or `web` once their `md5` attributes are updated (shown for `firmware` in `image/5_emulation.png`).

## Impact
An attacker who can deliver an update package gains persistent root code execution on the gateway: the
boot script, the application, the remote-access agent `d_remote`, kernel modules and the CLI run with
the attacker's content at every start. This allows call and credential interception on a VoIP gateway,
use of the device as a proxy into the operator network, and replacement of the TR-069 trust anchors.
Unchecked members such as `startapp` or the kernel modules also allow bricking the device. With the
default `admin/admin` account the precondition collapses to network access to the web UI; plain-text
provisioning/download URLs in the firmware also indicate a potential unauthenticated network delivery path.

## Suggested Remediation
1. Sign every update container (e.g. RSA-3072 or ECDSA P-256 over the SHA-256 digest of the manifest and
   all members) with an offline vendor key and verify the signature with a public key stored in the base
   system before anything is stored, flashed or executed — including the boot-time `upgrade` script and
   the kernel/rootfs/U-Boot/patch/board uploads. Refuse unsigned packages and keep the running image.
2. Cover every member with the manifest, bind the manifest to the container, and treat both as untrusted
   input; replace the unkeyed CRC-16 by the signed digest.
3. Fetch updates only over HTTPS with a pinned CA, disable `http`/`tftp`/`ftp` transports, and ship no
   default password (force a change at first login).

## Emulation Verification
**Lab setup** (`poc/emu/`, QEMU 10.2.1, command line in `poc/emu/evidence/qemu_command_line.txt`):
`qemu-system-arm -M virt -cpu max -accel tcg -m 768M`, Debian kernel `vmlinuz-6.1.0-50-armmp`, an
initramfs built from the staged package, three ext4 virtio-blk disks for `/flash`, `/backup` and
`/userfs` so state survives guest reboots, a GPIO-SPI device tree, Debian bookworm armhf BusyBox/glibc
2.36/libssl 1.0.2 and SONAME-only stubs for three libraries absent from the package. The vendor
application, `rc.start`, `startapp`, `upgrade` and all package members run unmodified; lab stand-ins
`/flash/apps/unzipapp` and `checkldf` (`poc/unzipapp.c`) validate header word `0x00070053` and CRC-16.

```sh
bash poc/emu/build_lab.sh _work/lab <79831123.tar.gz> emulation_evidence poc
python3 -I poc/mkpoc.py <79831123.tar.gz> _work/run
python3 poc/emu/vm.py start _work/lab poc _work/run/r1
python3 poc/emu/vm.py http _work/run/r1 / ; python3 poc/emu/vm.py http _work/run/r1 /Login.htm
python3 poc/emu/stage.py _work/run/r1 _work/run/poc.tar.gz _work/run/r1
python3 poc/emu/vm.py ctl _work/run/r1 "sync; reboot -f"
python3 poc/emu/vm.py stop _work/run/r1
bash poc/emu/md5check.sh _work/lab _work/run/poc.tar.gz _work/run/md5
```

**Observed, full system** (raw console `poc/emu/evidence/console_full.log`, 1,293 lines; replayed from an
empty `_work/` with the same result in `poc/emu/evidence/replay_2026-12-29.log`):
- Boot #1: `LAB_READY uptime=48.00`; `GET /` → `HTTP/1.0 302 Redirect`, `Location: http://192.168.0.1/Login.htm`,
  `Server: Web Server/4.3.0 MatrixSSL/4.3.0-OPEN`; `GET /Login.htm` → `200`, 7,460 bytes; `rc.start` sha256
  `e767a339…` (vendor).
- Package delivery to the post-stage-2 state: the forged package was placed using the vendor's stage 1/2
  commands (`poc/emu/stage.py`): `/backup/apps/upgrade/package.tar.gz` → `tar -zxf … snrpkgark.ldf -C /tmp`
  → `/backup/apps/package.ldf` (sha256 `4831cbbd…`).
- Boot #2 (real kernel reboot): `old upgrade mode` → `unzipapp: /tmp/package.ldf … crc=0xf5ae header=0xf5ae -> OK`
  → `upgrade_gerneal: upgrade rc.start` → `upgrade success...` → `Upgrade result 0` →
  `Reboot in start script upgrade ldf success`.
- Boot #3: `/flash/etc/rc.start` sha256 `3164ea2a…` (forged); console `B16-29 PoC: attacker-controlled
  /flash/etc/rc.start running as uid=0 user=root uptime=11.65`; shell `uid=0(root) gid=0(root)`,
  `startapp.sh` unchanged (`6fb0e6d6…`); application running again (`GET /` → 302, `/Login.htm` → 200).

![image](image/4_emulation.png)

**Observed, MD5-gate execution under qemu-arm.** The unmodified vendor application was loaded with a
small `LD_PRELOAD` driver that calls the vendor's own `aos_cfg_get_param_param`, `aos_get_calc_hash_str`
(MD5) and `aos_stricmp` in the sequence used by `load_file_upgrade_md5_check`, exiting before `main()`.
The driver reads each file (`size` bytes plus the terminating NUL, matching the vendor wrapper) before
calling those three functions (`poc/emu/md5check_hook.c`, log `poc/emu/evidence/md5check.log`). Observed results:
- Official package: `d_remote`, `firmware` and `web` all return `ret=4 ACCEPT`.
- Forged PoC package: `d_remote`, `firmware` and `web` all return `ret=4 ACCEPT`; querying `rc.start`
  directly returns `ret=3 DAMAGED`, confirming the boot script itself is outside the three-file gate.
- `firmware` with one flipped byte and the official manifest: `ret=3 DAMAGED`; with the manifest's `md5`
  value rewritten to match: `ret=4 ACCEPT`.

![image](image/5_emulation.png)

| Static finding | Observed dynamic result |
|---|---|
| Container uses an unkeyed CRC-16 at `+0x18` | Rebuilt container with re-stamped CRC `0xF5AE` accepted by the `unzipapp`/`checkldf` checks |
| Gate covers only `d_remote`, `firmware`, `web` | PoC package passes for all three; `rc.start` is not checked by the gate |
| Expected MD5 comes from the package's own manifest | Tampered `firmware` rejected with the official manifest, accepted with a rewritten one |
| `startapp` L221 runs `/tmp/upgrade start` as root; installer L126 installs `rc.start` | Forged `rc.start` installed on boot #2 and executed as `uid=0` on boot #3 |

## References
- Firmware URL: https://data.nag.ru/SNR%20VoIP/VoIP%20Gateway/Firmware/SNR-VG-2000-16S/79831123.tar.gz
- Firmware ID: B16-29 (PoC, emulation scripts and logs: `poc/README.md` and `poc/emu/evidence/`)
- Same platform, earlier package: `cve_reports/Dinstar/DAG1000-4_8S__B08-18/README.md`

