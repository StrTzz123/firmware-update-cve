# Conceptronic C8XVR (Hikvision OEM) — `digicap.dav` firmware container and boot activation lack asymmetric signature verification (fixed-key obfuscation and unkeyed checksums; encrypted web receiver unaudited)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (secondary: CWE-321 Hard-coded Cryptographic Key, CWE-798 Hard-coded Credentials) |
| CVSS 3.1 | 6.6 `CVSS:3.1/AV:N/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `C8XVR_V3.4.88_20180801.zip` → `digicap.dav`, V3.4.88 (2018-08-01) |
| SHA-256 | ZIP `10e6651190e56ee5a5987abefbd8f7d0c601916e1b94dbecc6107bbf2dce8bba`; inner `digicap.dav` `e8a044fc3234dd3d7aaabcd26ce3b15c9e033054b04d4e67dc8b4d52a150bfc6` (29,570,048 B) |
| Vendor | Conceptronic (rebadged Hikvision NVR, Hi3521A; kernels Linux 3.10.0 and 3.0.8, 2017-11) |
| Firmware ID | B10-09 |
| Report date | 2026-12-29 |

## Summary
Firmware for the Conceptronic C8XVR is a Hikvision `digicap.dav` container that carries no cryptographic signature, public key or
certificate: its outer layout uses two 108-byte obfuscated headers, fixed-key XOR metadata (`86 d5 28 92 76 c2 77 c6`) guarded by
an unkeyed 16-bit byte sum, two CramFS images (unkeyed CramFS CRC-32), and symmetric payload encryption via the kernel
`/dev/hikded` engine. At boot, the kernel-embedded initramfs (`S90start_cramfs`) mounts the flash CramFS, runs `/bin/ded -d` on
`start.sh` (without even checking `ded`'s exit code in the `cramfs` script; `yaffs2`/`ubifs` scripts check `$?` only), and invokes
`/home/start.sh&` as root without any signature or hash verification. However, the device-side web/upgrade receivers
(`sys_app.tar.lzma`, `webs.tar.lzma`) are encrypted under `/dev/hikded` and could not be unpacked or audited (`partially_confirmed`),
so whether the web upload handler enforces additional acceptance checks before flashing `digicap.dav` remains unverified.

## Vulnerability Details

### 1. The package contains no signature — every byte is accounted for
`poc/unpack.py` / `poc/davtool.py info` carve the vendor file (offsets in `digicap.dav`):

| Range | Size | Content |
|---|---|---|
| `0x0000000..0x000006c` | 108 | header, obfuscated with an unknown scheme |
| `0x000006c..0x0e4d06c` | 14,995,456 | CramFS #1 (8 files: `uImage`, `start.sh`, `sys_app.tar.lzma`, `webs.tar.lzma`, `gui_res.tar.lzma`, `new_10.bin`, `WebComponents.exe`, `player.zip`) |
| `0x0e4d06c..0x0e4d26c` | 512 | descriptor (404 B) + second 108-byte header (99 of 108 bytes equal to the first) |
| `0x0e4d26c..0x1c3326c` | 14,573,568 | CramFS #2 (same 8 file names, older kernel) |
| `0x1c3326c..0x1c33400` | 404 | descriptor (tail) |

There is no certificate, public key or signature-sized block. A descriptor is `name[32] = "new_20.bin"`, `u32 offset`, `u32 length = 360`
and a `u32` checksum that is simply the **16-bit byte sum of the following 360 bytes**, all in clear text. Those 360 bytes (and the
744-byte `new_10.bin` in each CramFS) are XORed with the fixed key `86 d5 28 92 76 c2 77 c6`, which `davtool.py` recovers from the file
itself (the most frequent aligned 8-byte word = key over zero plaintext). Decoded, they are sparse tables of 8/16-byte values whose
meaning is implemented only in the encrypted application layer.

![image](image/3.png)

### 2. Activation at boot: decrypt and execute, nothing else
The real root file system is a CPIO initramfs embedded in each kernel (`Image[5277236..8842004]` of kernel #1, 173 entries).
`etc/rcS.d/S90start_cramfs` mounts the flash partition and immediately decrypts and executes `start.sh`; no hash, version or
signature is checked anywhere between "it is on flash" and "it runs as root".

![image](image/1.png)

For yaffs2/ubifs products the same initramfs (`S90start_yaffs2:28-67`, `S90start_ubifs:44-83`) treats the exit status of
`/bin/ded -d` — i.e. "the symmetric engine could decrypt the file" — as the only acceptance test; a failure just reboots into the
backup partition (`/dav0`, `/dav1`), and a successful decryption ends in `/home/start.sh&`.

![image](image/2.png)

### 3. The only cryptographic facility on the device is symmetric
`/bin/ded` (3,720-byte ARM EABI5 ELF in the initramfs) offers `-e encrypt` / `-d decrypt` only and is a thin `ioctl` wrapper for
`/dev/hikded`. The driver (`hik-bsp/misc/hik_ded.c`, strings at `Image+0x46185c`) calls itself *"Hik-vision digicap
encrypt/decrypt sub system"* and has a workkey interface (`hikded_ded_workkey`, `HIKDED_WORKKEY:user's space read/write access
faild`, `hkabi_decrypt_digicap`, `hkabi_set_workkey`). Its strings show that the workkey is exchanged with user space; the ioctl
direction and permission checks were not reverse-engineered. No code path in the kernel or initramfs verifies a public-key
signature (the only OpenSSL code found is statically linked into the unrelated "protected shell" `/bin/psh`).

### 4. Attacker model and preconditions
1. **Reach the upgrade function.** The web upload handler is inside the encrypted `sys_app.tar.lzma` / `webs.tar.lzma` and could not
   be audited; `PR:H` assumes the usual administrator login. The initramfs only shows that `digicap.dav` is the update unit
   (`S90start_yaffs2:53` *"Boot Partition is error. Please update digicap.dav."*).
2. **Produce a package that decrypts.** Building an executable payload requires the `hikded` cipher/workkey (and any check applied
   by the encrypted upgrade receiver). Kernel driver strings (`HIKDED_WORKKEY`, `hkabi_set_workkey`) show a user-space workkey
   interface exists, though its ioctl direction and access checks were not reverse-engineered; physical UART access gives an
   unauthenticated root shell (`etc/inittab:3` `::respawn:-/bin/sh`, plus hard-coded `root` MD5-crypt password **`12345`** in
   `etc/shadow:1`). Whether the workkey is per-device or model-wide could not be determined.
3. Metadata (descriptor name/offset/length, the XOR blobs) can be rewritten by anyone: no secret is involved (`tamper` below).

## Proof of Concept
All scripts are in `poc/` (stdlib Python; `7z` from `~/.conda/envs/iotverify/bin` for the CramFS step). `poc/reproduce.sh` runs
the whole chain from the report directory; nothing from the firmware is executed outside QEMU.

```sh
python3 -I poc/unpack.py   <C8XVR_V3.4.88_20180801.zip> _work      # ZIP → digicap.dav → CramFS → kernels → initramfs
python3 -I poc/davtool.py info   _work                            # layout, descriptors, XOR key recovered from the file
python3 -I poc/davtool.py tamper _work/digicap.dav _work/forged.dav
```

Real output of the tamper step on the vendor package (21 bytes changed, no secret needed):

```text
[1] descriptor A @0xe4d06c: field new_20.bin+0x148 (fixed-XOR part)
    decoded before : 0ad3014d394f3cad5c0d4f20c02a7f76
    decoded after  : deadbeef00112233445566778899aabb
    checksum field : 0xc22a -> 0xc37b  (plain 16-bit byte sum, recomputed with no key: True)
[2] descriptor A: clear name b'new_20.bin' -> b'new_99.bin'
[3] CramFS #2 payload: byte @0x154026c 8f -> 70 (superblock and all descriptors untouched)
[4] 21 bytes differ from the vendor package; the two 108-byte headers and CramFS #1 are unchanged
forged package: _work/forged.dav (29570048 bytes, sha256 9db848ea59a6a31c8e6709074bfd5dad4120cdb2ea0ebeb3aac630e5538f2e4a)
```

`forged.dav` differs from the vendor file in attacker-chosen metadata and payload bytes while keeping every integrity value of the
format consistent. A weaponised package additionally carries an attacker's `start.sh` / application archive encrypted with the
extracted workkey; on the next boot `S90start_*` decrypts it and runs it as root.

## Emulation Verification
Level: **full_system** (primary) + **user_mode** (secondary), architecture **armel** (ARMv7 LE, uClibc). Evidence:
`emulation_evidence/` (Codex, 2026-12-28) and `emulation_evidence/report_agent_20261229/` (this report).

* **Harness probe** — `emu_boot_probe.py --rootfs <rootfs 1|2> --probe "GET /"` returns `outcome: "NoWebDaemon"`, arch `armel`,
  libc `uClibc`: the initramfs has no web daemon; the application lives in the encrypted archives.
* **Vendor kernels** — both vendor `uImage`s and raw zImages produce **no serial bytes** on `qemu-system-arm -M vexpress-a15`
  (Hi3521A machine not modelled), so `/dev/hikded` cannot exist in emulation.
* **Full system, vendor initramfs #1** — booted with a Debian `vmlinuz-6.1.0-50-armmp` on `qemu-system-arm -M virt` (`poc/emu/run_vm.py`,
  26 s, QEMU terminated by the script). During normal boot `S90start_cramfs` exits early at lines 10–12 because `/proc/hkvs/ability`
  (`BOOTMODE=cramfs`) does not exist in QEMU, so `poc/emu/observe.sh` subsequently runs `BOOTMODE=cramfs /bin/sh -x
  /etc/rcS.d/S90start_cramfs` (with `/home/hik/start.sh` pre-staged in the lab initramfs by `run_vm.py`). Observed on the serial
  console (`image/4_emulation.png`): `id` → `uid=0(root)` with no login, `inittab:3: ::respawn:-/bin/sh`, and `S90start_cramfs`
  executing `mount -t cramfs` → `/bin/ded -d /home/hik/start.sh /home/start.sh` → `/home/start.sh&` with no signature check (`ded`
  exits 255 with `Open hikded fail. errno[2]` because the Hi3521A driver is absent). The Codex run additionally shows `GET /`
  answered by a TCP reset and no TCP/UDP listener.

![image](image/4_emulation.png)

* **User mode** — `qemu-arm -L <rootfs1> rootfs1/bin/ded --verify|-d|-e …`: the vendor tool prints its only three options
  (`-e encrypt`, `-d decrypt`, `-h help`) and `Open hikded fail. errno[2]`; there is no verify operation (`image/5_emulation.png`).

![image](image/5_emulation.png)

| Static claim | Observed in emulation | Result |
|---|---|---|
| Console gives root without authentication (`inittab:3`) | `id` → `uid=0(root)` on the serial console shell | confirmed |
| Activation = mount → `ded -d` → execute, no verification step | `sh -x S90start_cramfs` runs exactly those three commands | confirmed |
| `ded` only encrypts/decrypts via `/dev/hikded` | usage + `Open hikded fail. errno[2]`, exit 255 | confirmed |
| Application layer / web upgrade endpoint | not started (needs `/dev/hikded`, CramFS, Hi3521A devices) | not verified |
| A forged `digicap.dav` is flashed and run by the device | needs the vendor kernel and the `hikded` key | not verified |

## Impact
Because neither the `digicap.dav` container nor the kernel-initramfs boot activation chain (`S90start_*`) implements asymmetric
signature verification, any party holding the `hikded` symmetric cipher/workkey — provided the unaudited encrypted upgrade receiver
(`sys_app` / `webs`) enforces no extra cryptographic signature gate — could craft an update image whose `start.sh` runs as root on
reboot. Physical UART access to a unit grants an unauthenticated root shell (`inittab:3`; `root` password `12345`), though cross-unit
remote exploitation requires the `hikded` workkey to be model-wide rather than device-unique (undetermined). Base score `6.6`
(`CVSS:3.1/AV:N/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H`) assumes an administrator-authenticated web upgrade endpoint (`PR:H`) and reflects
the key-recovery and encrypted-receiver uncertainty via `AC:H` (conditional scores: `7.2` with `AC:L`, or `8.2` with `PR:N` + `AC:H`
if the unaudited upgrade endpoint were reachable without authentication).

## Suggested Remediation
1. Sign `digicap.dav` (e.g. RSA-3072 / ECDSA P-256 over the complete package) with an offline vendor key and verify the signature
   against a public key stored in the boot chain **before writing to flash and again in `S90start_*` before `start.sh` is executed**.
2. Replace the fixed XOR key and the 16-bit byte sum with a real MAC/AEAD under a device-protected key, or drop them; never store a
   global symmetric key in user-space-reachable ioctls (`HIKDED_WORKKEY`).
3. Remove `::respawn:-/bin/sh` from `inittab` (or put it behind `psh`), delete the hard-coded `12345` root password, and add
   anti-rollback (version monotonicity) to the A/B partition switch.

## Verification notes
Re-verified on 2026-12-29 against the firmware file (read-only) with an independent stdlib unpacker (`poc/unpack.py` reproduces the
kernel/initramfs offsets of the Codex run byte for byte), `strings`, `qemu-arm` and two `qemu-system-arm` sessions. Corrections to the
original analysis (`state/batch_10_reports/B10-09/report.md`):
1. Each CramFS holds **8** regular files (the report's 9 is 7z's entry count including the root directory).
2. The two 108-byte headers differ in **9 bytes** (`0x04-0x05`, `0x14`, `0x65-0x66`, `0x68-0x6b`), not in two fields.
3. Descriptor `offset` is relative to the latest 108-byte header: the tail value `0xde6098` is **not** an absolute file offset.
4. The descriptor checksum field is identified: **16-bit byte sum of the obfuscated body** (both descriptors reproduced).
5. Name/offset/length are stored in **clear**; only the 360-byte (`new_20.bin`) and 744-byte (`new_10.bin`) blobs are XORed. That these
   blobs are a "partition table" is **not confirmed** — their content is opaque; the 16-byte "check values" quoted by the report are
   simply their leading decoded fields.
6. "No RSA/signature strings in vmlinux" holds for kernel code only: `/bin/psh` in the initramfs statically links OpenSSL 1.0.1c
   (for the protected shell); it is not part of the activation chain.
7. New: the root hash is MD5-crypt of `12345`; initramfs #1 keeps the console as root (`#su guest` in `etc/profile:30`), #2 drops to
   `guest` (`etc/profile:20`).
8. Unchanged limitations: the application layer (upgrade handler, authentication, `hikded` algorithm and workkey) is inside archives
   that are not LZMA (`xz -t`: *File format not recognized*) and could not be decrypted, and the vendor kernel does not boot in QEMU,
   so acceptance of a forged package by a device was **not** demonstrated dynamically. The `workkey readable from user space` claim
   rests on driver strings, not on disassembly.

## References
- Firmware URL: http://download.conceptronic.net/firmware/C8XVR_V3.4.88_20180801.zip
- Firmware ID: B10-09 — original analysis: `state/batch_10_reports/B10-09/report.md` (verdict `NO_VERIFY`)
- Emulation evidence: `emulation_evidence/README_run.md` (2026-12-28), `emulation_evidence/report_agent_20261229/` (2026-12-29)
