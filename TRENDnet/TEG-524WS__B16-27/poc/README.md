# B16-27 — TRENDnet TEG-524WS: PoC and verification material

Firmware: `TEG-524WS_FW_3-01-012.zip`
(sha256 `853be9ca9b1dff90439368608c7f60490e2e7f9b4021ebd9dd2d14d37c8129f1`).

| File | Purpose |
|---|---|
| `unpack_check.py` | splits the three `.hex` releases into 0x40-header chunks and recomputes the byte-sum (`sum(payload) == hdr[0x00]` for all 7 chunks) |
| `make_images.py` | builds the test images: forged chunks (`build_chunk()`), the stale-sum control, the type / product / board controls |
| `dis_annotate.py` | annotated MIPS32 BE listing of a function (GOT, string and symbol resolution); output of the gate functions is in `emu/logs/dis_*.txt` |
| `reproduce.sh` | runs Level 2 and Level 1 end to end into a scratch directory |
| `emu/patch_iss.py` | cross-compiles `driver.c` (clang + ld.lld, no libc) and patches a scratch copy of `ISS.exe` (entry, 10 GOT hooks); asserts the gate functions are unchanged and lists every change |
| `emu/driver.c` | entry driver: loads an image, tail-calls `CmFirmwareWriteFile()` with `$t9` set, records which vendor functions are reached |
| `emu/run_l2.sh` | Level 2: one `qemu-mips` process per image inside a bubblewrap jail |
| `emu/run_l1.sh`, `emu/mkinitramfs.py` | Level 1: vendor rootfs as initramfs on QEMU Malta, started by the vendor `/etc/rc` |
| `make_shots.py` | renders `image/*.png` from `emu/logs/` with `tools/shot/shot.py` |
| `emu/logs/` | raw outputs: `unpack_check.txt`, `images.txt`, `patch_report.txt`, `l2_summary.txt`, `l2_T*.log`, `l1_console.log`, `l1_qemu.command`, `dis_*.txt` |

## Run

```sh
bash poc/reproduce.sh /path/to/TEG-524WS_FW_3-01-012.zip <scratch>   # ~2 min, one VM
```

Needs `clang`/`ld.lld`, `qemu-mips`, `qemu-system-mips`, `bwrap`, `unsquashfs` (conda env
`iotverify`) and `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`. Nothing is flashed:
`CmFirmwareWriteDataToFlash` is replaced by a recording stub through its GOT slot.

## What is vendor code and what is lab code

* Unmodified: `CmFirmwareWriteFile` (0x19c611c), `CmFirmwareVerifyChecksum` (0x19c4b20),
  `CmFirmwareCheckHeader` (0x19c3254), helpers 0x19c3098 / 0x19c3144, `CmFWImgDecryptHandler`
  (0x19c499c) with the embedded aescrypt `decrypt_stream`, uClibc `strncmp`/`strlen`.
* Replaced through GOT slots by recording stubs: `OsixTskDelay`, `CmSetFwStatus`, `CmSysLogMsg`,
  `UtlTrcLog`, `CmCdpApiTrapMsgNotify`, `CmFirmwareUpgradeSnmpTrap`, `CmAPIMockFun`,
  `CmAPISetFwSizeWithLock`, `nvram_get_board_version`, `CmFirmwareWriteDataToFlash`.
* Stand-ins for device state: board profile model name `TEG-524WS` (read by
  `CmApiSingleFwGetModelName`), NVRAM unavailable (vendor fallback: board version 4), an
  allocated `gFwOperateInfo` struct. `gu1FwUpgradeImageId` keeps its file value (1) unless a case
  sets it.

## Cases

`T1` official 2.10.024 · `T2` official 2.10.024 with attacker data + recomputed sum · `T2b` forged
from scratch (4 KiB attacker text) · `T3` stale sum · `T4` type byte 1 · `T5` unknown product ·
`T5b` unknown product with empty model name · `T6` board mask 8 · `T7` official 1.10.026 ·
`T7c` 1.10.026 with `gu1FwUpgradeImageId=0` · `T8` official 3.01.012 (AES Crypt).
Verdicts: ACCEPTED T1, T2, T2b, T5b, T7, T8; REJECTED T3, T4, T5, T6, T7c.
