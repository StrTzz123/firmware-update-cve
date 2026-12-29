# B11-22 emulation (Level 1, full-system QEMU)

`python3 -I run_l1.py <workdir> <outdir>` boots the Planet IGS-4215-16T2S v1.305b241008 userland in
`qemu-system-mips -M malta` (Debian `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`, NIC drivers
`mii.ko` + `pcnet32.ko` from `~/datasets/kernels/mipseb/modules/`) and runs the PoC from the host.

Workdir (everything under `report_dir/_work/`):

```
<workdir>/x/initramfs.cpio       vendor initramfs (6206464 bytes, taken verbatim into the VM)   [poc/unpack_fw.py]
<workdir>/x/rootfs/sqfs|modsqfs  expanded vendor SquashFS 3.1 trees                            [poc/unpack_qshs.sh]
<workdir>/tftp/*.bix             orig.bix, evil.bix, evil_badcrc.bix, evil_badmagic.bix          [poc/forge_fw.py]
```

Steps: `python3 -I poc/unpack_fw.py <zip> <workdir>`; `bash poc/unpack_qshs.sh <workdir>/x/rootfs`;
`python3 -I poc/forge_fw.py <workdir>/x/IGS-4215-16T2S_v1.305b241008.bix <workdir>/tftp` and copy the vendor
.bix there as `orig.bix`; then `run_l1.py`. Outputs in `<outdir>`: `console.log` (serial console),
`run.txt` (timings, every HTTP result), `http_*.bin` (raw responses), `qemu.cmd`, `qemu.stderr`.

Environment variables: `B11_BOA_ARGS` (default `-c /etc`, the shipped boa.conf; ` -c /home/` is the command
line polld uses on the device), `B11_CASES` (default `label:file:auto` for badcrc / badmagic / evil, then
`evil` and `orig` in `manual` mode, i.e. polld is stopped first and `handler -f fwupgrade` is run from the
console so that its output is visible).

What runs in the guest (all vendor binaries unmodified):

* `lab-init.sh` (PID 1): NIC drivers, `/dev/shm`, starts the observer, `exec /init` (firmware BusyBox init
  -> `/etc/inittab` -> `/etc/rc`). The expanded `/sqfs` and `/modsqfs` trees are part of the add-on archive
  because `mountfs` cannot loop-mount `sqfs.img` without the board's MTD block devices.
* `lab-observe.sh`: waits until `/etc/rc` has configured eth0, starts the firmware's `boa`, prints the
  listening sockets and `RC READY`. The vendor BusyBox has no `sleep`/`grep` applets and its `sh` has no
  `$(...)`: delays use `ping`, matching uses `case`, substitution uses backticks.
* `lab-clean.sh` / `lab-state.sh` / `lab-manual.sh`: typed into the firmware's serial console shell by the
  driver between the POSTs (reset the upgrade state, dump `/tmp`, run the upgrade job by hand).

Known limits: no Realtek flash driver / no MTD in the lab kernel, so `sal_sys_fwImage_write` cannot open
`/dev/mtdchar6`; the vendor kernel does not start on Malta; the 2.6.19 switch modules are rejected and
`initd` crashes, so switching and persistent storage are absent.
