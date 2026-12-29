#!/usr/bin/env python3
"""B12-05 emulation verification: boot the D-Link DIR-878 (RU) 4.0.1 rootfs in full-system QEMU
(mipsel, IotAgentQemu live harness) and run the vendor's own d_firmware_check() on
official / tampered / forged / arbitrary images.  Writes emu.json next to this script.
"""
import dataclasses
import json
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import build_adapter_from_profile
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime
from experiments.mvp_guardrailed_harness.env_paths import resolve_kernel_mipsel

WORK = Path(__file__).resolve().parent
ROOTFS = WORK / "rootfs"
EXTRA = ("fwcheck_shim.so", "run_fwcheck.sh", "official.bin", "tampered.bin", "forged.bin", "forged_rootfs.bin",
         "arbitrary.bin")


class B1205Runtime(FamilyLiveRuntime):
    def _prepare_ro_verifier_files(self, shim_build_dir):
        files = super()._prepare_ro_verifier_files(shim_build_dir)
        for name in EXTRA:
            files[name] = WORK / name
        return files


def raw_http(port, method, path, timeout=15.0):
    req = f"{method} {path} HTTP/1.1\r\nHost: 192.168.0.1\r\nConnection: close\r\n\r\n".encode()
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    s.sendall(req)
    chunks = []
    while True:
        try:
            b = s.recv(65536)
        except socket.timeout:
            break
        if not b:
            break
        chunks.append(b)
    s.close()
    return b"".join(chunks)


def main():
    profile = discover_firmware_profile(ROOTFS, firmware_id="dir_878_mt7621at")
    # the auto-profiler does not know the vendor's civetweb-based "anweb" daemon
    profile = dataclasses.replace(profile, web_daemon="/usr/sbin/anweb", web_daemon_cmd="/usr/sbin/anweb")
    adapter, factory_kv = build_adapter_from_profile(profile, ROOTFS)
    adapter = dataclasses.replace(adapter, init_daemons=("/usr/bin/dmsc",))
    provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
    spec = BootProfileSpec(
        firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(ROOTFS),
        builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
        synth_kv={}, var_overlays={}, init_daemons=[], timeout_s=240,
    )
    out = {"rootfs": str(ROOTFS), "arch": profile.arch, "libc": list(profile.libc),
           "bus_mode": adapter.bus_mode, "web_daemon": adapter.web_daemon,
           "init_daemons": list(adapter.init_daemons), "kernel": str(resolve_kernel_mipsel())}
    rt = B1205Runtime(adapter, ROOTFS, kernel_path=resolve_kernel_mipsel(), boot_timeout_s=240,
                      readiness_wait_s=8, enable_resource_closure=False)
    try:
        info = rt.boot(spec, provenance)
        out["boot"] = info
        cmds = [
            ("env", "cat /proc/version; cat /proc/mtd 2>&1; ls /dev/mtd* 2>&1; ls -l /ro_verifier", 30),
            ("run", "sh /ro_verifier/run_fwcheck.sh", 180),
            ("harness_out", "cat /tmp/fwcheck.out", 30),
            ("syslog", "cat /tmp/syslog.log /tmp/syslogd.err 2>&1", 30),
            ("ps", "ps; netstat -ltn 2>/dev/null", 30),
        ]
        out["guest"] = []
        for name, cmd, timeout in cmds:
            t0 = time.monotonic()
            try:
                rc, text = rt._run_guest(cmd, timeout=timeout)
            except Exception as e:  # keep going, record the failure
                rc, text = -1, f"{type(e).__name__}: {e}"
            out["guest"].append({"name": name, "cmd": cmd, "rc": rc, "seconds": round(time.monotonic() - t0, 1),
                                 "output": text})
        out["http"] = []
        port = info.get("host_port")
        if port:
            for method, path in (("GET", "/"), ("GET", "/fwupgrade?action=upgrade")):
                try:
                    resp = raw_http(port, method, path)
                    out["http"].append({"probe": f"{method} {path}", "bytes": len(resp),
                                        "head": resp[:600].decode("latin1", "replace")})
                except Exception as e:
                    out["http"].append({"probe": f"{method} {path}", "error": f"{type(e).__name__}: {e}"})
    finally:
        try:
            rt.close()
        except Exception as e:
            out["close_error"] = f"{type(e).__name__}: {e}"
    (WORK / "emu.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
