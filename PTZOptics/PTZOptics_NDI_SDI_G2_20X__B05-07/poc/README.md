# poc/ — B05-07 PTZOptics NDI SDI G2 20X (V6.3.29), unauthenticated TCP 5555 service

Lab reproduction of the report. For authorised testing only; never point it at equipment you do not own.

| Path | Purpose |
|---|---|
| `poc_5555.py` | Standalone PoC client for the vendor `/home/upgrade` daemon: sends one `'D'` request block (2320 bytes), the payload, and prints the two replies. Protocol notes are in the module docstring. |
| `emu/vm_poc.py` | Full-system emulation driver: boots the unmodified vendor rootfs in `qemu-system-arm -M virt` (Debian armmp kernel, initramfs) and runs the seven PoC steps against the guest's port 5555 through a 127.0.0.1 hostfwd, collecting guest-side evidence over the serial console. |
| `emu/evidence_final/` | Captured logs of the run quoted in the report: `driver.log`, `console.log` (serial), `upgrade_daemon.log`, `guest_cmd*.txt`, `qemu.command`, `result.json`, plus the two rendered transcripts. |
| `emu/make_evidence.py`, `emu/make_shots.py` | Re-render the transcripts and the report screenshots (`image/*.png`) from that directory. |
| `disasm/*.txt`, `disasm_tools/` | Annotated capstone excerpts of `/home/upgrade` used for images 1–3, and the scripts that regenerate them. |
| `unpack_fw.py` | Slices the SPI-NOR image (U-Boot / uImage / JFFS2) with the standard library. |

## Reproduce

```sh
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH        # jefferson
cd <report_dir>
sha256sum <firmware.img>                                 # 25678cab...e454
python3 poc/unpack_fw.py <firmware.img> _work/x
jefferson -d _work/rootfs _work/x/root.jffs2             # "skipping S_ISSOCK ..." is expected

# boots QEMU (about 75 s, one VM), pushes 7 requests, the guest reboots at the end
python3 poc/emu/vm_poc.py --rootfs _work/rootfs --out _work/emu/run

# the standalone client against a running guest (port = hostfwd port printed by vm_poc.py)
python3 poc/poc_5555.py --host 127.0.0.1 --port <port> --name poc_cwd.txt --content "proof"

# regenerate the static excerpts and the screenshots
python3 poc/disasm_tools/make_disasm_excerpts.py _work/rootfs/home/upgrade poc/disasm
python3 poc/emu/make_evidence.py && python3 poc/emu/make_shots.py
```

`vm_poc.py` refuses to start if another `B05-07-poc` VM exists, writes its evidence to a new directory and
terminates QEMU on exit. The last step arms the vendor flasher thread, which kills all services and reboots the
guest; with `-no-reboot` QEMU then exits and the driver reports `guest rebooted after arming: True`.
`_work/` is scratch and can be deleted afterwards.
