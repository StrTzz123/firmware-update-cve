# poc/emu — emulation harness and captured evidence (B14-22, LevelOne WAB-5010)

Full-system QEMU (`qemu-system-mips -M malta`, big-endian MIPS32) with the unmodified vendor SquashFS tree as initramfs;
the vendor init (`/etc/preinit`, `/sbin/init`, `rcS S boot`) and its daemons run as shipped.

| file | purpose |
|---|---|
| `run_vm.sh`, `vmd.py`, `vmc.py` | start one VM in a private network namespace, drive it (wait/serial/sh/stop requests over a unix socket) |
| `build_initrd.sh`, `guest-init.sh`, `guest-observe.sh`, `guest-last.sh`, `make_board_bin.py` | initramfs extras: lab `/init`, console observer on ttyS1, S99 marker, stand-in for the board-data partition |
| `final_run.sh` | the recorded session: agent state, community test, unauthenticated SET, observation, vendor image gate |
| `logs/final_*.txt` | verbatim output of `final_run.sh` (A agent, B SNMP requests, C lab prep, D SET, D2 download + upgrade runs, F gate), including the failed attempts |
| `logs/console_final_boot.log`, `logs/serial_final_run.log`, `logs/driver_final_run.log`, `logs/qemu_command.txt` | guest console, second serial port, driver log, QEMU command line |
| `logs/explore_walk_enterprise_lab_agent.txt` | GETNEXT walk of the vendor tree (881 OIDs) done on a lab-config copy of the agent |
| `snmpd_disasm.py`, `snmpd_upgrade_thread_disasm.txt` | annotated disassembly helper (PLT/strings) and the listing of the upgrade thread |
| `logs/poc_images_build.txt` | output of `poc/build_poc_images.sh` and the host-side header check of `evil.bin` |

Driver notes: `vmcmd.py` (scratch helper, shown in `final_run.sh`) must send the SNMP requests through the VM's network
namespace — the forwarded port 127.0.0.1:1161 exists only there. Emulator adaptations are listed in the README.
