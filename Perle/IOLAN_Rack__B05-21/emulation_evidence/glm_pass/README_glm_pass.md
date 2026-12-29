# B05-21 — report-writing pass (GLM): additional emulation evidence

Produced 2026-12-29 (UTC 2026-12-28 22:15–22:20) while writing `README.md`, with the scripts now in `poc/`.
`chain_run.log` is the complete output of one clean run of the documented chain:

    bash poc/unpack.sh <vendor image> <work>
    bash poc/forge.sh  <vendor image> <work>/forge
    bash poc/run_usermode.sh  <work>/rootfs <work>/harness <vendor image> <work>/forge   # Level 2, qemu-arm
    bash poc/run_fullsystem.sh <work> <vendor image>                                       # Level 1, qemu-system-arm virt

| Path | Content |
|---|---|
| `chain_run.log` | full transcript of the chain above (hashes of the forged images, every checkCodeImage verdict, both boots) |
| `fit_list.txt` | FIT nodes/properties, MD5 cross-check, property-name list (no signature/key property) |
| `usermode/usermode.txt` | Level 2 transcript rendered as `image/4.png` |
| `usermode/mksquashfs_tail.txt`, `usermode/chkimg_build_tail.txt` | tail of the SquashFS rebuild and harness build logs |
| `fullsystem_forged/` | boot of the rootfs extracted from `forged.itb`: `console.log` (guest serial), `run.log` (QEMU command, ports, exit code), `host-ss.txt`, `http_*.txt` (raw host requests through the slirp forward), `inittab.lab` (vendor inittab minus the perleinit respawn line), `qemu.stderr.log` (empty) |
| `fullsystem_vendor_control/` | same observer on the unmodified vendor rootfs |
| `static_*.txt` | annotated disassembly listings (llvm-objdump + pyelftools) rendered as `image/1..3.png` |

Both VMs exited with code 0 after a guest `poweroff` (47 s / 52 s). Images: `forged.itb` sha256
`e443c52d2cc6be2301315586f662ae91e8346bfde5b15c74c4a381ec1f3edf71`, `forged_stale_md5.itb`
`38a3ab0d369dc82f313263918eb57c44d0591f323c740eca8aeed1be5549e631`, `forged_blobs.itb`
`c2439bd0dc444f45522d1e4a025220fdb5b51c57b77994f333bf612c539a5c5f` (random blobs: differs per run).
The earlier Codex survey is unchanged in the parent directory (`README_run.md`).
