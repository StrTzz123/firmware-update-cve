# Emulation steps (B14-02, Htek UC923U, mipsel)

Everything ran on the Tsinghua server; `/bin/voip` is the unmodified vendor binary.

1. Unpack: `unzip fw923_2.42.6.7.123_20260306.zip` → `923/fw923.rom` (ROM container, 1 KiB header).
   `dd` the SquashFS at 0x20FE79 and `unsquashfs` it into `_work/emu/rootfs` (conda env `iotverify`).
2. Build the two helpers (clang, MIPS o32, no libc):
   * `clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -fPIC -O2 -fno-builtin -fno-stack-protector -nostdlib -shared -fuse-ld=lld -Wl,--build-id=none -o libpcmstub.so pcm_stub.c`
     → copy to `rootfs/lib/libpcmstub.so`
   * `clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -fno-pic -mno-abicalls -O2 -fno-builtin -fno-stack-protector -nostdlib -static -fuse-ld=lld -Wl,-e,__start -Wl,--build-id=none -o rdmem rdmem.c`
     → copy to `rootfs/bin/rdmem`
3. Boot: `cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python <report_dir>/poc/emu_daemon.py <report_dir>/_work/emu/rootfs /tmp/b14_02_emu <report_dir>/_work/emu/ctl`
   (QEMU refuses unix socket paths longer than 107 bytes, hence the short symlink; delete it afterwards).
4. Guest setup (serial console): remount `/dev` rw, create the device nodes, `mount -t tmpfs tmpfs /hlfs`, create `/hlfs/user/cfg`, `/tmp/rom` …
5. Start the vendor binary: `LD_PRELOAD=/lib/libpcmstub.so /bin/voip > /var/voip_final.log 2>&1 &`
6. Probe from the host (no credentials) and read the two flags in between:
   `GET /skip_rom_check`, `/allow_to_upgrade_boot`, `/upgrade_boot`, `/upgrade_oem_file`, `/enable_autotest_api`, `/enable_abyss_autotest`, `/upgrade_upload`, `/`
   `/bin/rdmem <pid> 13135924 4` (0x00C87034, gate flag) and `/bin/rdmem <pid> 13449785 1` (0x00CD3A39, boot flag).
   `poc/emu_batch.py <ctl_dir> 300 k run_k.json < steps.json` drops a list of steps and collects the results.
7. Stop: `poc/emu_ctl.sh stop` and confirm that no `qemu-system-*` of this run remains.

Why the shim is needed: without `/dev/pcm0` the audio bring-up leaves a NULL codec handle and the
root task dies with SIGSEGV; with the console left alone the vendor binary sets the console termios
to non-blocking, the guest init shell (PID 1) reads EOF and the kernel panics. The shim touches
neither the HTTP server nor the upgrade code.
