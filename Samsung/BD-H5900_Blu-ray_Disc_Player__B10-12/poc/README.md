# PoC — B10-12 (Samsung B-HM60BSPWWB-1016.3)

Everything runs from the report directory; scratch goes to `_work/` (delete it afterwards).

## 1. Unpack (read-only for the firmware)

```sh
mkdir -p _work/x
unzip -q <downloads>/batch_10/samsung/B-HM60BSPWWB-1016.3.zip -d _work/x
unsquashfs -no-xattrs -no-progress -d _work/rootfs -offset 3955696 _work/x/B-HM60BSPWWB-1016.3.RUF   # SquashFS @ 0x3C5BF0
```

## 2. Forge an "update" without any key

```sh
python3 -I poc/tamper_ruf.py _work/x/B-HM60BSPWWB-1016.3.RUF _work/t
```

Changes one rootfs byte (0x2000000: `D2` → `92`) and writes

- `_work/t/tampered_no_md5.RUF` — trailer left as shipped (must be rejected),
- `_work/t/tampered_remd5.RUF` — the 32 hex characters between `CHECKSUM_HEADER` and `CHECKSUM_TAIL` replaced by
  `md5(file[0:0x697D9CE])` (must be accepted).

For a payload of your own, rebuild the SquashFS at 0x3C5BF0 with the same or a smaller size and recompute the trailer the same
way. If the bytes you change lie inside the range covered by the 4-byte `XoRS/SRoX` value that U-Boot re-computes, adapt that
value too (both operands travel inside the package).

## 3. Run the vendor check (Level 2, qemu-arm)

```sh
ln -s ../x/B-HM60BSPWWB-1016.3.RUF _work/t/original.RUF
bash poc/emu/run_l2.sh _work/rootfs _work/rootfs/usr/local/bin/bdpprog _work/t _work
```

`make_harness.py` builds a scratch copy of `bdpprog` whose entry point is a 6-instruction stub that calls the unmodified
`sub_82CE34("/data/image.ruf")` and exits with its return value. `jail_run.py` chroots into a jail holding only the firmware's
lib directories, the harness and the image, inside `unshare -Urmnpf` (own mount, network and PID namespaces).

| scenario | expected line |
|---|---|
| original | `sub_82CE34 return value (exit status & 0xff): 1` |
| tampered_no_md5 | `… : 0` |
| tampered_remd5 | `… : 1` |
| no_marker | `… : 254` |
| missing | `… : 255` |

## 4. Static re-verification

```sh
python3 -I poc/emu/ruf_check.py _work/x/B-HM60BSPWWB-1016.3.RUF
python3 -I poc/emu/tannot.py _work/rootfs/usr/local/bin/bdpprog 82CE34 82D00A      # annotated Thumb disassembly
python3 -I poc/emu/xref.py _work/rootfs/usr/local/bin/bdpprog CHECKSUM_HEADER XoRS
python3 -I poc/emu/misc_check.py _work/x/B-HM60BSPWWB-1016.3.RUF _work/rootfs/usr/local/bin/bdpprog
bash poc/emu/l1_evidence.sh                                                    # excerpts of ../emulation_evidence/
```

`evidence/` keeps the transcripts of the run used in the report (`l2_run.txt`, `l1_evidence.txt`, `ruf_check.txt`,
`tamper.txt`, `misc_check.txt`, `dis_*.txt`).
