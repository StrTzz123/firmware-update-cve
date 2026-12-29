# Component emulation of the Enfortech AX3000 updater (qemu-arm user mode)

Vendor files used unmodified: `<rootfs>/usr/lib/libhi_upgrade.so`, `libhi_encrypt.so`, `libcrypto.so.1.1`,
`libhi_basic.so`, `libhi_sysenv.so`, ... from the JFFS2 rootfs of the official image
(`dd skip=$((0x5110C8)) count=$((0x1380000))` of the image, then `jefferson -d rootfs rootfs.jffs2`).

Build (clang + lld, ARM musl, no cross toolchain needed):

    clang --target=arm-linux-musleabi -march=armv7-a -mfloat-abi=soft -fno-pic -no-pie -fuse-ld=lld -nostdlib \
      -Wl,-dynamic-linker,/lib/ld-musl-arm.so.1 -o upg_harness upg_harness.c <rootfs>/lib/libc.so
    clang --target=arm-linux-musleabi -march=armv7-a -mfloat-abi=soft -fPIC -fuse-ld=lld -nostdlib -shared \
      -Wl,-soname,ovl_shim.so -o ovl_shim.so ovl_shim.c <rootfs>/lib/libc.so

Overlay (`$EMUV_OVL`): `sys/firmware/devicetree/base/compatible` = `hsan-luofu\0`;
`proc/mtd` listing the 15 partitions of the firmware DTB (esbc, uboota, ubootb, enva, envb, fac, cfga, cfgb,
log, pstore, kernela, kernelb, rootfsa, rootfsb, other; 64 KiB erase blocks); empty files `dev/mtd0..14`;
`sys/devices/platform/sysenv/boot_reg` = `0`.

Run:

    LD_PRELOAD=$PWD/ovl_shim.so EMUV_OVL=$PWD/ovl EMUV_WAIT=100 \
    LD_LIBRARY_PATH=<rootfs>/usr/lib:<rootfs>/lib qemu-arm -L <rootfs> ./upg_harness <package> writefile

What the shim emulates (nothing in the verification path is replaced):

- `/dev/mtdN` are regular files; `MEMGETINFO`, `MEMERASE`, `MEMGETBADBLOCK` are emulated; every write is logged.
- `hi_ipc_call("<svc>_call", buf, len)` is dispatched in-process to the exported `<svc>_ipc` handler
  (the routing the `hi_appm` daemon performs), so `hi_hi_encrypt_rsa_de_ipc()` is the vendor's own code.
- `hi_get_board_info()` returns the board name taken from the DTB `compatible` property.
- `hi_sys_env_get/set` answer `bootflag=a` (the factory env partition is not part of the image).
- notifier, config-manager (`cfmSetObj`) and the sysinfo record are stubbed; the IPC daemon thread
  (needs the `hi_ipc` kernel module) is not started.

Captured logs are in `logs/` (raw logs and the two excerpt files used for the report screenshots).
