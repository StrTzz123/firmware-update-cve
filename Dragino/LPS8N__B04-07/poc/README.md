# B04-07 PoC — emulation of the Dragino LPS8N firmware flash path

Full-system QEMU reproduction of the report's attack: the vendor web UI accepts
`root:dragino`, takes an arbitrary file, and the vendor updater writes it to the
`firmware` partition after checking only the uImage magic `27 05`.

## Run (on the Tsinghua server)

```sh
cd <report_dir>
bash poc/emu/repro.sh            # ~3 min: unpack, kernel modules, initramfs, QEMU, PoC
rm -rf _work/repro                # scratch (≈250 MB); results were printed / kept in logs/
```

`repro.sh [FIRMWARE] [SCRATCH_DIR]` performs:

| Step | File | What it does |
|---|---|---|
| 1 | `unsquashfs -o 1441792` | extracts the vendor rootfs read-only (no file is modified) |
| 2 | Debian `linux-image-4.19.0-21-4kc-malta` package (sha256-checked) | kernel modules for the substitute Malta kernel: bridge, PCnet32, netfilter, `mtd`, `phram` |
| 3 | `build.py` | writes a newc initramfs = vendor rootfs + modules + lab hooks + the forged image (`forged.bin`: `27 05 19 56`, marker, 64 KiB seeded random data, 65,554 bytes) |
| 4 | `run_vm.py` | boots `qemu-system-mips -M malta`, waits for the guest, sends the HTTP PoC through `127.0.0.1:<port>`, dumps the "firmware" partition through the QEMU monitor, stops the VM |

## Guest-side lab files (`lab/`)

- `start` (rdinit): loads the modules, maps a 16 MiB RAM-backed MTD device named `firmware`
  (`phram=firmware,0x0e000000,0x1000000`, memory kept from the kernel with `mem=224M`), starts
  `poc` on the second serial port, then `exec /sbin/init` of the vendor.
- `poc`: waits for the vendor init, sets `/tmp/sysinfo/board_name=dragino2` (the Malta SoC is
  detected as `unknown`; a real LPS8N is `dragino2`), runs the vendor `sysupgrade -n -T` on the
  forged image and on a control file, then checks `/tmp/flash.bin` after the web upload.
- `rc-var`, `rc-end`: re-create the `/var -> tmp` symlink that the vendor `S99auto_update`
  removes; write a boot-done marker.

## Evidence of the final run (`logs/`)

`console.log` (ttyS0), `poc.log` (ttyS1), `1-*.http` … `6-*.http` (raw HTTP responses), `vm.json`
(every curl command, status and the flash dump check), `qemu.argv`, `flash-dump-check.txt`.
