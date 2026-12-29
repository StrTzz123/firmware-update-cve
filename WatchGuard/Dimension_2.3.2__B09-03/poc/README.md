# PoC — WatchGuard Dimension 2.3.2 (B09-03): unsigned .deb installed as root through the upgrade path

Everything of the firmware runs only inside a `qemu-system-x86_64` guest; on the host the firmware is just unpacked and read.

## Reproduce (about one minute with KVM, longer without)

```sh
sh poc/reproduce.sh /path/to/watchguard-dimension_2_3_2_apt.tgz /tmp/b0903_work [cache_dir]
```

The script unpacks the tarball and the `.deb`, downloads the guest building blocks (Ubuntu 20.04 base rootfs
`ubuntu-base-20.04.5-base-amd64.tar.gz`, kernel package `linux-image-5.4.0-216-generic`, and the focal packages
`file`, `libmagic1`, `libmagic-mgc`, `lsb-release`; SHA-256 checked), assembles the guest, builds the PoC packages and
boots the VM. The serial console (the PoC transcript) is printed to stdout and the guest powers off by itself
(QEMU exit code 1 = `isa-debug-exit`). `cache_dir` may point to an earlier work directory to skip the downloads.
The transcript of the run used in the report is `poc/emulation/console_full_system.log` (raw bytes: `.raw.log`).

## Layout

| Path | Purpose |
|---|---|
| `reproduce.sh` | end-to-end driver (see above) |
| `scripts/dl_pkg.py` | download + SHA-256 check + unpack of the focal helper packages |
| `scripts/build_vm.py` | `<work>/vm/rootfs` = Ubuntu base + helper packages + vendor tree at `/opt/watchguard/dimension` (verbatim copy of the `.deb` payload) + `payload/` as `/root/poc` + `vm/init` as `/init` |
| `scripts/mkinitramfs.py` | packs the rootfs into a newc initramfs (no `cpio` needed), all files root-owned |
| `scripts/run_vm.sh` | builds the initramfs and runs `qemu-system-x86_64 -enable-kvm … -nographic` |
| `scripts/make_debs.sh` | builds the four packages with `dpkg-deb -b` |
| `payload/stub/lsb-watchguard-dimension_2.3.2-752514_amd64.deb` | registers the genuine package identity in the guest's dpkg database (models a factory appliance) |
| `payload/evil/*.deb` | attacker-built packages: `lsb-watchguard-dimension` 9.9.9-attacker and 1.0.0-attacker, control `lsb-watchguard-other` 9.9.9-attacker; their `postinst` prints `id -u` and writes a file under `/etc` |
| `payload/ui_stage.py` | replays the Web UI upload stage with the vendor functions the handler calls: `dpkg_utils.get_package_type`, `sys_info_api.validate_upgrade_file`, `sys_info_api.system_task_upgrade` (or `os.remove` on rejection) |
| `payload/poc.sh` | the in-guest driver (steps 0-5 in the transcript) |
| `payload/wgpr_stub.py`, `payload/sitecustomize.py` | stand-in for the product registry of the factory image (see below) |
| `payload/wg_system`, `vm/init` | `/etc/default/wg_system` and PID 1 of the guest |
| `scripts/py2dis.py` | static disassembler for the vendor Python 2.7 bytecode (`marshal.load` + `dis`, code is never executed) |
| `scripts/make_shots.py` | builds `poc/disassembly/*.dis` and `poc/shots/*.json` → `image/*.png` with `tools/shot/shot.py` |

## What is original, what is modelled

Original and unmodified: the vendor interpreter `bin/python2.7`, all `.pyc` modules (validator `wg_wsc/sys_info_api.pyc`,
`wg_system/dpkg_utils.pyc`, `wg_system/check_task_data.pyc`, task executor `bin/wg_system_task.pyc`), `bin/wg_event.sh`,
the Ubuntu 20.04 userland (`dpkg`, `dpkg-deb`, `file`).

Modelled, because the factory image is not part of the firmware artifact:

* the installed product: the stub package carries only name/version of `lsb-watchguard-dimension 2.3.2-752514` (the real
  package's `preinst`/`postinst` need a running appliance and are not used);
* `/etc/default/wg_system` (values taken from the shipped systemd units);
* the WatchGuard product registry (`wgpr.builtins` → native `libwgpr.so`): `get_path` / `get_info` return NULL in the guest, so
  `wgpr_stub.py` (auto-imported through `PYTHONPATH=/root/poc` → `sitecustomize.py`) answers them with the paths and product
  data the vendor code itself passes in / hard-codes as defaults.

Not exercised: the CherryPy/Apache Web UI and the admin login (the upload stage is replayed through the vendor functions), and
the inotify/D-Bus dispatcher (`wg_systemd` → `wg-systemd-event-handler`); the task is started with the same command line the
event handler uses (`wg_event.sh task-request <json> create`).

## Re-create the disassembly excerpts and screenshots

```sh
W=/tmp/b0903_work; D=$W/deb_data/opt/watchguard/dimension; mkdir -p $W/dis $W/emptycwd && cd $W/emptycwd
for f in lib/python2.7/site-packages/wg_wsc/sys_info_api.pyc bin/wg_system_task.pyc; do
  QEMU_LD_PREFIX=$D qemu-x86_64 $D/bin/python2.7 -E -s poc/scripts/py2dis.py $D/$f > $W/dis/$(echo $f | tr '/' '_').dis; done
python3 -I poc/scripts/make_shots.py <report_dir> $W/dis ~/FirmwareUpdateAudit/tools/shot/shot.py
```
