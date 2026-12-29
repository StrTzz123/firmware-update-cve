# B08-19 PoC — Dinstar C60U series, keyless XOR-32 "protection" of the firmware package

| File | Purpose |
|---|---|
| `morr_forge.py` | `info <rom>`: parse the MORR/TAPR container and show the stored XOR-32 values; `patch` re-stamps a partition checksum |
| `forge_all.py` | builds the five test images from the vendor ROM (kernel uImage name field is replaced) |
| `dis.py` | capstone listing of the stripped ARM/Thumb `basic/bin/upgrader` (PLT and string annotation) |
| `static_evidence.txt` | real server output: crypto imports of the upgrader, absence of a verify primitive, container sums |
| `emu/run.sh` | builds the initramfs from the extracted rootfs and boots the lab VM (one QEMU at a time, exits by itself) |
| `emu/guest-start.sh` | rdinit inside the guest: virtio modules, network, volatile `/config`, then `exec /sbin/init` (firmware init) |
| `emu/guest-test.sh` | runs ~35 s later: hardware stand-ins, `devinfo` provisioning, then `/basic/bin/upgrader <image>` for every image |

## Reproduce

```sh
FW=2.60.11.13.4_1797915206.rom          # sha256 f1b10f8f61180875b02ebb3d6b660225987d51cfe2f3292d9565beca9591fa6e
mkdir -p work/roms work/vm && unsquashfs -o 2643400 -d work/rootfs "$FW"
python3 poc/morr_forge.py info "$FW"
python3 poc/forge_all.py "$FW" work/roms               # 1_pristine .. 5_name_restamp_xor32
cp poc/emu/*.sh work/vm/                               # run.sh expects ../rootfs and ../roms next to vm/
bash work/vm/run.sh r4-final work/roms/4_name_xor_collision.rom work/roms/5_name_restamp_xor32.rom \
     work/roms/2_name_only_nofix.rom                   # -> work/vm/runs/r4-final/console.log
```

`run.sh` needs `qemu-system-arm`, `cpio`, `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp` and the matching
`modules/{virtio_mmio,failover,net_failover,virtio_net,virtio-rng,virtio_console,virtio_blk}.ko`.
Images travel on a lab-only virtio disk; the firmware rootfs itself is not modified. The vendor binary is started
exactly as the phone starts it. Because the QEMU virt board has no NAND, an accepted image always ends with
`/dev/mtd0 open failed!` / `burn flash failed!` — nothing is written to flash.
