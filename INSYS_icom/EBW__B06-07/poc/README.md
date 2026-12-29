# PoC and verification scripts — INSYS icom EBW 2.12.22 (B06-07)

All scripts need only the Python 3 standard library (`python3 -I`). Run them from the report directory.
Nothing here touches a real device or network: the emulated router can only reach the fake update server
that `emu_lab.py` starts on the loopback interface of a private `unshare -Urn` network namespace.

## 1. Static re-verification

```sh
python3 -I poc/unpack.py Update_EBW_2.12.22_Monitoring_2.6.3.zip _work       # zip -> uImage payloads -> initramfs
python3 -I poc/verify_static.py _work/ebw > _work/static_strings.txt          # string offsets, symbol scan, boot files
python3 -I poc/forge_image.py _work/zip/system_EBW_2.12.22 _work/forged_system  # attacker image, CRC32 recomputed
```

## 2. Full-system emulation (QEMU) — preparation of the lab directory

The vendor binaries are OABI builds; the kernel is the Linux 6.1.100 image with `CONFIG_OABI_COMPAT`
built by the earlier emulation pass (`emulation_evidence/kernel.config`, `build.sh`; QEMU has no AT91
board for the vendor kernel). The vendor initramfs itself is used unmodified.

```sh
W=_work; mkdir -p $W/lab $W/out
cp $W/ebw.cpio $W/lab/ebw.cpio                                                   # from step 1
cp <lab kernel>/zImage-6.1.100-oabi $W/lab/                                      # sha256 fdc33073…cd005e1
cp $W/zip/system_EBW_2.12.22 $W/lab/system.uimage                                # "installed" firmware
tail -c +65 $W/zip/data_EBW_2.12.22 > $W/lab/data.sqfs
python3 -I poc/forge_image.py $W/zip/system_EBW_2.12.22 $W/lab/system_EBW_2.12.22_forged
python3 -I poc/mk_multipart.py $W/lab/system_EBW_2.12.22_forged $W/lab/upload_body.bin
python3 -I poc/mk_multipart.py autoupdate $W/lab/autoupdate_body.bin
```

## 3. PoC

```sh
# two sequential single-VM runs (--hash is DES-crypt("labpass") = the lab web password):
# Run 1: Web upload + write_flash
unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu_lab.py --work _work/lab --out _work/out1 \
    --forged _work/lab/system_EBW_2.12.22_forged --hash 4aVoS990iF9vg --ttl 1800' &
python3 -I poc/poc_run.py        _work/lab/ctl.sock _work/out1/console.log _work/lab/system_EBW_2.12.22_forged \
                                 _work/out1/transcript.txt labpass
python3 -I poc/emu_ctl.py _work/lab/ctl.sock '{"op":"stop"}'

# Run 2: Fresh VM for plain-HTTP auto_update bad-.md5 control + matching-.md5 install
unshare -Urn sh -c 'ip link set lo up; exec python3 -I poc/emu_lab.py --work _work/lab --out _work/out2 \
    --forged _work/lab/system_EBW_2.12.22_forged --hash 4aVoS990iF9vg --ttl 1800' &
python3 -I poc/poc_autoupdate.py _work/lab/ctl.sock _work/out2/console.log _work/out2/transcript_autoupdate.txt labpass
python3 -I poc/emu_ctl.py _work/lab/ctl.sock '{"op":"stop"}'
```

`emu_lab.py` exposes a small control socket (`emu_ctl.py`): `sh` runs a command in the guest root shell,
`http` sends a request to the emulated device, `set` changes the fake update server (`bad_md5` control run),
`log` tails the server log, `stop` terminates QEMU.

## 4. Screenshots

```sh
python3 -I poc/make_shots.py . emulation_evidence _work/ebw    # (third argument: extracted initramfs, e.g. _work/ebw)
```

renders `image/1.png`, `2.png`, `3.png` (firmware evidence) and `image/4_emulation.png`, `5_emulation.png`
(real PoC transcripts) with `tools/shot/shot.py`.
