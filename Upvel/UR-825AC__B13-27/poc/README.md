# PoC — Upvel UR-825AC 12.07.16, unsigned firmware update (B13-27)

Everything here runs offline on the analysis server against a copy of the firmware; nothing contacts a real device.

| File | Purpose |
|---|---|
| `rtkfw.py` | container parser/forger: `check` (exactly what `image_upgrade` tests), `forge`, `control`, `expect` |
| `build_evil_image.sh` | vendor image → extracted rootfs → attacker rootfs → `poc_evil.bin` (+ `poc_bad.bin`, `blank/`, `expected.json`) |
| `attacker_tree/` | the two planted changes: `poc_backdoor` (new `bin/poc_backdoor`) and `rcS` (vendor `etc/init.d/rcS` + 3 lines) |
| `emu/run_l1.sh` + `emu/poc.sh` + `emu/malta.py` | Level-1 emulation (`run_l1.sh <vendor.bin> <workdir> <outdir>`): boots the vendor rootfs in QEMU Malta and runs `image_upgrade` on the forged image, the negative control and the genuine image |
| `emu/run_l1_web.sh` + `emu/poc_web.sh` + `emu/malta_web.py` | Level-1 emulation, web path: default auto-update setting, default web credential, `POST /boafrm/formUpload` attempts (not successful, see README) |
| `emu/mkinitrd.py`, `emu/pre-init.sh`, `emu/restore.py` | helpers (initramfs builder, guest pre-init, QEMU controller, 7z-extraction fix-up) |
| `tools/mipsdis.py`, `tools/got_calls.py`, `elfstrings.py` | section-less big-endian MIPS ELF helpers (capstone): annotated disassembly, import resolution through GOT → PLT stub |

```sh
FW=~/FirmwareUpdateAudit/downloads/batch_13/upvel/fw-UR_825AC_UPVEL-12.07.16.bin
bash poc/build_evil_image.sh "$FW" /tmp/b13-27          # needs 7z/mksquashfs from ~/.conda/envs/iotverify
python3 -I poc/rtkfw.py check /tmp/b13-27/poc_evil.bin   # ACCEPT  (poc_bad.bin: REJECT)
bash poc/emu/run_l1.sh "$FW" /tmp/b13-27 /tmp/b13-27/out                   # one QEMU VM, ~3.5 min
```

Forged image used for the report: `poc_evil.bin` md5 `92d64d6b1453eaaf4bdb3b3559689c8f`
(sha256 `847fc43858e9633382e5d7aaf8705c0a9b22a2392f7026c5575191a2fa5a2674`), negative control `poc_bad.bin`
md5 `8666be090a0d735359dd853f80e864fe`. The rootfs is packed with xz only because the server's `mksquashfs`
has no lzma support and the web server enforces `SinglePostLimit 8096000`; `image_upgrade` never looks inside it.

Emulation aids inside the guest (RAM only, the firmware file is never modified): RAM-backed regular files in place of
`/dev/mtdblock*`; in the web run `/proc` is overlaid with a ramfs holding a `/proc/bootbank` stand-in and
`/bin/reboot` is replaced by a no-op so that the post-flash state can be read.
