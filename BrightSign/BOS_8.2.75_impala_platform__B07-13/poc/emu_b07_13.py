#!/usr/bin/env python3
"""B07-13 emulation driver (host side): boot the unmodified BrightSign BOS 8.2.75 rootfs in
full-system QEMU (qemu-system-arm -M virt, armel, Debian 6.1.0-50-armmp kernel) with the
IotAgentQemu live harness, then drive the vendor updater /usr/bin/check-for-update inside the
guest through the serial console.

The guest has no BrightSign hardware, so three things are emulated and nothing else is touched:
  * /proc/boardid      -> a regular file bind-mounted into a mirror tree of /proc (varies Secure-keys)
  * /proc/mtd          -> same mirror tree; mtd0 is re-labelled "flash0.devid" (the name the updater looks for)
  * the NAND partition -> Linux `nandsim` (official Debian 6.1.0-50-armmp module, sha256 b238b8b0...) as /dev/mtd0
QEMU user networking is started with `restrict=on` (no outbound connectivity for the guest).

  python emu_b07_13.py --rootfs <rootfs> --poc-dir <dir> --kmod <nandsim.ko> --guest-script guest_emu.sh \
                      --log run.json --transcript run.txt --script steps.json
  python emu_b07_13.py ... --fifo cmd.fifo            # interactive: write guest commands into the FIFO, "CLOSE" ends

steps.json: [{"name": "...", "cmd": "<guest shell command>", "timeout": 60}, ...]
Overlays injected at boot: /var/tmp/poc/<*.bsfw>, /var/tmp/kmod/nandsim.ko, /var/tmp/guest_emu.sh.
"""
import argparse, json, os, select, sys, time
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")

from pathlib import Path
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import (
    build_adapter_from_profile, discover_companion_init_daemons,
)
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness import vm_substrate
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime
from experiments.mvp_guardrailed_harness.env_paths import resolve_arm_virt_kernel

# --- keep the guest off the network: add restrict=on to the harness' user-mode netdev ----------
_orig_qemu_command = vm_substrate.MicroVmSubstrate._qemu_command
EXTRA_DRIVE: list[str] = []   # optional read-only second virtio-blk disk carrying the test packages


def _qemu_command_restricted(self):
    cmd = _orig_qemu_command(self)
    for i, tok in enumerate(cmd[:-1]):
        if tok in ("-netdev", "-nic") and cmd[i + 1].startswith("user") and "restrict=on" not in cmd[i + 1]:
            cmd[i + 1] += ",restrict=on"
    return cmd + EXTRA_DRIVE


vm_substrate.MicroVmSubstrate._qemu_command = _qemu_command_restricted


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--poc-dir", default="", help="optional dir of small *.bsfw overlays")
    ap.add_argument("--extra-drive", default="", help="raw image attached as read-only second virtio disk")
    ap.add_argument("--kmod", required=True, help="nandsim.ko for the guest kernel")
    ap.add_argument("--guest-script", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--transcript", default="")
    ap.add_argument("--script", default="")
    ap.add_argument("--fifo", default="")
    ap.add_argument("--max-seconds", type=float, default=1500.0)
    ap.add_argument("--boot-timeout", type=float, default=240.0)
    ap.add_argument("--readiness-wait", type=float, default=6.0)
    ap.add_argument("--work-dir", default="")
    args = ap.parse_args()

    rootfs = Path(args.rootfs).resolve()
    if args.extra_drive:
        EXTRA_DRIVE.extend(["-drive", f"file={Path(args.extra_drive).resolve()},format=raw,if=none,id=poc0,read-only=on",
                            "-device", "virtio-blk-device,drive=poc0"])
    profile = discover_firmware_profile(rootfs, firmware_id="B07-13")
    adapter, factory_kv = build_adapter_from_profile(profile, rootfs)
    provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
    overlays = {"/var/tmp/kmod/nandsim.ko": Path(args.kmod).read_bytes(),
                "/var/tmp/guest_emu.sh": Path(args.guest_script).read_bytes()}
    if args.poc_dir:
        for f in sorted(Path(args.poc_dir).glob("*.bsfw")):
            overlays[f"/var/tmp/poc/{f.name}"] = f.read_bytes()
    spec = BootProfileSpec(
        firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
        builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
        synth_kv={}, var_overlays=overlays,
        init_daemons=discover_companion_init_daemons(profile, rootfs), timeout_s=args.boot_timeout,
    )
    log = {"rootfs": str(rootfs), "arch": profile.arch, "libc": list(profile.libc),
           "kernel": str(resolve_arm_virt_kernel()), "overlays": {k: len(v) for k, v in overlays.items()},
           "steps": []}
    logf = open(args.log, "w")
    tr = open(args.transcript, "a") if args.transcript else None

    def emit(text):
        print(text, flush=True)
        if tr:
            tr.write(text + "\n"); tr.flush()

    def flush():
        logf.seek(0); logf.truncate(); json.dump(log, logf, ensure_ascii=False, indent=1); logf.flush()

    rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=resolve_arm_virt_kernel(),
                           work_dir=args.work_dir or None, boot_timeout_s=args.boot_timeout,
                           readiness_wait_s=args.readiness_wait, enable_resource_closure=False,
                           max_closure_rounds=0)
    started = time.monotonic()

    def run(cmd, timeout=60.0, name=""):
        t0 = time.monotonic()
        try:
            rc, out = rt._run_guest(cmd, timeout=timeout)
        except Exception as exc:  # keep the transcript; report the failure
            rc, out = -1, f"HOST-ERROR {type(exc).__name__}: {str(exc)[:1500]}"
        rec = {"name": name, "cmd": cmd, "rc": rc, "out": out, "seconds": round(time.monotonic() - t0, 2),
               "host_time": time.strftime("%Y-%m-%d %H:%M:%S")}
        log["steps"].append(rec); flush()
        emit(f"### STEP {name!r} rc={rc} ({rec['seconds']}s)\n$ {cmd}\n{out}\n")
        return rc, out

    try:
        emit(f"### building initramfs + booting QEMU ... ({time.strftime('%H:%M:%S')})")
        info = rt.boot(spec, provenance)
        log["boot"] = info; flush()
        emit("### BOOT_DONE " + json.dumps({k: info.get(k) for k in (
            "boot_outcome", "arch", "bus_mode", "boot_s", "qemu_boot_s", "error_code", "readiness")}))
        try:
            log["qemu_cmd"] = " ".join(rt.vm._qemu_command()); flush()
            emit("### QEMU " + log["qemu_cmd"])
        except Exception as exc:
            emit(f"### (qemu cmdline not captured: {exc})")
        if args.script:
            for step in json.load(open(args.script)):
                run(step["cmd"], float(step.get("timeout", 60)), step.get("name", ""))
        if args.fifo:
            fd = os.open(args.fifo, os.O_RDONLY | os.O_NONBLOCK)
            buf = b""
            emit("### FIFO ready")
            while time.monotonic() - started < args.max_seconds:
                r, _, _ = select.select([fd], [], [], 1.0)
                if r:
                    chunk = os.read(fd, 65536)
                    if chunk:
                        buf += chunk
                    else:  # writer closed: reopen so select() waits for the next writer
                        os.close(fd)
                        fd = os.open(args.fifo, os.O_RDONLY | os.O_NONBLOCK)
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    cmd = line.decode("utf-8", "replace").strip()
                    if not cmd or cmd.startswith("#"):
                        continue
                    if cmd == "CLOSE":
                        raise SystemExit(0)
                    run(cmd, 120.0)
            emit("### FIFO max-seconds reached")
    except SystemExit:
        pass
    except BaseException as exc:
        log["error"] = f"{type(exc).__name__}: {str(exc)[:2000]}"; flush()
        emit("### DRIVER_ERROR " + log["error"])
    finally:
        try:
            rt.close()
        except Exception as exc:
            emit(f"### close error {exc}")
        log["closed"] = True; flush(); logf.close()
        emit(f"### DRIVER_EXIT ({time.strftime('%H:%M:%S')})")
        if tr:
            tr.close()


if __name__ == "__main__":
    main()
