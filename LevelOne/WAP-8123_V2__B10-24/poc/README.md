# PoC and evidence (B10-24, LevelOne WAP-8123 V2)

All scripts run on the analysis server from the report directory. They only talk to the emulated
device through 127.0.0.1; QEMU networking is `restrict=on`.

## Static evidence

```sh
bash poc/static_evidence.sh <extracted_rootfs>      # commands + real output (poc/static_evidence.txt)
```

## Full-system emulation + telnet PoC (poc/emu/)

```sh
bash poc/emu/run_emulation.sh mac            # 7z + unsquashfs -> _work/rootfs, initramfs, boot, stage "mac" (~3.5 min)
REUSE=1 bash poc/emu/run_emulation.sh nomac   # second boot of the same initramfs, stage "nomac"   (~45 s)
python3 poc/emu/make_evidence.py _work/run poc/emu/evidence 73b2cb5148c75b40d952a1883f17928c2dd2735081595afb022d7b9c0b579ebe
rm -rf _work                                  # scratch; the run_emulation.sh refuses to overwrite an existing _work
```

| File | Purpose |
|---|---|
| `emu/run_emulation.sh` | unpack, build the initramfs, run one or both stages |
| `emu/mkinitramfs.py` | vendor SquashFS tree + lab overlay → newc cpio (symlinks kept, no host device nodes) |
| `emu/guest-init.sh` | `/lab/init`: start the observer on ttyS1, then `exec /sbin/init` (vendor procd) |
| `emu/observer.sh` | guest helper: PCnet drivers, board MAC stand-in (`b10mode=mac`), lab address, readiness marker |
| `emu/poc_vm.py` | QEMU driver + PoC stages (login with the hard-coded password, control, admin change, reboot, no-MAC boot) |
| `emu/telnet_client.py` | stdlib telnet client with IAC negotiation and a timestamped transcript |
| `emu/make_evidence.py` | raw session logs → readable transcripts + offline check of the captured shadow hashes |
| `make_shots.py` | renders `image/*.png` with `tools/shot/shot.py` from the firmware files and the evidence |

## Captured evidence (poc/emu/evidence/)

| File | Content |
|---|---|
| `mac.run.log`, `mac/summary.json`, `mac/qemu.cmd` | driver log, machine-readable results, exact QEMU command (2026-12-29 12:02–12:06) |
| `mac/transcript.txt` | telnet sessions: `1_login_hardcoded`, `2_login_wrong_control`, `3_admin_change_and_reboot`, `3a`…`3e` |
| `mac/raw/*.log` | the raw timestamped session records the transcript is built from (RECV/SEND/IAC) |
| `mac/observer.log`, `mac/observer-key-lines.txt` | guest-side observer output (processes, listeners) before and after the reboot |
| `nomac.run.log`, `nomac/*` | boot without board MAC data: `telnetd -l /bin/sh`, root shell with no login |
| `hash_check.txt` | `crypt.crypt()` of the hard-coded and the admin password against the hashes captured in the guest |

Stage results of the recorded run: hard-coded password → root shell (`uid=0`); wrong password →
`Login incorrect`; admin `chpasswd` accepted until `reboot -f`; after the reboot the hard-coded
password is accepted again and the admin password is rejected.
