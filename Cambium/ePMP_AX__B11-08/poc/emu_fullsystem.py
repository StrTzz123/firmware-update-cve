#!/usr/bin/env python3
"""Full-system QEMU PoC for the Cambium ePMP AX 5.6.0 firmware-update chain (B11-08).

Boots the vendor rootfs (OpenWrt Chaos Calmer 15.05.1 base, ARM soft-float, musl) once with the
IotAgentQemu live harness (qemu-system-arm virt, kernel 6.1 armmp) and runs the device's own
update tools inside the guest:

  1. /usr/sbin/sw-upgrader -t <forged recovery image>   -> the DSA-verified chain REJECTS it
  2. /usr/sbin/sw-upgrader -t <stock vendor image>      -> the same chain accepts the vendor image
  3. /sbin/sysupgrade --test <forged "ubi" image>       -> LuCI flash path: structure check only

Every guest command and its raw console output are written to a JSON log (--out).  `reboot` and
`mtd` are replaced by stand-ins that only print their arguments; nothing is flashed.

    export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
    cd ~/IotAgentQemu
    ~/.conda/envs/iotverify/bin/python emu_fullsystem.py --rootfs <rootfs> \
        --forged-recovery forged_recovery.img --forged-sysupgrade forged_sysupgrade.img \
        --stock ePMP-AX-v5.6.0.img --out emu_fullsystem.json
"""
import argparse
import functools
import hashlib
import http.server
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
sys.path.insert(0, "/home/tangzhizhuo/FirmwareUpdateAudit/tools/emu")
import emu_boot_probe as E  # noqa: E402
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import (  # noqa: E402
    build_adapter_from_profile, discover_companion_init_daemons)
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile  # noqa: E402
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry  # noqa: E402
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime  # noqa: E402

HOST_IN_GUEST = "192.168.0.2"     # slirp: host side of the guest subnet 192.168.0.0/24


def serve(directory):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--forged-recovery", required=True)
    ap.add_argument("--forged-sysupgrade", required=True)
    ap.add_argument("--stock", required=True)
    ap.add_argument("--tampered", default="", help="stock layout with a flipped rootfs byte (optional)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--boot-timeout", type=float, default=180.0)
    ap.add_argument("--with-stock", action="store_true", help="also transfer and test the 48 MB stock image")
    a = ap.parse_args()

    rootfs = Path(a.rootfs).resolve()
    www = Path(a.out).resolve().parent / "www"
    www.mkdir(exist_ok=True)
    for link, src in (("forged_recovery.img", a.forged_recovery), ("forged_sysupgrade.img", a.forged_sysupgrade),
                      ("stock.img", a.stock), ("tampered.img", a.tampered)):
        if not src:
            continue
        dst = www / link
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.symlink_to(Path(src).resolve())
    httpd, port = serve(www)
    log = {"poc": "B11-08 emu_fullsystem", "date": time.strftime("%Y-%m-%d %H:%M:%S"), "rootfs": str(rootfs),
           "inputs": {Path(s).name: {"size": Path(s).stat().st_size,
                                     "sha256": hashlib.sha256(Path(s).read_bytes()).hexdigest()}
                      for s in (a.forged_recovery, a.forged_sysupgrade, a.stock)},
           "steps": []}
    t0 = time.time()

    def step(**rec):
        rec["t"] = round(time.time() - t0, 2)
        log["steps"].append(rec)
        print(json.dumps(rec, ensure_ascii=False)[:200], flush=True)

    profile = discover_firmware_profile(rootfs, firmware_id=rootfs.name)
    kernel = E.kernel_for(profile.arch)
    adapter, factory_kv = E.build_adapter_from_profile(profile, rootfs)
    prov = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
    spec = BootProfileSpec(firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
                           builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
                           synth_kv={}, var_overlays={}, init_daemons=discover_companion_init_daemons(profile, rootfs),
                           timeout_s=a.boot_timeout)
    rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=kernel, boot_timeout_s=a.boot_timeout,
                           readiness_wait_s=20.0, enable_resource_closure=True, max_closure_rounds=2)
    try:
        info = rt.boot(spec, prov)
        log["boot"] = {k: info.get(k) for k in ("boot_outcome", "ok", "host_port", "port_forwards", "readiness", "boot_s")}
        log["kernel"] = str(kernel)
        log["qemu_command"] = " ".join(rt.vm._qemu_command())
        step(kind="boot", **log["boot"])
        if not info.get("ok"):
            raise RuntimeError("boot did not reach a ready web server")
        raw = E.raw_http(info["host_port"], "GET", "/")
        head = raw.split(b"\r\n\r\n", 1)[0].decode("latin1", "replace")
        step(kind="http", name="GET / (live vendor web server)", status=head.split("\r\n")[0],
             server=[l for l in head.split("\r\n") if l.lower().startswith("server:")],
             body_bytes=len(raw),
             title=raw[raw.find(b"<title>"):raw.find(b"</title>")].decode("latin1", "replace") if b"<title>" in raw else "")

        def guest(name, cmd, timeout=90.0):
            if len(cmd) > 178:            # serial console limit of the harness: 180 bytes per line
                raise RuntimeError("guest command too long (%d): %s" % (len(cmd), cmd))
            rc, out = rt._run_guest(cmd, timeout=timeout)
            step(kind="guest", name=name, cmd=cmd, rc=rc, out=out)
            return rc, out

        base = "http://%s:%d/" % (HOST_IN_GUEST, port)
        guest("guest_facts", "uname -m; grep -e DISTRIB_RELEASE -e DISTRIB_DESCRIPTION /etc/openwrt_release")
        guest("guest_memory_and_tools", "grep -e MemTotal -e MemAvailable /proc/meminfo; ls -l /usr/sbin/sw-upgrader /sbin/sysupgrade")
        # reboot / mtd stand-ins: only print their arguments, nothing is flashed or rebooted
        guest("reboot_stand_in", "mkdir -p /tmp/fb; echo '#!/bin/sh' > /tmp/fb/reboot; "
                                 "echo 'echo [stand-in] $0 $*' >> /tmp/fb/reboot; chmod 755 /tmp/fb/reboot")
        guest("mtd_stand_in", "cp /tmp/fb/reboot /tmp/fb/mtd; ls -l /tmp/fb")
        guest("get_forged_recovery", "cd /tmp; curl -s -m 60 -o forged_recovery.img %sforged_recovery.img; ls -l forged_recovery.img" % base)
        guest("get_forged_sysupgrade", "cd /tmp; curl -s -m 60 -o forged_sysupgrade.img %sforged_sysupgrade.img; ls -l forged_sysupgrade.img" % base)
        guest("sha256_in_guest", "sha256sum /tmp/forged_recovery.img /tmp/forged_sysupgrade.img")
        guest("sw_upgrader_usage", "/usr/sbin/sw-upgrader -h 2>&1 | head -6")
        guest("sw_upgrader_test_forged", "PATH=/tmp/fb:$PATH /usr/sbin/sw-upgrader -t /tmp/forged_recovery.img; echo \"rc=$?\"")
        guest("sysupgrade_path_has_no_signature_code",
              "grep -c -e signature -e dgst -e sw-upgrader -e openssl /lib/upgrade/platform.sh /sbin/sysupgrade /lib/upgrade/common.sh")
        guest("sysupgrade_test_forged_ubi", "PATH=/tmp/fb:$PATH /sbin/sysupgrade --test /tmp/forged_sysupgrade.img; echo \"rc=$?\"")
        guest("sysupgrade_test_no_mandatory_section", "PATH=/tmp/fb:$PATH /sbin/sysupgrade --test /tmp/forged_recovery.img; echo \"rc=$?\"")
        guest("dumpimage_debug", "dumpimage -l /tmp/forged_sysupgrade.img 2>&1 | head -8; "
                                 "dumpimage -i /tmp/forged_sysupgrade.img -o /tmp/x.bin -T flat_dt -p 0 ubi-evil; echo \"rc=$?\"; ls -l /tmp/x.bin")
        guest("platform_check_image_direct", "PATH=/tmp/fb:$PATH sh -c '. /lib/upgrade/platform.sh; platform_check_image /tmp/forged_sysupgrade.img; echo rc=$?'")
        if a.with_stock:
            guest("get_stock", "cd /tmp; curl -s -m 600 -o stock.img %sstock.img; ls -l stock.img" % base, 900.0)
            guest("drop_forged_copies", "rm -f /tmp/forged_recovery.img /tmp/forged_sysupgrade.img; df -k /tmp | tail -1")
            guest("sha256_stock_in_guest", "sha256sum /tmp/stock.img", 300.0)
            guest("sw_upgrader_test_stock", "PATH=/tmp/fb:$PATH /usr/sbin/sw-upgrader -t /tmp/stock.img; echo \"rc=$?\"", 900.0)
            if a.tampered:
                guest("get_tampered", "cd /tmp; rm -f stock.img; curl -s -m 600 -o tampered.img %stampered.img; ls -l tampered.img" % base, 900.0)
                guest("sw_upgrader_test_tampered", "PATH=/tmp/fb:$PATH /usr/sbin/sw-upgrader -t /tmp/tampered.img; echo \"rc=$?\"", 900.0)
    except Exception as exc:  # keep the log even when a step fails
        log["error"] = "%s: %s" % (type(exc).__name__, exc)
        print("ERROR", log["error"], flush=True)
    finally:
        httpd.shutdown()
        try:
            rt.close()
            log["closed"] = True
        except Exception as exc:
            log["close_error"] = str(exc)
        Path(a.out).write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n")
        print("log written:", a.out, "steps:", len(log["steps"]))
    sys.exit(1 if log.get("error") else 0)


if __name__ == "__main__":
    main()
