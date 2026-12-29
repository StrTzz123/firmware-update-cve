# Bticino Energy Manager Web Server PM1WS10 — Zip-Slip arbitrary file write and unverified firmware upload via `/x/raw?upload`

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-23 (Relative Path Traversal) — primary; chain: CWE-494 (Download of Code Without Integrity Check), CWE-862 (Missing Authorization) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `Energy_Manager_Web_Server_PM1WS10_32_255_4_0_1.zip` (FW 32.255.4.0.1; `wsmeasure.jar` `version=4.0.1`, `checkpoint=15`, HSYCO 3.10.0 BETA Build 0140) |
| SHA-256 | `9d141e244a19c3eebcd9d6ca7870df68428e023fdfe1dbcb35c93a2a19b99b75` (zip); `e331019367d34a1d3a1f42d08227d8dd6d915fbe39df7619a0c0f77e31aac7d2` (`wsmeasure.jar`) |
| Vendor | Bticino (Legrand) — HSYCO web framework, application plugin `plugins/wsmeasure` |
| Firmware ID | B15-04 |
| Report date | 2026-12-28 |

## Summary

The "firmware" published for the Energy Manager Web Server PM1WS10 is the Java application archive `wsmeasure.jar`. Its web
interface has an **Upgrade** page that posts a file to `POST /x/raw?upload`, handled by `plugins.wsmeasure.user.upload()`.
For `*.zip` uploads (plugin packages) the handler extracts the archive with `new File("plugins", entryName)` and only
checks that each entry name *starts with the zip's base name* — `..` segments are never resolved or rejected
(**Zip-Slip, CWE-23**). A file named `evil.zip` with an entry `evil/../../wsmeasure.jar` therefore overwrites the
application itself; entries with enough `../` reach any path (e.g. `/etc/init.d/…`). For `wsmeasure.jar` uploads the only
validation is the `checkpoint` number that the uploaded jar declares in its own `wsmeasure.manifest` (accepted when
`>= 15`) — there is no signature, hash or trust anchor (**CWE-494**). The endpoint is gated by session-key validity only,
no administrator role is required (**CWE-862**), and HSYCO restarts the JVM automatically when `wsmeasure.jar` changes.
Any user holding a 5-digit web PIN consequently gets persistent code execution with the privileges of the HSYCO process.

## Vulnerability Details

**Location:** `wsmeasure.jar!plugins/wsmeasure/user.class` (class-file version 49.0, 217,781 bytes, debug tables present).

**Request path (static, `javap`):** `RequestProcessor.httpRaw()` → `authorizationCheck()` → `Access.checkFilesRequest(keyCookie, null, …)`
→ `userCode.httpRawEvent(...)` → `plugins.wsmeasure.user.httpRawEvent(...)`: if the query equals `"upload"` the whole POST
body is read into memory and passed to `upload(".", body)` (offsets 295–303, 363–389). `upload()` is a hand-written
multipart parser; the part's `filename` is reduced to its last path component, then:

* `filename.endsWith(".zip")` → `unzip(new File(new File("plugins"), filename), bodyPart)` — **no other check** (offsets 364–459);
* `filename` is `wsmeasure.jar` / `wsmeasureill.jar` → `validateJarUpload(body, …)`, write `.~wsmeasure.jar`, `renameTo(wsmeasure.jar)`
  (return value discarded, offsets 530–584).

![image](image/1.png)

**Root cause — `unzip()` (source lines `user.java:10506-10534`, reconstructed from the bytecode and its `LocalVariableTable`):**

```java
String basepath    = zipfile.getParent();                          // "plugins"
String zipbasepath = zipname.substring(0, zipname.length() - 4);   // "evil" for evil.zip
while ((entry = zin.getNextEntry()) != null) {
    if (entry.getName().startsWith(zipbasepath) && !entry.isDirectory()) {   // offsets 60-76
        File entryfile = new File(basepath, entry.getName());                 // offset 79-89: no getCanonicalPath(), no ".." check
        mkdir(entryfile.getParentFile());                                    // offset 94-99
        FileOutputStream fos = new FileOutputStream(entryfile);              // offset 102-108
        ...
```

`pathSanityCheck()` (canonical-path containment) exists in the same class but is only applied to the destination
*directories* in `upload()` (offsets 30, 399, 527), never to archive entry names.

![image](image/2.png)

**Second defect — the only "verification" of a firmware jar is attacker-controlled.** `validateJarUpload()`
(`user.java:4476-4497`) streams the upload through `JarInputStream`, reads the entry `wsmeasure.manifest` and returns
`Integer.parseInt(props.getProperty("checkpoint")) >= CHECKPOINT` (offsets 113–135). `CHECKPOINT` is loaded from the
installed `wsmeasure.manifest` by `getUserVersion()` (offsets 59–69; the HSYCO log shows `WSMEASURE 4.0.1` at start-up).
No class of `com/hsyco/` or `plugins/wsmeasure/` verifies a signature or digest on this path, and the vendor archive
itself is unsigned (`META-INF/` only carries third-party BouncyCastle/Eclipse signature files).

**Reachability.** `RequestProcessor.httpRaw()` accepts the request when `authorizationCheck()` returns true, or — without
any session — when `Access.isTrustedIP(addr) && Configuration.HTTPServerLowSecurityEnabled` (offsets 13–33).
`authorizationCheck()` calls `Access.checkFilesRequest(cookie "key", null, …)`, i.e. a session-key validity check with no
path/role parameter (offsets 11–38, 149–170); `Access.checkKey()` can reject "ADMINISTRATION PAGES" for non-admin
sessions, but that branch (offsets 755–783) is keyed on its `path` argument, which is `null` here. In
`plugins.wsmeasure.user` the helper `userAdministratorCheck()` is
called from 11 places (`dbZip` offset 3, `setAccess` 11, `setTrialCode` 1, `reqAccess` 21, `setSystemSettings` 3,
`setAdvancedSystemSettings` 12, `setTime` 1, `reports` 473/569, `userCommandInternal` 6) — never from
`httpRawEvent()`, `upload()`, `unzip()` or `validateJarUpload()`. User PINs are 5 digits (`Access.newUser`: `[0-9]{5,5}`).

![image](image/3.png)

**Activation.** `fixHsycoIni()` (called from `StartupEvent()`) keeps `wsmeasure.jar` in the `AutoKillFiles` list of
`hsyco.ini`; the HSYCO main loop calls `Configuration.autoKillFilesCheck()` (offset 1380) and exits with
`"…auto kill files changed, preparing to exit..."` → `System.exit(0)`, after which the supervisor starts the JVM again —
now loading the replaced jar. The UI text confirms the design: *"The system will close all connections and perform the
upgrade then it will restart automatically"* (`www/big/text_en.txt:219`). The process runs as root on the device: the same
user code executes `/etc/init.d/ssh stop|start` and `killall sshd` (`restartSSH()`).

## Proof of Concept

Scripts: `poc/poc.py` (request builder/sender), `poc/emu/` (emulation driver, see next section). Tested only against the
emulator; no vendor device was contacted.

1. Build the request (a zip whose entry names start with the zip's base name and then walk up):

   ```sh
   python3 poc/poc.py gen zipslip --vendor-jar wsmeasure.jar -o /tmp/req1
   python3 poc/poc.py gen zipjar  --vendor-jar wsmeasure.jar --checkpoint 14 -o /tmp/req4   # evil/../../wsmeasure.jar
   ```
2. Send it with the session cookie of **any** PIN user:

   ```sh
   python3 poc/poc.py send https://<device>/ --cookie "key=<session key>" --body /tmp/req1.body
   ```

   ```http
   POST /x/raw?upload HTTP/1.1
   Cookie: key=<session key of any PIN user>
   Content-Type: multipart/form-data; boundary=----B15WebKitFormBoundary7f3a9c51

   ------B15WebKitFormBoundary7f3a9c51
   Content-Disposition: form-data; name="file"; filename="evil.zip"

   PK..  (entries: "evil/" , "evil/../../../../../../../../tmp/B15-04_ZIPSLIP_PROOF.txt")
   ------B15WebKitFormBoundary7f3a9c51--
   ```

3. The handler answers `ok` (`error` only when `upload()` returns -1: checkpoint too low, unexpected file name or an
   exception) and the files are written immediately; replacing `wsmeasure.jar` triggers the automatic restart. The same
   effect without any zip: a rebuilt `wsmeasure.jar` whose `wsmeasure.manifest` says `checkpoint=999999` (`gen jar`).

![image](image/4_emulation.png)

## Emulation Verification

**Level: full-system QEMU** (`qemu-system-arm -M virt -cpu cortex-a15 -m 1536 -smp 2 -accel tcg`, Debian kernel
`vmlinuz-6.1.0-50-armmp`, initramfs with BusyBox and Debian bookworm armhf `openjdk-17-jre-headless` 17.0.19; no network;
`tools/emu/emu_boot_probe.py` reports `UnsupportedArch` because the release has no rootfs — it is a Java archive).

*Whole application (Codex evidence, `emulation_evidence/`, 5 boots).* HSYCO 3.10.0 starts, initialises its database and loads
`WSMEASURE 4.0.1`, then loops on `License error: license key not found`; no TCP listener is ever opened (33 `netstat`
samples; every `curl` probe fails with connection reset / TLS handshake failure). The HTTP front-end therefore cannot be
booted without a vendor licence.

![image](image/5_emulation.png)

*Vulnerable handler (this report).* `poc/emu/UploadHarness.java` loads the **unmodified** vendor jar
(`sha256 e3310193…` verified in the guest) inside the same kind of VM and hands each `poc.py` request to
`plugins.wsmeasure.user.httpRawEvent()` with the arguments `RequestProcessor.httpRaw()` passes (offsets 121–144): body
stream in, raw response bytes out. Run of 2026-12-28 12:37–12:42 UTC, JVM as uid 0, `user.dir=/opt/wsmeasure`,
`getUserVersion()` → `WSMEASURE 4.0.1`, `CHECKPOINT = 15`. Command (guest `/init`, `poc/emu/guest-init.sh`):

```sh
java -Xmx320m -cp /harness/harness.jar:/opt/wsmeasure/wsmeasure.jar UploadHarness wsmeasure.jar /harness/req1_zipslip.http
```

| # | Uploaded part | Vendor response | Observed in the guest |
|---|---|---|---|
| 1 | `evil.zip`, entry `evil/../../../../../../../../tmp/B15-04_ZIPSLIP_PROOF.txt` | `200 OK` / `ok` | `/tmp/B15-04_ZIPSLIP_PROOF.txt` (65 B, mode 666) written **outside** the application directory; `plugins/evil/` (777) created |
| 2 | `wsmeasure.jar`, own manifest `checkpoint=14` | `200 OK` / `error` | `wsmeasure.jar` unchanged (`e3310193…`) — the checkpoint compare is the only gate |
| 3 | `wsmeasure.jar`, manifest `checkpoint=999999`, plus a marker entry | `200 OK` / `ok` | `wsmeasure.jar` replaced by the attacker jar (`5dca2fe6…`, 39,014,980 B, mode 666), no temp file left, marker entry present |
| 4 | `evil.zip`, entry `evil/../../wsmeasure.jar` = the checkpoint-14 jar of step 2 | `200 OK` / `ok` | `wsmeasure.jar` replaced (`026fd026…`, manifest `checkpoint=14`) — **the jar rejected in step 2 is installed through the zip branch** |

| Static claim | Dynamic result |
|---|---|
| Zip entry names are written without containment (`unzip()` 60–123) | Confirmed: file created at `/tmp/…` from the application directory (step 1) |
| `.zip` branch skips `validateJarUpload()` | Confirmed: checkpoint-14 jar installed via `evil/../../wsmeasure.jar` (step 4) |
| Jar validation = uploaded `checkpoint >= 15`, nothing else | Confirmed: 14 → `error`, 999999 → `ok` and file replaced (steps 2, 3) |

**Not exercised dynamically** (static evidence only): the vendor HTTP server and its session check
(`RequestProcessor`/`Access`, the request was injected at the handler boundary with a dummy cookie), the missing
administrator check, the `AutoKillFiles` restart by the device supervisor, and the real device's uid/file layout.

## Impact

An authenticated but unprivileged web user (any 5-digit PIN) can write arbitrary files with the privileges of the HSYCO
process — which runs as root — and replace the application firmware. Overwriting `wsmeasure.jar` (or `hsyco.jar`,
`/etc/init.d/*`, cron/start-up files) gives persistent code execution on the energy manager: full confidentiality,
integrity and availability loss for the device and the building data (consumption database, credentials, mail/Telegram
settings) it holds. Primary CVSS `8.8` (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`) models any PIN-level web session (`PR:L`).
Where `HTTPServerLowSecurityEnabled` is switched on (device-side default unknown), the same endpoint is
reachable without credentials from trusted networks (`9.8` `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).

## Suggested Remediation

1. In `unzip()`, resolve each target with `new File(basepath, entry.getName()).getCanonicalFile()` and reject it unless its
   path starts with the canonical plugin directory followed by the separator (plus reject absolute names and `..` segments).
2. Verify firmware and plugin packages before writing: a vendor signature over the whole archive checked against a public
   key stored outside the writable path (not the `checkpoint` field, not anything inside the upload).
3. Require the administrator role for `/x/raw?upload` (call `userAdministratorCheck()` in `httpRawEvent()`) and write
   uploads to a staging file, validating before the atomic replace; disable `HTTPServerLowSecurityEnabled` by default.

## Verification notes

Re-verified against the real archive (Python `zipfile`, `javap -p -c -l`): 20,843 entries, all listed paths, offsets and
strings cited above. Deviations from `analysis_batch_15/runs/B15-04/report.md`: (1) the handler is
`plugins.wsmeasure.user.httpRawEvent()` of the plugin class, not `com.hsyco.user.httpRawEvent` (`com/hsyco/user.class`
only holds eight helper methods); the cited offsets 295–303/381–389 are correct. (2) The signature is
`static int upload(String path, byte[] post)` — the first argument is the path string `"."`, not a `File`.
(3) `CHECKPOINT` is initialised to 1 in `<clinit>` and read from `wsmeasure.manifest` lazily in `getUserVersion()`
(offsets 59–69), not in `<clinit>` offsets 60–69. (4) `userAdministratorCheck()` has 11 call sites in the class (listed
above); `commandGmaint` is **not** among them — the conclusion that the upload path has no role check is unchanged.
(5) `plugins/wsmeasure/user.class` is class-file version 49.0 (Java 5); only `com/hsyco/*` is version 52. The Zip-Slip,
the checkpoint-only validation and the checkpoint bypass through the zip branch were additionally confirmed by
executing the vendor code (previous section). The original finding of "NO_VERIFY" (no signature verification on the
update path) is confirmed.

## References

- Firmware URL: https://www.bticino.com/sites/default/files/2026-03/Energy_Manager_Web_Server_PM1WS10_32_255_4_0_1.zip
- Firmware ID: B15-04
- Upgrade page in the firmware: `www/big/index.hsm:1613-1619`, `www/btskin/wsupload.hsc:3` (`action="/x/raw?upload"`), `www/big/text_en.txt:218-219`
- CWE-23 Relative Path Traversal; CWE-494 Download of Code Without Integrity Check; CWE-862 Missing Authorization
- Emulation logs: `emulation_evidence/` (whole application), `poc/emu/run_console.log` (handler-level PoC)
