#!/usr/bin/env python3
"""Boot an unpacked firmware rootfs in the IotAgentQemu live QEMU harness and send HTTP probes.

Usage:
  ~/.conda/envs/iotverify/bin/python emu_boot_probe.py --rootfs <rootfs_dir> \
      [--probe "GET /"] [--probe "POST /goform/telnet"] [--probe-file req.json] [--json out.json]

--probe format: "METHOD /path" optionally with headers/body via --probe-file JSON list:
   [{"method":"POST","path":"/goform/telnet","headers":{"Cookie":"password=..."},"body":"..."}]

Prints JSON: {arch, bus_mode, web_daemon, outcome, host_port, port_forwards, readiness, probes:[...]}
"""
import argparse, json, os, socket, sys, time
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")

from pathlib import Path
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import (
    build_adapter_from_profile, discover_companion_init_daemons,
)
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime
from experiments.mvp_guardrailed_harness.env_paths import (
    resolve_kernel_mipsel, resolve_kernel_mipseb, resolve_arm_virt_kernel,
)


def kernel_for(arch):
    if arch == "mipsel": return resolve_kernel_mipsel()
    if arch == "mipseb": return resolve_kernel_mipseb()
    if arch in ("armel", "armhf"):
        try: return resolve_arm_virt_kernel()
        except FileNotFoundError: return None
    return None


def raw_http(port, method, path, headers=None, body=None, timeout=15.0):
    """Minimal raw HTTP/1.1 client over TCP (returns status line + headers + body)."""
    hdrs = {"Host": "192.168.0.1", "Connection": "close"}
    if headers: hdrs.update(headers)
    if body is not None and "Content-Length" not in hdrs:
        hdrs["Content-Length"] = str(len(body.encode() if isinstance(body, str) else body))
    req = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n"
    data = req.encode() + (body.encode() if isinstance(body, str) else (body or b""))
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    s.sendall(data)
    chunks = []
    while True:
        try:
            b = s.recv(65536)
        except socket.timeout:
            break
        if not b: break
        chunks.append(b)
    s.close()
    return b"".join(chunks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--probe", action="append", default=[])
    ap.add_argument("--probe-file", default="")
    ap.add_argument("--json", default="")
    ap.add_argument("--boot-timeout", type=float, default=120.0)
    ap.add_argument("--readiness-wait", type=float, default=15.0)
    ap.add_argument("--max-body", type=int, default=1200)
    args = ap.parse_args()

    rootfs = Path(args.rootfs).resolve()
    probes = []
    for p in args.probe:
        parts = p.split(" ", 1)
        probes.append({"method": parts[0], "path": parts[1] if len(parts) > 1 else "/"})
    if args.probe_file:
        probes.extend(json.load(open(args.probe_file)))

    profile = discover_firmware_profile(rootfs, firmware_id=rootfs.name)
    out = {"rootfs": str(rootfs), "arch": profile.arch, "libc": list(profile.libc),
           "bus_mode": profile.bus_mode, "web_daemon": profile.web_daemon,
           "supported_by_substrate": profile.supported_by_substrate}
    if not profile.supported_by_substrate:
        out["outcome"] = "UnsupportedArch"; print(json.dumps(out, ensure_ascii=False, indent=1)); return 1
    if not profile.web_daemon:
        out["outcome"] = "NoWebDaemon"; print(json.dumps(out, ensure_ascii=False, indent=1)); return 1
    kernel = kernel_for(profile.arch)
    if not kernel or not Path(kernel).is_file():
        out["outcome"] = "KernelMissing"; print(json.dumps(out, ensure_ascii=False, indent=1)); return 1

    adapter, factory_kv = build_adapter_from_profile(profile, rootfs)
    provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
    spec = BootProfileSpec(
        firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
        builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
        synth_kv={}, var_overlays={}, init_daemons=discover_companion_init_daemons(profile, rootfs),
        timeout_s=args.boot_timeout,
    )
    rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=kernel, boot_timeout_s=args.boot_timeout,
                           readiness_wait_s=args.readiness_wait, enable_resource_closure=True, max_closure_rounds=2)
    try:
        info = rt.boot(spec, provenance)
        out["outcome"] = info.get("boot_outcome"); out["ok"] = info.get("ok")
        out["host_port"] = info.get("host_port"); out["port_forwards"] = info.get("port_forwards")
        out["readiness"] = info.get("readiness"); out["boot_s"] = info.get("boot_s")
        results = []
        for pr in probes:
            try:
                resp = raw_http(info["host_port"], pr.get("method", "GET"), pr.get("path", "/"),
                                pr.get("headers"), pr.get("body"))
                results.append({"probe": pr, "resp_head": resp[:args.max_body].decode("latin1", "replace"),
                                "resp_bytes": len(resp)})
            except Exception as e:
                results.append({"probe": pr, "error": f"{type(e).__name__}: {e}"})
        out["probes"] = results
    finally:
        try: rt.close()
        except Exception: pass
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if args.json: open(args.json, "w").write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
