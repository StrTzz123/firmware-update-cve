# poc/ — reproduction material for CVE report B07-14

Target: `/usr/bin/check-for-update` of BrightSign BOS 8.2.82 (malibu), member `v_ma_rootfs` of
`malibu-8.2.82-update.bsfw` (SHA-256 `80697248e933e4a872e0d9e1c97f8b25b8a3b6f07d386ed93ae7789804384851`).
Everything here was written for this report and run on the analysis host in an isolated namespace.
Nothing was run on a real device and no device or network was contacted.

## Files

| File | Purpose |
|---|---|
| `bsfw.py` | `.bsfw` (ar) parser: list members, recompute the framed digest, verify the RSA signatures with the keys embedded in the updater (standard library only) |
| `build_poc.py` | builds the six PoC packages |
| `unsigned-poc.bsfw` | the ready-made unsigned package (1516 bytes, SHA-256 `4aabab4347a99bf29062e5e0720e693ba5f9cacd8206bf70a56c6eaac4dd9ab3`) |
| `disasm.py`, `xref.py` | capstone/pyelftools disassembly of a VA range of the stripped binary and string cross-references (author tools; need `capstone` and `pyelftools`) |
| `xref_vtable.py`, `xref_priv.py` | evidence for two statements of the report: the exception classes thrown by the verification routine, and every call site of the privilege-changing/exec functions (need `capstone` and `pyelftools`) |
| `shots/*.json` | the exact `shot.py` specs used to render `image/1`–`image/5` |
| `emu/run_emulation.sh` | runs the unmodified updater under qemu-user for all eight cases |
| `emu/mkdevice.sh` | writes the synthetic `/proc/boardid`, `/proc/mtd` and `/dev/mtdN` into the scratch rootfs |
| `emu/chroot_exec.py` | runs inside `unshare -Urmn`: bind-mounts, `chroot`, `exec` of the static qemu |
| `emu/ioctl_shim.c` | guest `LD_PRELOAD` shim answering the MTD `MEMGETINFO` / `MEMGETBADBLOCK` ioctls |
| `emu/xh.c` | native exec trampoline (qemu-user 10.2 does not re-exec itself on a guest `execve`) |
| `emu/output/` | real captures of the eight cases (`R1-…txt` … `R8-…txt`), `poc_archives.txt`, `matrix.txt` |
| `emu/matrix.sh` | extracts the decisive lines of the eight captures; its output is `emu/output/matrix.txt` |

## 1. Inspect the official package

```sh
python3 poc/bsfw.py members  malibu-8.2.82-update.bsfw
python3 poc/bsfw.py digest   malibu-8.2.82-update.bsfw                  # FRAMED DIGEST MATCH
python3 poc/bsfw.py verify   malibu-8.2.82-update.bsfw <rootfs>/usr/bin/check-for-update
python3 poc/bsfw.py keys     <rootfs>/usr/bin/check-for-update          # six embedded RSA-2048 keys
```

## 2. Build the PoC packages

```sh
python3 poc/build_poc.py out/ malibu-8.2.82-update.bsfw
```

| Package | Content |
|---|---|
| `unsigned-poc.bsfw` | attacker `applyfw.sh` (writes `/var/run/pwned_marker`), placeholder rootfs, recomputed `hash_sha256v`, no `sig_*` |
| `badhash-poc.bsfw` | same payload, `hash_sha256v` all zeros |
| `fakesig-poc.bsfw` | same payload, recomputed hash, plus a garbage `sig_1v` |
| `tampered-original.bsfw` | official package with one byte of `info_version` changed, hash and signatures stale |
| `patched-official-nosig.bsfw` | tampered package, `hash_sha256v` recomputed, `sig_*` removed |
| `patched-official-stalesig.bsfw` | tampered package, `hash_sha256v` recomputed, old signatures kept |

## 3. Emulate the vendor updater (Level 2, qemu-user)

Requirements on the host: `/usr/bin/qemu-aarch64` (static), `gcc`, `clang` + `ld.lld`, `unshare` with user
namespaces, `/usr/bin/python3`. Steps:

```sh
# 3a. extract the rootfs member and unpack it (scratch; delete afterwards)
python3 poc/bsfw.py extract malibu-8.2.82-update.bsfw out/
~/.conda/envs/iotverify/bin/unsquashfs -d work/sq out/v_ma_rootfs
# 3b. run all eight cases; captures go to the last argument
bash poc/emu/run_emulation.sh work/sq work/emu malibu-8.2.82-update.bsfw poc/emu/output
```

Expected: R1 accepted with the marker `uid=0 machine=aarch64`, R2/R4/R8 rejected with
"Firmware update lacks valid signature", R3/R5 rejected with "Firmware hash mismatch", R6 and R7 accepted.

What the harness does: it copies the rootfs to `work/emu/rootfs`, installs the static qemu, the shim and the
trampoline, and runs per case

```
unshare -Urmnpf --kill-child /usr/bin/python3 poc/emu/chroot_exec.py <jailed rootfs> \
    --preload /tmp/ioctl_shim.so --bind /dev/null:/dev/null -- \
    /tmp/qemu-aarch64 -L / /usr/bin/check-for-update --scan /storage/usb
```

Each case gets its own user, mount, network and PID namespace with an empty network stack; inside it the
updater is root of the jail only. `/usr/bin/check-for-update` itself is never modified (SHA-256
`277a22daca5757407a00dfb549063bee40e6b56698fcdb2bd9513f72c06a617d`).

## Limits

- The emulation stops where hardware would be needed: the accepted package's flash writes and the reboot are
  not performed (the vendor `applyfw.sh` of R6/R7 exits with 126 in the sandbox).
- The device state is synthetic: `Secure-keys` in `/proc/boardid` is set by `mkdevice.sh`, not read from a player.
  Which players report `Secure-keys: 0` has to be checked on hardware (`cat /proc/boardid`).
- The DWS `download-firmware` route and the USB insertion itself were not exercised; the updater was started
  with the same command line the hotplug script uses.
- The scratch directory grows to about 2 GB (a copy of the rootfs, about 1 GB of `/dev/mtd*` stand-ins on
  filesystems without sparse files such as CephFS, and three 183 MB packages) — remove it after the run.
