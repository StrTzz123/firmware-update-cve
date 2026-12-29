# PBI DIH-1000X — Upgrade packages are never authenticated (self-referential MD5, fail-open) and run as root; the upload filename reaches `/bin/sh -c`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-354 (Improper Validation of Integrity Check Value), CWE-78 (OS Command Injection) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (requires administrator web session `role=1`, obtainable via shipped default `admin`/`admin`) |
| Affected firmware | `1000X-1.1.1.5-b1-20220512(1).upg` (PBI DIH-1000X, 6000V web application 1.1.1.5-b1, x86-64) |
| SHA-256 | `b1b77d00622db1bd311f6c52835570f19f9ad78cfda39af352cd3083d2db93ed` |
| Vendor | PBI |
| Firmware ID | B04-17 |
| Report date | 2026-12-29 |

## CVE Submission Summary

The PBI DIH-1000X 6000V web application never authenticates uploaded `.upg` firmware packages and additionally passes the upload filename to `/bin/sh -c`, allowing an authenticated administrator to execute arbitrary code as root. Both flaws were dynamically confirmed against the unmodified vendor application in full-system x86-64 QEMU using the factory-default `admin`/`admin` credentials.

- **Affected Product & Firmware:** PBI DIH-1000X, 6000V web application 1.1.1.5-b1 (`1000X-1.1.1.5-b1-20220512(1).upg`, x86-64).
- **Vulnerability Type & CWE:** Improper Verification of Cryptographic Signature (CWE-347), Improper Validation of Integrity Check Value (CWE-354), and OS Command Injection (CWE-78); CVSS 3.1: 7.2.
- **Vulnerable Component / Function:** `SystemConstroller` endpoints `uploadUpgradeFile.do` / `upgrade.do`; `SystemServiceImpl.uploadFile` and `UpgradeFileDecodeUtils.decodeFiles` / `generateMD5File`.
- **Attack Vector & Preconditions:** Network access to the management interface with an admin-role session (`role=1`, satisfied by shipped default `admin`/`admin`); upload a package lacking `md5` (or with self-computed double MD5) or use shell metacharacters in the multipart filename, then invoke `upgrade.do` (or rely on the upload-time `chmod` injection).
- **Confirmed Impact:** Arbitrary command and `upgrade.sh` execution with uid 0 (`root`), enabling replacement of the JDK, Tomcat and web application and persistent compromise via `/etc/rc.d/rc.local`.

## Summary

The DIH-1000X is updated through the Spring-MVC application `6000V` (Tomcat 7.0.107, Java 1.7.0_71): an
operator uploads a `.upg` package to `uploadUpgradeFile.do`, the device unpacks it under
`/usr/local/upgrades/<filename>/`, and `upgrade.do` later runs `<path>/upgrade.sh` with
`Runtime.exec(String[]{"/bin/sh", ...})`. Nothing in this chain authenticates the package: there is no
signature and no key anywhere in the 721 classes of the application, and the only integrity check
compares a value stored **inside the package** (`md5`) with an unkeyed digest the device computes over
the files it has just extracted from the same package. If the package has no `md5` entry the check is
skipped entirely. A second flaw passes the unfiltered multipart filename into
`/bin/sh -c "chmod 777 -R <path>"`. Both were confirmed dynamically: the unmodified vendor application
was booted in an x86-64 QEMU guest, logged in with the factory-default `admin`/`admin`, and executed
attacker scripts and injected commands with uid 0.

## Vulnerability Details

**The artifact.** The `.upg` file (112,825,303 bytes) is a length-prefixed container with no magic:
`[u32 ver_len][version][u32 count]` followed by `count` × `[u8 type][u32 dir_len][dir][u32 name_len][name][u64 size][data]`.
It holds 14 entries (header version `1.1.1.5-b1`): `jdk.sh`, `pbi_app_daemon.sh`, `upgrade.sh`
(offset 0x3CF), six `*.tar.xz` payloads (`jdk`, `tomcat`, `6000V`, `sdk`, `mserver`, `mserver-rtsp`) and a
32-byte `md5` entry `930a15daf8953f723c20c473e1e2c2e7` (offset 0x6B993B7). The last entry ends exactly at the
file size (0x6B993D7): there is no signature, certificate or vendor key anywhere in the format.

**Update engine (inside `6000V.tar.xz` → `/usr/tomcat/webapps/6000V`).** `6000V-servlet.xml` maps
`uploadUpgradeFile.do`, `upgrade.do` and `deleteUpgradeFiles.do` to `SystemConstroller` behind the global
`UserInterceptor` (session + role permission required; only `/`, `/login.do`, `/logout.do`,
`/languageChange.do` and `/getSystemProductNameAndDeviceName.do` are anonymous). The chain is:

1. `SystemConstroller.uploadUpgradeFile` reads `type` and the multipart part `upgardeFile` and calls
   `SystemServiceImpl.uploadFile(file, 1)`.
2. `UpgradeFileDecodeUtils.decodeFiles` (offsets 10–69) builds `path = "/usr/local/upgrades/" +
   getOriginalFilename().substring(0, lastIndexOf('.'))`, creates the directory, writes `version.conf`
   from the header and every entry with `File.mkdirs` / `new FileOutputStream(path)` — before any check.
3. `uploadFile` (offsets 462–637, source lines 601–623) performs the only check, shown in image 1.

![image](image/1.png)

- The reference value is the package's own `<path>/md5` file (offsets 462–505).
- **Fail-open:** if that file does not exist, `ifeq -> 602` (offset 505) jumps over the comparison
  straight to `addUpgradeInfo` — the package is registered.
- The compared value comes from `UpgradeFileDecodeUtils.generateMD5File` (image 2): an unkeyed digest over
  the *top-level files the device has just written*, skipping `md5` and `version.conf`; files placed in
  sub-directories through the entry's `dir` field are not covered at all. Because the code ends with
  `DigestUtils.md5Hex(md.digest())` (offset 204) the stored value is actually a double MD5,
  `md5(md5(files).digest())` — an attacker computes it exactly like the device (verified, see below).
- After the check the package is registered (`addUpgradeInfo`, offset 607) and
  `ShellUtils.execShellCmd("chmod 777 -R " + info.getPath(), false)` runs (offsets 613–634), which makes
  the just-checked directory world-writable; nothing is re-verified before execution.

![image](image/2.png)

4. `SystemServiceImpl.upgrade(path)` (image 3) looks the path up in the registered list, optionally
  imports `<path>/6000V.sql` with the hard-coded MySQL root password, stores the package's version string,
   and calls `Runtime.getRuntime().exec(new String[]{"/bin/sh", path + "/upgrade.sh"})` (offsets 226–250).
   The vendor `upgrade.sh` removes `/usr/jdk`, `/usr/tomcat` and the application, unpacks the package's
   `tar.xz` files, edits `/etc/rc.d/rc.local` and reboots. `initUpgradeInfos()` registers *every*
   directory found under `/usr/local/upgrades/` at boot without any check.

![image](image/3.png)

**No signature verification.** Scanning the constant pools of all 721 class files under
`WEB-INF/classes` and of the 13 classes in `authorization.jar` finds no reference to
`java/security/Signature`, `PublicKey`, `RSAPublicKey`, `Certificate` or `KeyPair`; `MessageDigest` is
referenced only by `UpgradeFileDecodeUtils` and `SystemServiceImpl`.

**Second flaw — command injection through the upload filename (CWE-78).** The filename is used verbatim in
`path` (image 2, offsets 11–45) and `path` is concatenated into a shell command (image 1, offsets 613–634;
`ShellUtils.execShellCmd` = `ProcessBuilder("/bin/sh", "-c", cmd)`, image 3). Filenames cannot contain `/`
or `\` (`CommonsMultipartFile.getOriginalFilename()` of the bundled `spring-web-4.3.4.RELEASE.jar`, offsets
17–57, keeps the base name only — confirmed dynamically), but `;`, `$`, `>` and spaces pass: `x;id>pwned.txt;.upg` executes
`chmod 777 -R /usr/local/upgrades/x;id>pwned.txt;`. The container's `dir`/`name` fields are not
normalised either (`File.mkdirs`, `FileOutputStream` on a path containing `../`), which statically allows
writing outside the upgrade directory.

**Related endpoint and class-file verification.** `deleteUpgradeFiles.do` passes a `path` to `rm -rf` only
when `getUpgradeInfoByPath` matches a registered upgrade entry, not for arbitrary unregistered paths.
Disassembly listings are archived in `poc/evidence/disasm/` (`SystemServiceImpl.class` SHA-256
`7a2624d16378d3251ef9688d57fd76f49ea62561bbe386e1627c102937883090`).

**Preconditions.** The endpoints need an authenticated session that passes the interceptor's
`checkUserPermissions` (verified for the `admin` account; anonymous requests are refused). `6000V.sql` (lines 89–92) ships the accounts `6000v`/`6000vadmin` (role 0), `admin`/`admin`
(role 1), `root`/`12345` (role 2) and `vistor` with an empty password (role 3); `UserManagerImpl` compares
the password with plain `String.equals`, so the default `admin`/`admin` is enough on an unconfigured device.
`upgrade.sh` edits `/etc/rc.d/rc.local` and replaces `/usr/jdk`, and `reboot()` writes to
`/proc/sysrq-trigger`; consistent with these operations, Tomcat and the executed scripts were observed running with uid 0.

## Proof of Concept

Scripts are in `poc/` (see `poc/README.md`); the whole run takes about one minute:

```sh
cd ~/FirmwareUpdateAudit/cve_reports/PBI/DIH-1000X__B04-17
bash poc/reproduce.sh "<download dir>/1000X-1.1.1.5-b1-20220512(1).upg" _work/rerun _work/rerun_out
```

1. `POST /login.do?loginType=0` with `username=admin&password=admin` → `302 jsp/layout/main.jsp`.
2. Command injection: `POST /uploadUpgradeFile.do?type=1` with part `upgardeFile` named
   `x;id>pwned.txt;.upg` (and `x;id>${HOME}pbi_pwned2.txt;.upg`) → `Upload_Success`; the files appear with
   `uid=0(root)`.
3. Unsigned package: `evil_nomd5.upg` (`upgrade.sh` + header version, **no `md5` entry**) → `Upload_Success`.
4. Forged checksum: `evil_md5.upg` whose `md5` entry is `md5(md5(upgrade.sh).digest())` → `Upload_Success`.
   Control: the same package with `md5` = 32 zeros → `MD5 checkout failure` and it is not registered.
5. `POST /upgrade.do` with `path=/usr/local/upgrades/evil_nomd5` (and `/evil_md5`) → the package's
   `upgrade.sh` runs as root. In the PoC it only writes marker files.

## Impact

An attacker who can reach the management interface with an admin-role account — including the factory
default `admin`/`admin` — gets arbitrary code execution as root: by uploading a package without `md5` entry or with
a self-computed checksum and clicking "upgrade", or directly through shell metacharacters in the upload
filename. The package replaces the JDK, Tomcat and the application and edits `/etc/rc.d/rc.local`, so the
compromise survives reboots; the device version string is whatever the package declares (no anti-rollback).

## Suggested Remediation

1. Sign the package (e.g. Ed25519/RSA-PSS over a manifest of all entries) with a vendor key stored on the
   device and verify the signature in `uploadFile()` **before** extracting anything; drop the self-referential
   `md5` comparison and the fail-open path.
2. Never build shell commands from request data: pass the upload to `ProcessBuilder` with an argument array
   (or plain Java file APIs for `chmod`/delete), and validate the filename against a strict whitelist.
3. Reject entry names containing path separators or `..`, resolve and canonicalise every target under
   `/usr/local/upgrades/`, re-verify at execution time, and do not run Tomcat as root.

## Emulation Verification

- **Environment:** full-system QEMU (`qemu-system-x86_64` 10.2.1, KVM, x86-64 guest) running an Ubuntu
  5.15.0-1004-kvm kernel, bionic user space, MySQL 5.7 initialised from the package's `6000V.sql`, and the
  package's own `jdk`, `tomcat`, `6000V`, `sdk`, `mserver`, `mserver-rtsp` trees installed at their upgrade
  paths — vendor classes, JSPs and binaries unmodified. Guest network is `restrict=on`, with port 80
  forwarded only to `127.0.0.1:<port>`.
- **Command:** `cd report_dir && bash poc/reproduce.sh <firmware> <workdir> <outdir>` (runs
  `poc/poc.py` against the forwarded port; QEMU command line in `emulation_evidence/report_run/NOTES.md`).
  Archived run: `emulation_evidence/report_run/final/` (host port 42061, Tomcat reported `Server startup`
  21 s after launch, guest powered off cleanly after 34 s; the PoC was also re-run from empty work
  directories in 50 s and 54 s with identical results).
- **Observed** (transcript of image 4, guest dump and vendor application log of image 5):

| Step | Request | Result |
|---|---|---|
| anonymous | `POST /upgrade.do` (`path=/usr/local/upgrades/bootpoc`, registered at boot) | `HTTP 200`, `Content-Length: 0`; no `Start Upgrade` line in the application log |
| 2 | `POST /login.do` `admin`/`admin` | `302` to `jsp/layout/main.jsp` |
| 3 | upload `x;id>pwned.txt;.upg` | `Upload_Success`; `/usr/tomcat/bin/pwned.txt` = `uid=0(root) gid=0(root)` (Tomcat working directory) |
| 4 | upload `evil_nomd5.upg` (no `md5`) | `Upload_Success`, listed with `"md5":"eb0face8…"` and nothing to compare |
| 5 | upload `evil_md5.upg` (forged) | `Upload_Success`; device value `82e661ad44cb4998501c3000f25ab71e` = forged entry = `md5(md5(upgrade.sh).digest())` |
| 6 | control with wrong `md5` | `MD5 checkout failure. There is a problem with the update file!!!`, not listed, and its marker file was never created |
| 7 | `POST /upgrade.do` for `evil_nomd5`, `evil_md5`, `bootpoc` | vendor log `upgrade:780~~PBI-POC … ran as uid 0`; marker files: `euid: 0 user: root`, parent = `java` with `parent uid: 0` |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

The Tomcat process itself runs with `Uid: 0 0 0 0` in the guest. `upgrade.do` also answers `Upgrade_Success`
for an unregistered or rejected path, so execution was established from the root-owned marker files and
the vendor application log lines rather than the HTTP response alone.

## References

- Firmware URL: https://data.nag.wiki/PBI/Software/DIH-1000X/1000X-1.1.1.5-b1-20220512%281%29.upg
- Firmware ID: B04-17
- Evidence: `emulation_evidence/` (environment record and `report_run/`), `poc/` (scripts, crafted packages, disassembly)
