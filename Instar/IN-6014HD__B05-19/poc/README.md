# PoC — Instar IN-6014HD unsigned firmware update (B05-19)

For the emulated camera only (QEMU); never point these requests at a device you do not own.
Needs the `iotverify` conda env (python with `capstone`/`keystone`, `cpio`, `readelf`), `qemu-system-arm`,
`dpkg-deb`, `sha256sum`, `curl` and `~/datasets/kernels/arm_virt/` (kernel + `modules/*.ko`).

| File | Purpose |
|---|---|
| `unpack.py` | outer zip -> `update.pkg` -> vendor tree, inner `ipc_server`/`onvif` zips, `config_default.zip` |
| `make_poc_pkg.py` | builds a 1086-byte update package: 5-file zip + the 128-byte forged trailer (`--flag` for a negative control) |
| `emu/make_verify_harness.py` | scratch copies of `ipc_server` whose CRT glue (`0xb538`-`0xb5e4`) holds a 24-byte entry stub that calls `verify@0x29cfc` and exits with its return value |
| `emu/make_web_labhook.py` | scratch copy of `ipc_server` with `HI_Media_Init@0x3a284` -> `mov r0,#0 ; bx lr` so that the vendor web server starts in QEMU |
| `emu/deps.sh`, `emu/build.sh`, `emu/guest-init.sh` | Debian armel runtime (hash-checked) and the RAM-only initramfs (`labmode=poc` / `labmode=web`) |
| `emu/run_poc.py`, `emu/run_web.py` | boot one VM (`-name B05-19-poc` / `B05-19-web`), keep serial log + `results.json`; the web driver sends the HTTP requests |
| `make_shots.py` | renders `image/*.png` from the binaries and the archived logs |

Run from the report directory:

```sh
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_05/instar/IN-6014_FW_3.1.2.69_WebUI_1.22.\(758\)_update.zip
bash poc/emu/build.sh "$FW" _work/emu                                        # -> _work/emu/_work/rootfs.cpio.gz
python3 -I poc/emu/run_web.py "$PWD/_work/emu" "$PWD/_work/emu/out/web5" web5  # HTTP end-to-end PoC (~70 s)
python3 -I poc/emu/run_poc.py "$PWD/_work/emu" "$PWD/_work/emu/out/poc2" poc2  # component-level run (~26 s)
# screenshots (iotverify env):
python3 -I poc/make_shots.py "$PWD" _work/emu/_work/x/rootfs/mnt/mtd/ipc/tmpfs/ipc_server \
    _work/emu/_work/x/rootfs/mnt/mtd/ipc/upgrade ~/FirmwareUpdateAudit/tools/shot/shot.py
rm -rf _work
```

The HTTP driver sends, in order: `GET /` without credentials; the forged package without credentials and with a
wrong password; `param.cgi?cmd=insu&-arg=873284` (what the Web UI calls first); `GET /` and a rejecting upload
with the `user`/`instar` and `guest`/`instar` factory pairs; the package with flag `0x46567869` (must be
rejected); the forged package (accepted, installed by the vendor installer).

Raw logs of the runs quoted in the report: `../emulation_evidence/agent_poc/` (`web5`, `poc2`, plus one-line
summaries of the earlier runs `web1`-`web4`, `poc1`).
