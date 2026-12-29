# B15-06 emulation (Level 1, full-system QEMU)

`run_l1.py <workdir> <outdir> [--forged <evil.bix>]` boots the Planex SZXG-0008IM-HC v1.1.0.25 userland in
`qemu-system-mips -M malta` (Debian `~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta`) and runs the PoC.

Workdir layout (everything under `report_dir/_work/`):

```
<workdir>/x/rootfs/          extraction by poc/unpack_fw.py + unsquashfs of sqfs.img / modsqfs.img
<workdir>/x/initramfs.cpio   vendor initramfs (9050624 bytes, taken verbatim into the VM)
<workdir>/tftp/              TFTP root served by QEMU slirp: orig.bix, evil.bix, evil_badcrc.bix, evil_badmagic.bix
<workdir>/mtdshim.so         built from mtdshim.c (clang --target=mips-linux-gnu -march=mips32r2 -mabi=32 -EB
                             -shared -fPIC -nostdlib -fuse-ld=lld); NOT effective: the vendor uClibc ignores LD_PRELOAD
```

Steps: `python3 -I poc/unpack_fw.py <zip> <workdir>/x` (then `unsquashfs` the two images into
`x/rootfs/sqfs` and `x/rootfs/modsqfs`), `python3 -I poc/forge_fw.py x/SZXG0008IMHC_v11025.bix <workdir>/tftp`,
copy the vendor image there as `orig.bix`, then `run_l1.py`. Outputs in `<outdir>`: `console.log` (serial
console), `run.txt` (QEMU command, timings, HTTP results), `http_index.txt` / `http_login.txt`.

What runs in the guest:

* `lab-init.sh` (PID 1): NIC drivers, `/dev/shm` tmpfs, bind-mounts `/sqfs` and `/modsqfs`, then `exec /init`
  (the firmware's own BusyBox init -> `/etc/inittab` -> `/etc/rc`, unmodified).
* `lab-observe.sh`: waits for `/etc/rc` to stage the web root, starts the firmware's `boa -c /home/`, runs `poc.sh`.
* `tftp-log-wrapper.sh`: installed as `/usr/bin/tftp` instead of the BusyBox symlink; prints the command line
  to the console and execs `/bin/busybox tftp "$@"`.
* `poc.sh`: the three upgrade cases through the vendor job `handler -f web_tftp_action dl_fw`.

Known limits: the emulated board has no Realtek flash driver, so `sal_sys_fwImage_write` cannot open
`/dev/mtdchar6`; the vendor kernel does not start on Malta (the vendor initramfs is used with the lab kernel).
