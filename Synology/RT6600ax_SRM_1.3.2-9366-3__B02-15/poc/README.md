# B02-15 — PoC and re-verification material

Finding status: `not_cve`. The PoC below tries to make the vendor boot-time chain of SRM 1.3.2-9366 install
attacker-controlled packages; in the emulated device the attempt fails (see `logs/`).

## Static re-verification (host side, Python 3 standard library only)

```sh
python3 -I poc/verify_static.py <synology_cypress_rt6600ax.pat> <out_dir>
```

Unpacks gzip -> tar -> ar (`_gpgorigin`, `control.tar.gz`, `data.tar.xz`) and writes `static_facts.txt`
(copy in `logs/static_facts.txt`), the 23 packages, their control files and `./smallupd@ter` /
`./configupdate`. The installer listing was produced with
`llvm-objdump -d -l --no-show-raw-insn --disassemble-symbols=<symbol> ./smallupd@ter` and compacted into
`disasm/smallupd@ter_disasm.txt` (the line numbers quoted in the README and screenshots refer to it).

## Base-image evidence

`scan_base.py <lab>` searches the base archives (`hda1.tar`, `us.tar`, `db.tar` of `SRM_RT6600ax_9366.pat`)
for small-update handling; `extract_base_members.py <lab> <out_dir> base_members.txt` extracts the files
quoted in `base_srm_evidence.txt` (`/etc/init/smallupdate.conf`, the debsig policy, `dpkg.cfg`,
`libsynoinstallcpp.so`, `dpkg`, `debsig-verify`, the keyring).

## Emulation (full-system QEMU, aarch64)

Base recipe and kernel: `../emulation_evidence/` (README_run.md, commands.sh, build-base.py, kernel.sh).
It yields `srm.cpio.gz` (base image `SRM_RT6600ax_9366.pat`), `overlay.cpio.gz` (this update's 23 packages)
and an Ubuntu 6.8.0-31-generic arm64 `Image` in a lab directory `<lab>/`.

```sh
W=<report_dir>/_work/emu && mkdir -p $W && cp poc/guest-init.sh $W/ && cp poc/watch_run3.sh $W/watch.sh
python3 -I poc/build_poc.py <out_dir_of_verify_static> <lab> $W        # 5 test packages + $W/poc.cpio.gz
cat <lab>/srm.cpio.gz <lab>/overlay.cpio.gz $W/poc.cpio.gz > $W/poc_full.cpio.gz
python3 -I poc/run_vm_poc.py <report_dir> <lab> 600                      # console in $W/console.poc.log
```

- `guest-init.sh` becomes `/lab/init` (mounts, then `exec /sbin/init --verbose`, the vendor Upstart).
- `watch_run3.sh` (installed as `watch.sh`) becomes `/lab/watch`: only waits for the vendor job
  `smallupdate` and dumps its logs. `watch_run2.sh` additionally runs `debsig-verify -v` and `dpkg -i` on
  spare copies under `/lab/pocdebs/`. For run 1 leave `.CriticalUpdateVersion` out of `build_poc.py`.
- The VM has no network device; the test payload is a `postinst` that creates `/tmp/POC_MARKER_*`.

| Log | What it shows |
|---|---|
| `logs/console_run3_boot_time_flow.log` | vendor boot-time flow: 4 x `dpkg -i` by the installer, 3 refused by dpkg signature verification, vendor original installed, 0 markers |
| `logs/console_run2_direct_dpkg_tests.log` | direct `debsig-verify -v` (exit 0 / 13 / 10) and `dpkg -i` (exit 0 / 1) on the five packages |
| `logs/console_run1_no_marker.log` | without `.CriticalUpdateVersion` the installer installs nothing |
| `logs/qemu_run*.log`, `logs/poc_debs.txt` | exact QEMU command lines, and the test packages with their SHA-256 |
| `base_srm_evidence.txt` | verification configuration of the base image (source of screenshot 3) |
