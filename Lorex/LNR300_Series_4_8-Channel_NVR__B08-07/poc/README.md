# B08-07 PoC — Lorex LNR300 V2.2.7: unsigned firmware update

All scripts use the Python standard library plus `keystone`, `pyelftools` and `capstone` from the `iotverify` conda
environment. Run them with `python3 -I` from this directory; `<work>` is any scratch directory.

```sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
ZIP=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_08/lorex/LNR300_SERIES_FIRMWARE_4CH_8CH_V2.2.7.zip

python3 -I build.py "$ZIP" ../_work        # unpack, forge images, build the harness, stage the vendor libs
python3 -I matrix.py . ../_work/l2         # Level 2: qemu-arm in a bwrap jail, 7 cases -> <work>/l2/l2_log.txt
mkdir -p ../_work/fs
python3 -I fs_run.py build ../_work/rootfs/fs ../_work/l2 ../_work/fs   # initramfs (71 MB) with stub + 3 images
python3 -I fs_run.py run ../_work/fs       # Level 1: full-system QEMU, in-guest run -> <work>/fs/console.log
python3 -I make_shots.py ..               # re-render image/*.png from emu/ and static/
```

`build.py` only reads the ZIP; `dav.py` prints the size and SHA-256 of the extracted `digicap.dav`.

## Files

| File | Purpose |
|---|---|
| `dav.py` | decodes the 1076-byte header (XOR key at `hicore` 0x6D49F4, index `(i%16 + i/16) % 16`), lists the 23 entries, re-computes all byte sums, extracts the entries |
| `rootfs.py` | gzip → Minix V1 → rootfs tree; unpacks `hicore.tar.gz`, `app.tar.gz`, `webs.tar.gz`, `dvrCmd.tar.gz` as `/home/hik/start.sh` does |
| `forge.py` | `forged.dav` (`start.sh` line replaced by `chmod 4777 /bin/busybox`, entry sum and header sum recomputed, header re-XORed), `tampered_stale_sum.dav`, `badmagic.dav`, `baddevdes.dav` |
| `make_harness.py` | scratch copy of `hicore` whose `main()` (0xE6628) is replaced by a stub; the stub reads an image, sets the device table stand-in and calls `checkFirmware` (0xF83B0) and, with a table index argument, `sys_upg_write_flash_one_file` (0xF6350) |
| `run_l2.py` | one run: `bwrap --unshare-all … qemu-arm -L / /hicore_stub /images/<img> [idx]` |
| `matrix.py` | the 7 test cases; checks which file the vendor code wrote into the jail's `/home/hik` |
| `fs_run.py` | builds a newc initramfs from the rootfs tree (vendor `/bin/init` as PID 1 after a small `/lab/init`) and runs it on `qemu-system-arm -M virt` without a network device; `/lab/test` runs the stub natively in the guest |
| `hdis.py`, `plt.py` | disassembly / hexdump / string and literal xrefs / PLT map used for `static/` |
| `make_shots.py`, `shot_specs/` | screenshot generator and its specs |
| `static/` | disassembly of `checkFirmware`, `sys_upg_write_flash_one_file`, `convertFirmHeader`, the XOR key and the FTP strings with their literal references |
| `emu/` | `l2_log.txt`, `l2_matrix_summary.txt`, `fs_console.log`, `fs_run.log`, `patch_diff.txt`, the stub source and the original `main()` bytes |

## What the runs show

* `orig.dav`: `checkFirmware` 0, `start.sh` written unchanged.
* `forged.dav`: `checkFirmware` 0 (header sum now `0xbe6e`), `sys_upg_write_flash_one_file` 0, the written
  `/home/hik/start.sh` contains `chmod 4777 /bin/busybox`.
* `tampered_stale_sum.dav`: `checkFirmware` 0, then `iChkSum=0x13eeb,pFileHead[9].checkSum=0x13f1e error!!!`,
  return 3 (the file was created empty by the `fopen64("wb")` that precedes the check).
* `badmagic.dav`, `baddevdes.dav`: `checkFirmware` 3.

## Deviations from the real device

* Only `main()` of the copied `hicore` differs from the vendor file (`emu/patch_diff.txt`, 1131 bytes).
* The device capability table at 0xFC90BC is set by the stub (language 1, device_class 0x10, wildcards) because the
  start-up code of `hicore` that normally fills it does not run in the harness.
* The vendor `hicore` daemon itself does not reach its web / FTP interfaces in QEMU (watchdog, see
  `../emulation_evidence/README_run.md`); the delivery of an image through those interfaces and the reboot that
  activates it were not exercised.
