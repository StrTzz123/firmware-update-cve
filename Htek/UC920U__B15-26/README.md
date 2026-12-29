# Htek UC920U — Firmware update packages are accepted with only a key-less checksum and MD5 (no signature), so forged firmware is installed

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (8.8 with `PR:H` if the web upload turns out to require admin credentials) |
| Affected firmware | fw920U_2.42.6.7.123_20260306.zip (`920U/fw920U.rom`, version 2.42.6.7.123) |
| SHA-256 | e873077c388819d6bb97fbca1cf235e530fc3ac8455ccc8488074fb497cf49f5 (ZIP); 9d1bd22667cae8cb55998029cf3469f4786695d0642704045190342c2945c9ad (fw920U.rom) |
| Vendor | Htek |
| Firmware ID | B15-26 |
| Report date | 2026-12-29 |

## Summary

`usr/bin/voip`, the application that performs the firmware update of the Htek UC920U phone (fw920U 2.42.6.7.123), accepts an update package after checking only three values that the package carries about itself: an encoded length, a 16-bit additive checksum that must sum to zero, and a plain MD5 stored next to it in the header. Nothing is signed and no key is involved anywhere in the chain, so anyone who can modify the package can also recompute all three values. An attacker who can reach the update entry points — the web upload handler, which contains no session check in this binary, or the provisioning channels (DHCP option 66, PnP, the compiled-in plain-HTTP default server `http://192.168.0.254:80/newfm`, TR-069) — can therefore install self-made firmware. Running the firmware's own gate under `qemu-arm` accepted a container in which a program of the resource overlay had been replaced, and rejected the same modification as soon as the recomputed header fields were left stale.

## Vulnerability Details

### Package format (`fw920U.rom`, 38,769,436 bytes)

The ROM is a vendor `efile_list` container. All fields below were confirmed against the real file and against the code that reads them.

| Offset | Content |
|---|---|
| 0x000 | big-endian `file_len / 2` (`01 27 c9 8e` = 0x0127c98e). The device loads it as a little-endian word `w` and requires `((((w ^ ror(w,16)) >> 8) & ~0xff00) ^ ror(w,8)) << 1 == file size` |
| 0x004 | 16-bit field that makes the big-endian u16 sum of the whole file zero |
| 0x010 | image name `fw920U.rom` |
| 0x020 | index, 30-byte entries: big-endian `offset/2`, `stored length/2`, 22-byte name |
| 0x3e0 | version string `2.42.6.7.123` (input of the anti-downgrade comparison) |
| 0x3f0 | MD5 of the whole file |

The MD5 is computed over the file with two substitutions: bytes `0x04..0x07` are replaced by `f5cabcbc` and bytes `0x3f0..0x3ff` by the constant `b2cecafd09cac7b7f1ccf9caac09b7e2` from `voip+0x715928`. For the vendor file this gives `6e1a063fcf331780c8cef58e2248bb93`, the value stored at 0x3f0. The members are `file_list`, `factory.bin`, `meta.xml`, `RES_COM.zip`, `RES_OEM921/923/924/926.zip` (7z archives) and `rootfs_dspg.bin`. `rootfs_dspg.bin` has a 0x200-byte header of the same kind with its MD5 at 0x1f0 (verified: `f74573b835d579428e1c58602a9e6563`); the other members carry no protection of their own.

### The gate: `UpgradeImpl_CheckRomFile` (`voip+0x18de64`, `Upgrade.c`)

The function that applies a firmware image (`Start apply firmware!!!`) logs `Start check rom file!!!` (`voip+0x196004`) and calls the gate at `voip+0x196014`; a non-zero return leads to `Firmware check failed!!!` (`voip+0x197854`). The gate has one more caller, for expansion-module ROMs (`voip+0x18ee0c`). It does the following and nothing more:

1. Read the first 0x400 bytes and apply the length formula above (`Upgrade.c:3415`: `file %s length should be %d real is %d !`).
2. Call `hl_common_file_check(path, 1)` (`voip+0x4a8bd8`), which
   * runs `hl_common_file_calcAddValue` (`voip+0x4a8a00`): sum of all big-endian half-words of the file, truncated to 16 bits, must be 0 (`R_CHECK.c:935`: `File 0x%lx AddSum err`), and
   * hashes the file with MD5 (`MD5Init/MD5Update/MD5Final`, exported at `voip+0xd8d5c/0xd8dac/0xd8e68`) after the two substitutions, and compares the result with the 16 bytes at 0x3f0 (`R_CHECK.c:979..993`: `File Digest check Fail! Old MD5 Digest is ...` / `File Digest check OK`).

![image](image/1.png)

![image](image/2.png)

The check is an integrity check against accidental corruption, not an authenticity check: every input (length word, checksum, digest) is written by the producer of the package and no secret, public key or trust anchor takes part. The dynamic symbol table of `voip` (880 functions) contains no `RSA_*`, `ECDSA_*`, `EVP_DigestVerify*` or `d2i_PUBKEY*`; the `X509_*`/`SSL_*` imports belong to the TLS peers (`sips_SSL_verifyCert`, `ContactLDAPSource_SSL_verifyCert`, `URLClient_SSL_verifyCert`). The remaining protections are of the same kind: the anti-downgrade comparison uses the version string that the package declares about itself and is skipped when the reference head file is missing (`UpgradeUtils compareHead no head file %s`, `skip compare RomFile head!`), and the "encrypted" variant of the MutiRom header (`voip+0x1994f8`) is the first 0x400 bytes XOR-ed with the fixed constant `0x9f9f9f9f` (literal at `voip+0x1995dc`).

### Entry points and what follows (static)

| Entry | Evidence in the firmware (strings unless stated otherwise) |
|---|---|
| Web upload | `etc_ro/web/upgrade.htm:325` `<form … method=POST action="/upgrade_upload">`, file input `Upgrade` (line 336); URI registered in the embedded CivetWeb table (`voip+0x2e768`) with handler `voip+0x314a8` (`request_post.c`), which stores the file in `/tmp/rom/%s` and queues the upgrade. The session check `voip+0x4928c` has four call sites (0x3364c, 0x33884, 0x36910, 0x36974), none of them in the upload code |
| Auto-provisioning | `udhcpc -i %s -Otimezone -Ontpsrv -Otftp -Ohl_use_128 -Ohl_use_150 &`, `Use dhcp option to provision! server:[%s]`, `Use pnp to provision! server:[%s]`, `Upgrade Find Zero Touch Enable!!!`, scheme list `TFTP,HTTP,FTP,HTTPS`, default `http://192.168.0.254:80/newfm`, `Start download Firmware At URL: %s` |
| TR-069 | `tr069_downloadFirmwareUpgradeCB` |

After the gate the container is unpacked (`Start unpack Rom!!!`), the sub-files are moved to their places (`/hlfs/rom/%s`), images with a 0x200-byte header such as `rootfs_dspg.bin` go through the same key-less scheme in its 0x200 variant (`hl_common_file_check(path, 0)`, call sites `voip+0x1a0960` and `voip+0x36e940`), the root file system is written through `UBI_IOCVOLUP` to `/dev/ubi2_0`, read back and compared with MD5, and activated with `fw_setenv rootfs_update …` plus a reboot. The read-back MD5 shows that flash holds what was in the package; it says nothing about who made the package.

## Proof of Concept

All scripts are in `poc/`; the raw outputs are in `poc/emu/evidence/`. Run on the server, read-only for the vendor ZIP:

```sh
python3 -I poc/emu/extract.py fw920U_2.42.6.7.123_20260306.zip _work      # ZIP -> fw/920U/fw920U.rom, parts/, root.ubifs
~/.conda/envs/iotverify/bin/ubireader_extract_files -o _work/rootfs _work/root.ubifs
bash poc/build_poc.sh _work                   # builds the PoC containers from _work:
#  tampered.rom         one payload byte flipped, vendor header kept
#  tampered_sumfix.rom  same byte, only the 16-bit sum rebalanced
#  forged.rom           RES_COM.zip rebuilt with overlay/wpa_supplicant replaced by a 1,792-byte
#                       ARM bind shell (poc/backdoor_bindshell.c); container rebuilt, length word,
#                       checksum and MD5 recomputed with poc/emu/romtool.py - no secret needed (size and hash of
#                       forged.rom vary slightly from build to build: 7z stores a timestamp)
python3 -I poc/emu/make_harness.py _work/rootfs _work/l2                   # entry-patch copy of usr/bin/voip
poc/emu/run_matrix.sh _work/rootfs _work/l2/voip_harness _work/fw/920U/fw920U.rom _work/poc
```

Delivery on a real device (not executed; no device was touched): `curl -F "Upgrade=@forged.rom" http://<phone>/upgrade_upload`, or serve `forged.rom` as the provisioning firmware. `RES_COM.zip` carries the `overlay` item of the resource archive (`overlay/wpa_supplicant`, `overlay/tcpdump`, `overlay/openvpn`; `manifest.xml`: `<item path="overlay" type="overlay"/>`), which the vendor file manager unpacks at boot (`HPR FileManager try extract com res path:/hlfs/rom/RES_COM.zip`).

## Emulation Verification

**Level 1 — full-system QEMU (recorded earlier in `emulation_evidence/`, not repeated).** `emu_boot_probe.py` returns `NoWebDaemon` for this root file system. Booted manually on `qemu-system-arm -M virt -cpu cortex-a15` with the Debian `vmlinuz-6.1.0-50-armmp` kernel, the vendor user space reaches runlevel 5, but `/usr/bin/voip` (which embeds the HTTP server) crash-loops on the missing DSPG hardware (`No voip Timeout`, `SERVER::This is 1 times restart voip...`); only `telnetd :23` ever listens and `GET /` on the forwarded port is reset. The HTTP entry point could therefore not be exercised in a full system.

![image](image/5_emulation.png)

**Level 2 — qemu-user, the firmware's own gate (this report).** A copy of `usr/bin/voip` was built whose ELF entry point jumps to a stub that calls the unmodified `UpgradeImpl_CheckRomFile(argv[1], head)`; the only other edit redirects the vendor log sink to `write(2)` so that the vendor's messages become visible (`poc/emu/evidence/harness_diff.txt` lists all 226 changed bytes; the gate, `hl_common_file_check`, the additive-sum and MD5 code are asserted byte-identical). Command per container: `bwrap --unshare-net --ro-bind / / --tmpfs /mnt … qemu-arm -L <rootfs> voip_harness /mnt/rom.bin` (`poc/emu/run_gate.sh`; the ROM is staged on a tmpfs because the firmware's 32-bit `stat()` fails with `EOVERFLOW` (errno 75) on the CephFS home directory, so the gate sees a length of −1 there — `poc/emu/evidence/l2_cephfs_stat.txt`).

| Container | Vendor log (verbatim) | `UpgradeImpl_CheckRomFile` | Verdict |
|---|---|---|---|
| `fw920U.rom` (vendor) | `I/R_CHECK: (993) File  Digest check OK` | `0x00000000` | accepted |
| `tampered.rom` (1 byte flipped) | `E/R_CHECK: (935) File 0x0 AddSum err`, `E/UPGRADE: (3422) [Upgrade.c] ROM file Check Fail!` | `0xfffffffe` | rejected |
| `tampered_sumfix.rom` (sum fixed, MD5 stale) | `E/R_CHECK: (979) File Digest check Fail! Old MD5 Digest is 6e 1a 06 3f …` / `New Digest is a8 ab fa 19 …` | `0xfffffffe` | rejected |
| `forged.rom` (about 41.2 MB; overlay binary replaced, header recomputed) | `I/R_CHECK: (993) File  Digest check OK` | `0x00000000` | **accepted** |

![image](image/3_emulation.png)

![image](image/4_emulation.png)

The first three rows show that the integrity check exists and works; the fourth shows that it does not bind the package to the vendor: the new digest the device computed for the modified file (`a8abfa19…`) is exactly what the public algorithm yields, and the fully rebuilt container passes. The replaced overlay program was also executed under `qemu-arm` in a private network namespace and handed out its shell (`poc/emu/run_backdoor.sh`).

**Static versus dynamic**

| Claim | Static | Dynamic |
|---|---|---|
| Gate = length formula + additive sum + MD5, no signature | confirmed (disassembly, symbol table, format reproduced on the real file) | confirmed (vendor log lines, four containers) |
| Forged package is accepted without any secret | confirmed | confirmed |
| `/upgrade_upload` needs no session | handler code contains no session-check call | **not verified** (web server does not start in emulation) |
| Unpack, overlay application, flash write, activation | strings and call graph only | **not verified** (no UBI/NAND device in the emulated machine) |
| State of auto-provisioning on a factory-fresh phone | not determined | not verified |

## Impact

An attacker on the phone's network segment — without credentials if the upload handler is reachable, or by controlling the provisioning channel (rogue DHCP server, ARP spoofing towards `192.168.0.254`, compromised TR-069 ACS) — installs persistent firmware of their own choosing: programs of the root file system overlay, provisioning data, or a complete root file system. The implant runs as root, survives reboots and factory resets that keep the firmware, and can read SIP credentials and call data, tap calls, or pivot into the voice network. The same lack of authentication also makes downgrade to any older release possible.

## Suggested Remediation

1. Sign every update package (for example Ed25519 or RSA-PSS over the complete container, digest-and-sign) with a vendor key that is not present in the firmware, and verify the signature in the updater before anything is unpacked and again in the bootloader before the new root file system is booted.
2. Replace the key-less additive sum and MD5 by an HMAC or by including them in the signed data; keep the post-write read-back comparison.
3. Require the administrator session for `/upgrade_upload` and the other upgrade endpoints, and fetch provisioning data and firmware over HTTPS with certificate validation instead of the plain-HTTP default server.

## Verification notes

Re-verified on the real firmware: ZIP and ROM SHA-256; the container layout and all three header values (length word decodes to the real size, u16 sum is 0, MD5 matches); `rootfs_dspg.bin` header (same scheme, MD5 at 0x1f0 matches); `usr/bin/voip` (7,884,572 bytes, SHA-256 `142f54e4587972c252260ae99b68afec326f95d35d492d5e285b52a5107f4c10`, md5 `7417792419bf7408031c3d844d54b1dd`); disassembly of the gate, the checksum, the MD5 code and the XOR path; the entry-point strings; `upgrade.htm:325/336`; the handler table and the call sites of the session check.

Corrections to the batch analysis (`analysis_batch_15/runs/B15-26/report.md`):

1. **The 16 bytes at 0x3f0 are verified.** The report calls their purpose unknown and finds no code that checks them, and describes the third step of the gate as an `fopen` check. In fact `UpgradeImpl_CheckRomFile` calls `hl_common_file_check(path, 1)`, which enforces a 16-bit additive checksum and this MD5. The conclusion (no signature, no key) is unchanged, but a modified image is not accepted with its original header: checksum and MD5 have to be recomputed, which `poc/emu/romtool.py` does without any secret. The same gate exists in the identical `usr/bin/voip` of UC926S (B14-01), whose report describes it as performing no digest check.
2. **Function signature and return value.** The gate takes `(path, head buffer)` and returns 0 or −2 (`0xfffffffe`), not −3; −3 is returned by the MutiRom head comparison (`voip+0x19918c`).
3. **Length and header read.** The size comes from `stat()` (`voip+0x4873c4`), not `ftell`; the header is read through the helper `voip+0x48ac20` (`fopen "rb"`, `fseek`, `fread`). The "formula" decodes a big-endian `length/2` field.
4. **Index layout.** Entries are two big-endian u32 (`offset/2`, `length/2`) plus a 22-byte name (30 bytes), not `u16 + u32 + 24-byte name`.
5. **XOR constant.** It is loaded by the instruction at `voip+0x199578` from the literal at `voip+0x1995dc`, and it belongs to the MutiRom header comparison, not to the main gate.

Not verified: the behaviour of `/upgrade_upload` without a session (static only), the runtime state of auto-provisioning, the TLS validation of HTTPS/TR-069 downloads, the application of the `overlay` item after unpacking, and the bootloader (not part of the sample).

## References

- Firmware URL: https://fm.htek.com/rs/fw/elpis/htek/fw920U_2.42.6.7.123_20260306.zip
- Firmware ID: B15-26
- Batch analysis: `analysis_batch_15/runs/B15-26/report.md`, `verdict.json`
- Related report for the identical application binary: `cve_reports/Htek/UC926S__B14-01/README.md`
- CWE-494, CWE-347, CWE-345
