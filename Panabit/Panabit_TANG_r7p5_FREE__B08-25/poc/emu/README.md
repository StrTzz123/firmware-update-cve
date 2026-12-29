# B08-25 PoC kit (Panabit TANG r7p5, x86-64)

Full-system reproduction of the cloud-channel and web-upload findings. Everything runs inside an isolated
network namespace (`unshare -Urn`: loopback only), the guest can only reach the fake cloud on that loopback.

| File | Role |
|---|---|
| `make_lab_inputs.sh` | 7z/xz/cpio/tar extraction of the ISO (read-only): `iso/`, `lab-initrd.img` (vendor initrd + hook), `poc-dpi/panabitdb/` (attacker DPI package: vendor `dpi.so`, vendor `dict.so` + marker, marker file) |
| `fake_cloud.py` | attacker side: HTTPS 127.0.0.1:9443 with a self-signed certificate (`CN=download.panabit.com`), serves `/api/DPI_*.info` (`DPI_INFO`, shell lines included) and `dpi.pdb`; plain HTTP 127.0.0.1:8000 lab command channel (`<run>/queue/*.sh` in, `<run>/reports/*.txt` out); log `<run>/cloud.log` |
| `vm.py` | `qemu-system-x86_64` Q35 + KVM launcher: `install` (ISO kernel + lab initrd, vendor `/sbin/xinstall`, defaults accepted) and `run` (boot the installed disk from its GRUB) |
| `S99zzpoc` | guest hook (copied into the disk by the vendor installer, runs after `rc.local`): readiness wait, baseline, `/etc/hosts` entry for `download.panabit.com`, TLS control, calls of the unmodified vendor scripts, command channel loop; output on `/dev/ttyS2` |
| `ns_run.sh` | wrapper run inside the namespace: fake cloud -> install -> boot -> wait -> keep the VM up until `<run>/stop` |
| `cmd_b3_manual.sh` | guest command: `system_news_check get_dpi_news` (web UI "check now" path) with the three switch files saved, auto-upgrade off |
| `cmd_b4_daemon.sh` | guest command: restart the vendor daemon via `appctrl`, wait 140 s for its own first cycle |
| `web_poc_cmd.sh` + `make_web_cmd.py` | guest command for the web chain (login `admin`/`panabit` -> `upload_syspkt` -> `upgrade_sys_yes`) with the crafted package embedded |
| `cmd_c3_confirm.sh` | guest command: the confirm step and the resulting state (`panaos` wrapper executed) |
| `collect_evidence.py`, `make_shot_text.py`, `../make_shots.py` | copy the raw records into `evidence/`, select the screenshot text, render `image/*.png` with `tools/shot/shot.py` |
| `evidence/` | records of the run used in the report (unchanged except CR removal / GBK decoding) |

## Reproduce

```sh
RD=~/FirmwareUpdateAudit/cve_reports/Panabit/Panabit_TANG_r7p5_FREE__B08-25
FW=~/FirmwareUpdateAudit/downloads/batch_08/panabit/PanabitFREE_TANGr7p5_20250827_Linux.iso
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
mkdir -p $RD/_work && bash $RD/poc/emu/make_lab_inputs.sh $FW $RD/_work/lab $RD/poc/emu
PYTHON=$HOME/.conda/envs/iotverify/bin/python unshare -Urn bash $RD/poc/emu/ns_run.sh $RD/_work/lab run1 $RD/poc/emu &
# ~80 s install, ~35 s boot; the hook prints its sections to _work/lab/runs/run1/ttyS2.log
cp $RD/poc/emu/cmd_b3_manual.sh $RD/_work/lab/runs/run1/queue/b3.sh          # cloud: "check now" path
python3 -I $RD/poc/emu/make_web_cmd.py <poc_syspkt.tgz> $RD/_work/lab/runs/run1/queue/c.sh   # web login + upload
cp $RD/poc/emu/cmd_c3_confirm.sh $RD/_work/lab/runs/run1/queue/c3.sh         # web confirm (replaces bin/panaos)
cp $RD/poc/emu/cmd_b4_daemon.sh $RD/_work/lab/runs/run1/queue/b4.sh          # cloud: daemon-only cycle (140 s)
touch $RD/_work/lab/runs/run1/stop                                          # ends QEMU
```

`poc_syspkt.tgz` comes from `bash poc/make_syspkg.sh <extracted package dir> poc_syspkt.tgz`.
Results: `_work/lab/runs/run1/reports/*.txt`, `cloud.log`, `ttyS2.log`; copy with `collect_evidence.py`.

Notes from the recorded run (2026-12-29 07:48-08:08 CST): the hook's own sections `POC A` / `POC B` show the two
preconditions (abort at line 135 without the switch file; daemon death with only the DPI file); the first fake
`DPI_INFO` carried a `cloud_file_time` below `WEB_BUILD_TIME`, so `fake_cloud.py` was corrected and restarted inside the
namespace (`nsenter -U -n -t <qemu pid> --preserve-credentials`) before steps B3/B4; `cmd_b4` ran after the web steps in
the same VM. No host port forwarding was configured: the web requests were sent from the guest with its own `curl`.
