# B04-25 — PoC and lab scripts (Magewell Ultra Stream HDMI 1.5.372)

Everything below was run on the analysis server inside the report directory (`_work/` is scratch and
is not shipped). Paths in angle brackets are arguments.

| File | Purpose |
|---|---|
| `unpack_mwf.py <firmware.zip> <dest>` | ZIP -> MRFS v2 -> FIT -> xz/newc for rev C, D, E; checks every CRC32; creates `<dest>/<rev>/{ramdisk.cpio,rootfs,...}` |
| `craft_package.py <vendor.mwf> <out.mwf> [--product-id 0x0] [--no-append]` | Forged package: vendor Rev E image + one extra ramdisk archive (`etc/rcS.d/S99zzpoc`); recomputes the entry CRC32 and the header CRC32 (zlib.crc32 over bytes 8..0x16f). `--product-id` only for the flash-less VM |
| `emu/mkmanifest.py --package <mwf> --url-path <path> --out <file>` | Builds the manifest JSON for `GET /upgrade/Class/Firmware/Streamer10.json` (keys from `us_upgrade_module::on_http_req_completed`) |
| `emu/build_initramfs.sh <rev_dir> <work_dir>` | Vendor ramdisk + overlay: virtio network, `/etc/hosts` (update hosts -> 10.0.2.2), sbox log -> console, guest agent |
| `emu/lab.sh <work_dir> <rev_dir> <out_dir> [seconds]` | `unshare -Urn` (loopback only) + fake update server on 127.0.0.1:80 + `qemu-system-arm -M virt` (`emu/lab.py`) |
| `emu/guest/S01lab`, `emu/guest/S99zzagent` | Guest scripts of the overlay |
| `emu/mkconsole.py` | Writes the tiny cpio that provides `/dev/console` before devtmpfs is mounted |
| `qemu_user/build.sh <rootfs> <out_dir>` | Cross-builds `fwcheck` (clang, `-nostdlib`) against the vendor `libmw_firmware.so` / `libmw_base.so` |
| `qemu_user/fwcheck.c` | Calls `mw_fw_create` / `mw_fw_get_info` exactly like `c_upgrade_impl::check_firmware_file`; linked against the vendor `libmw_firmware.so.0.4.161` (sha256 `94662214a3423764…`) and `libmw_base.so.0.4.186` (sha256 `2a3eeddac22bcd7f…`) |

## Full-system run

```sh
mkdir -p _work && python3 poc/unpack_mwf.py <ultra_stream_hdmi_1_5_372.zip> _work/x
bash poc/emu/lab.sh _work/v _work/x/e _work/out 600        # runs until <work_dir>/ctl/STOP exists
```

About 30 s after `sbox` starts the device itself requests
`http://upgrade.magewell.net/upgrade/Class/Firmware/Streamer10.json` (and the same from the
`.com` / `test1.magewell.cc` names). Control files under `<work_dir>/ctl`, polled while the VM runs:

* `routes.json` — replies of the fake server: `[{"match": "<regex on path>", "status": 200, "body": "..."}]`
  or `{"match": "\\.mwf", "file": "<path>", "type": "application/octet-stream"}`.
* `cmd.sh` — shell commands, handed once to the guest agent (runs as root inside the device).
* `http.jsonl` — `{"id","method","path","headers","body"}` lines sent through the host port forward
  (the device sees them as coming from 10.0.2.2, i.e. the LAN side).
* `STOP` — end the run.

Outputs in `<out_dir>`: `console.log` (serial), `server.log` (upgrade-protocol requests),
`qemu-cmd.txt`, `probe_<id>.raw`.

Known limit of this VM: it has no flash, so the device's own ProductID / version read as 0 and the
device never accepts a firmware entry from the reply; the download, MD5 comparison and flash write
are therefore not reached. The forged manifest for the VM uses the zero identity
(`mkmanifest.py` defaults).

## Level 2 (package parser)

```sh
bash poc/qemu_user/build.sh _work/x/e/rootfs _work/forge
cp forged.mwf /tmp/x/ && qemu-arm -L _work/x/e/rootfs _work/forge/fwcheck /tmp/x/forged.mwf
```

`mw_fw_create` maps the file `MAP_SHARED`, which fails on the network home filesystem — put the
package on tmpfs or local disk first.
