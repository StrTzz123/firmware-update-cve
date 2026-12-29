# Htek UC923U — Unauthenticated firmware-upgrade control endpoints and keyless MD5-only firmware integrity check

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:N/I:H/A:H` (verified unauthenticated upgrade-control endpoints; `8.8` with `C:H` if end-to-end unsigned ROM upload and MTD flash activation are completed, or `9.1`/`9.8` with `AV:N`) |
| Affected firmware | fw923_2.42.6.7.123_20260306.zip → `923/fw923.rom` (version 2.42.6.7.123) |
| SHA-256 | 4cae94fcbeb510e5786db27a2a26884001d197bd2756cd151db12bbbe4c9fcbe (zip) |
| Vendor | Htek |
| Product | UC923U SIP phone |
| Firmware ID | B14-02 |
| Report date | 2026-12-28 |

## CVE Submission Summary

Htek UC923U SIP phones running firmware 2.42.6.7.123 expose seven firmware-upgrade and test-control endpoints on their embedded HTTP server without authentication and rely solely on a keyless, self-embedded MD5 digest to verify firmware integrity. Both weaknesses were confirmed against the vendor binary and in full-system emulation, allowing an adjacent-network attacker without credentials to disable upgrade safeguards and trigger upgrade routines.

- **Affected Product & Firmware:** Htek UC923U SIP phone, firmware `2.42.6.7.123` (`fw923_2.42.6.7.123_20260306.zip` → `923/fw923.rom`).
- **Vulnerability Type & CWE:** CWE-306 (Missing Authentication for Critical Function); CWE-494 (Download of Code Without Integrity Check).
- **Vulnerable Component / Function:** `/bin/voip` HTTP handlers registered by `server_main` (`0x473cc8`) and firmware integrity check `hl_common_file_check` (`0x949758`).
- **Attack Vector & Preconditions:** Adjacent network access (`AV:A`) to TCP port 80 with no privileges or user interaction; modified images pass the MD5 check once the attacker recomputes the embedded digest.
- **Confirmed Impact:** Unauthenticated disabling of the ROM version gate (`0xC87034`), unlocking of boot-partition writes (`0xCD3A39`), and triggering of boot/OEM upgrade routines (CVSS 3.1: 8.1, `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:N/I:H/A:H`).

## Summary

The firmware of the Htek UC923U SIP phone (2.42.6.7.123) exposes seven firmware-upgrade and test endpoints on its embedded web server without any authentication. One unauthenticated `GET /skip_rom_check` disables the ROM version-comparison gate (`0xC87034`), `GET /allow_to_upgrade_boot` unlocks boot-partition writes (`0xCD3A39`), and `/upgrade_boot` and `/upgrade_oem_file` trigger upgrade routines. Firmware images are never signed: the only integrity check is an unkeyed MD5 whose digest is stored inside the image's own header, so any modified image is accepted once the attacker recomputes that digest. Dynamic verification in full-system emulation confirmed the unauthenticated endpoint responses and both in-memory flag changes.

## Vulnerability Details

### 1. Unauthenticated upgrade-control endpoints (CWE-306)

Everything is implemented in `/bin/voip` (MIPS32r2 little-endian, uClibc 0.9.33.2, 9,081,636 bytes, SHA-256 `048071c0bfd6958bb66284a07d85af7315fc7f4d3c8cbc915617ff5fdeb160c1`), which embeds the web server. `server_main` (0x473cc8) registers the handlers unconditionally at 0x474100–0x4741d0 with `mg_set_request_handler(ctx, url, handler, 0)`.

| URL | Handler | Effect |
|---|---|---|
| `/Abyss` | `AbyssHandler` 0x47d450 | test interface (answered `AutoTest Fail!!!` in emulation) |
| `/skip_rom_check` | `SkipRomCheckHandler` 0x47db90 | `UpgradeUtils_disableCheckRomVersion()` → clears `.data` 0xC87034 |
| `/enable_abyss_autotest` | `EnAbyssAutotestHandler` 0x47dbd0 | `Abyss_autotestflag_enable()` |
| `/allow_to_upgrade_boot` | `AllowUpgradeBootHandler` 0x47dc10 | `UpgradeUtils_allowToUpgradeBoot()` → sets `.bss` 0xCD3A39 = 1 |
| `/enable_autotest_api` | `EnableAutotestHandler` 0x47dc50 | `AutoTestUtils_EnableAutoTestAPI()` |
| `/upgrade_oem_file` | `UpgradeOemFileHandler` 0x47dc90 | `UpgradeService_requestUpgradeOEMFile()` |
| `/upgrade_boot` | `UpgradeBootHandler` 0x47dcd0 | `UpgradeService_requestUpgradeBoot()` |

![image](image/2.png)

Each handler is a 64-byte stub: call the function, `SendOKWithInfo(conn, 5, 0)`, `return 1`. None of them calls an authentication routine, while the normal UI pages answer `401` with a Digest challenge. `UpgradeUtils_disableCheckRomVersion` (0x5ba7e4) is three instructions — `lui $2, 0xc8; sb $zero, 0x7034($2)` (`$2 = 0x00c80000`, addressing `0x00C87034`) — and clears the flag at 0xC87034, which is initialised to 1 and is the switch read by `UpgradeUtils_CanUpgradeWithRomVer` (0x5ba7f0), the ROM-version comparison that otherwise rejects an upgrade. `UpgradeUtils_allowToUpgradeBoot` (0x5baefc) sets the byte at 0xCD3A39 to 1.

![image](image/3.png)

### 2. Firmware images are authenticated only by a keyless, self-embedded MD5 (CWE-494)

`hl_common_file_check(file, mode)` (0x949758) is the only integrity check applied to an image before it is written to flash:

1. read the 1 KiB ROM header (0x200 bytes for boot images) and require `header[0..3]` (big-endian) × 2 == file length;
2. copy the 16-byte digest from `header+0x3F0` (mode 1) or `header+0x1F0` (mode 0);
3. overwrite `header[4..7]` with the constant `bc bc ca f5` (`.data` 0xCA37C0) and the digest field with the constant `b2cecafd09cac7b7f1ccf9caac09b7e2` (`.data` 0xCA37C4);
4. `MD5Init` / `MD5Update` / `MD5Final` (0x5188c4 / 0x518938 / 0x518a50) over the whole file in 1 KiB blocks;
5. `memcmp(stored, computed, 16)` at 0x949b44 — 0 accepts the image, −1 logs `Firmware check failed!!!`.

![image](image/1.png)

There is no key, signature or HMAC: the two "patch" values are fixed constants in the binary, and the expected digest travels inside the file being checked. The same binary also contains URL-based upgrade entry points (`UpgradeService_requestUpgradeFirmwareFromURL` 0x5d113c, `Tr069upgrade_rom_file` 0x5d3494) that retrieve firmware over plain HTTP/TFTP/FTP download paths.

## Proof of Concept

### Forging the integrity check (static, on the stock image)

`poc/forge_rom_md5.py` re-implements steps 2–5 above and applies them to `fw923.rom` (read-only):

```
python3 poc/forge_rom_md5.py 923/fw923.rom
```

![image](image/4.png)

The stock image passes; the same image with 16 payload bytes changed fails; the tampered image with its header digest recomputed by the attacker passes again. Only 32 bytes differ from the vendor image.

### Unauthenticated requests

No credentials are sent; the responses below were captured on the emulated device (see Emulation Verification):

```
curl -i http://<phone>/skip_rom_check          # 200 OK  "Operation is successful!!!"  -> version gate disabled
curl -i http://<phone>/allow_to_upgrade_boot   # 200 OK  "Operation is successful!!!"  -> boot write unlocked
curl -i http://<phone>/upgrade_boot            # 200 OK  "Operating, Please Wait.."
curl -i http://<phone>/upgrade_oem_file        # 200 OK  "Operating, Please Wait.."
curl -i http://<phone>/                        # 401 Unauthorized  (Digest challenge)
```

## Impact

An attacker with network access to the phone's web UI (adjacent network; the server listens on all interfaces, port 80) can, without any credential:

- disable the ROM version-comparison gate (`0xC87034`, confirmed dynamically);
- unlock boot-partition upgrade permission (`0xCD3A39 = 1`, confirmed dynamically), enable factory/Abyss autotest flags, and trigger `/upgrade_boot` or `/upgrade_oem_file` without authentication (`I:H/A:H`);
- combined with the verified keyless self-embedded MD5 check (`hl_common_file_check`, reproduced in `poc/forge_rom_md5.py`), deliver a tampered ROM image with a recomputed digest via an upgrade path (e.g. URL provisioning or `POST /upgrade_upload`) to flash unsigned firmware for persistent root compromise (`C:H`).

The primary CVSS vector (`8.1`, `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:N/I:H/A:H`) conservatively scores the dynamically confirmed unauthenticated upgrade-control and state-tampering surface (`8.8` with `C:H` for the full unsigned flash chain).

## Suggested Remediation

1. Put every upgrade/debug handler (`/skip_rom_check`, `/allow_to_upgrade_boot`, `/upgrade_boot`, `/upgrade_oem_file`, `/Abyss`, `/enable_autotest_api`, `/enable_abyss_autotest`) behind the same authenticated session as the rest of the UI, or remove them from production builds.
2. Replace `hl_common_file_check` with signature verification (e.g. Ed25519 or RSA-2048) over the whole image using a public key in read-only flash, enforced before any MTD write and again at boot, with an anti-rollback counter.
3. Serve provisioning and TR-069 firmware downloads over TLS with certificate validation.

## Emulation Verification

- **Level**: full-system QEMU (`qemu-system-mipsel -M malta -cpu 24Kf -m 256`, kernel `vmlinux-4.19.0-21-4kc-malta`) driven by the IotAgentQemu `MicroVmSubstrate` harness (`poc/emu_daemon.py`); the vendor rootfs (SquashFS at 0x20FE79 of `fw923.rom`) is mounted read-only, guest `192.168.0.1`, host forward `127.0.0.1:54409 → 192.168.0.1:80`.
- **Command (guest)**: `LD_PRELOAD=/lib/libpcmstub.so /bin/voip > /var/voip_final.log 2>&1 &` — `/bin/voip` is the unmodified vendor binary.
- **Setup and runtime shim** (see `poc/emulation_steps.md` for rootfs staging): `poc/pcm_stub.c` is a freestanding MIPS `LD_PRELOAD` shim (raw syscalls, no libc) that (1) redirects `open("/dev/pcm0")` to `/dev/null` and answers AIC31xx codec ioctls for the PCM/audio-codec interface, (2) redirects `open("/dev/ttyS0"|"/dev/ttyS1"|"/dev/console")` to `/dev/null` so the daemon does not reconfigure the guest serial console, and (3) installs a `SIGSEGV` handler that logs register state and invokes raw `exit()` on hardware-dependent peripheral threads (keeping 59 threads, including the embedded web server, alive) plus a `SIGURG` flag-dump hook. No HTTP handler or authentication check is modified. `poc/rdmem.c` is a 3 KB static helper that reads `/proc/<pid>/mem`.
- **Observed** (captured runtime output, all requests sent without credentials):

![image](image/5_emulation.png)

  - `GET /skip_rom_check` → `200 OK "Operation is successful!!!"`; the flag at 0xC87034 read from the running process changes from `0x01000000` (1) to `0x00000000` (0).
  - `GET /allow_to_upgrade_boot` → `200 OK`; the flag at 0xCD3A39 changes from `0x00` to `0x01`.
  - `GET /upgrade_boot` and `GET /upgrade_oem_file` → `200 OK "Operating, Please Wait.."`; `GET /enable_autotest_api` and `GET /enable_abyss_autotest` → `200 OK`.
  - `GET /` → `401 Unauthorized` with a Digest challenge: the normal UI is protected and the debug endpoints are not.
  - `GET /upgrade_upload` (no file) → `200 OK` with the "reboot denied when talking" page: the request reaches `UpgradeRomHandler` without an authentication challenge.
  - In addition to the four primary upgrade endpoints, the registration block's `/Abyss`, `/enable_abyss_autotest`, and `/enable_autotest_api` stubs were also confirmed unauthenticated and answered `200 OK` in emulation. Static re-verification against the stock ROM confirmed header size field, version `2.42.6.7.123`, digest `dea76917383a1ce1fc571de5e33bae56`, and the exact MD5 patch constants at 0xCA37C0/0xCA37C4.

## References

- Firmware URL: https://fm.htek.com/rs/fw/elpis/htek/fw923_2.42.6.7.123_20260306.zip
- Firmware ID: B14-02
- CWE-306: https://cwe.mitre.org/data/definitions/306.html
- CWE-494: https://cwe.mitre.org/data/definitions/494.html
