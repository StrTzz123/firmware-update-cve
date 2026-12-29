#!/usr/bin/env python3
"""Boot the vendor rootfs once in the IotAgentQemu harness, run an ordered list of steps
(guest shell command or raw HTTP probe), dump everything as JSON, then close the VM.

  emu_drive.py --rootfs ROOT --steps steps.json [--json out.json]
steps.json: [{"label": "...", "cmd": "<guest shell command>"},
             {"label": "...", "http": {"method","path","headers","body","timeout"}}]
"""
import argparse, json, sys, time
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
sys.path.insert(0, "/home/tangzhizhuo/FirmwareUpdateAudit/tools/emu")
from pathlib import Path
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import (
    build_adapter_from_profile, discover_companion_init_daemons,
)
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime
from experiments.mvp_guardrailed_harness.env_paths import resolve_kernel_mipseb
from emu_boot_probe import raw_http


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--steps", required=True)
    ap.add_argument("--json", default="")
    ap.add_argument("--boot-timeout", type=float, default=120.0)
    ap.add_argument("--readiness-wait", type=float, default=10.0)
    ap.add_argument("--cmd-timeout", type=float, default=30.0)
    args = ap.parse_args()
    rootfs = Path(args.rootfs).resolve()
    profile = discover_firmware_profile(rootfs, firmware_id=rootfs.name)
    out = {"rootfs": str(rootfs), "arch": profile.arch, "libc": list(profile.libc),
           "bus_mode": profile.bus_mode, "web_daemon": profile.web_daemon}
    adapter, factory_kv = build_adapter_from_profile(profile, rootfs)
    provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
    spec = BootProfileSpec(
        firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
        builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
        synth_kv={}, var_overlays={}, init_daemons=discover_companion_init_daemons(profile, rootfs),
        timeout_s=args.boot_timeout,
    )
    rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=resolve_kernel_mipseb(),
                           boot_timeout_s=args.boot_timeout, readiness_wait_s=args.readiness_wait,
                           enable_resource_closure=True, max_closure_rounds=2)
    try:
        info = rt.boot(spec, provenance)
        out["boot"] = {k: info.get(k) for k in ("ok", "boot_outcome", "boot_s", "host_port", "port_forwards",
                                                 "readiness", "daemons_failed_count", "shims_failed")}
        out["closure_ledger"] = info.get("resource_closure_ledger")
        results = []
        for st in json.load(open(args.steps, encoding="utf-8")):
            label = st.get("label", "")
            if "cmd" in st:
                try:
                    rc, text = rt._run_guest(st["cmd"], timeout=args.cmd_timeout)
                except Exception as e:
                    rc, text = -1, "%s: %s" % (type(e).__name__, e)
                results.append({"label": label, "cmd": st["cmd"], "rc": rc, "out": text[-6000:]})
            else:
                pr = st["http"]
                t0 = time.time()
                try:
                    resp = raw_http(info["host_port"], pr.get("method", "GET"), pr.get("path", "/"),
                                    pr.get("headers"), pr.get("body"), timeout=pr.get("timeout", 20.0))
                    results.append({"label": label, "probe": pr, "elapsed_s": round(time.time() - t0, 2),
                                    "resp_bytes": len(resp), "resp": resp[:6000].decode("latin1", "replace")})
                except Exception as e:
                    results.append({"label": label, "probe": pr, "elapsed_s": round(time.time() - t0, 2),
                                    "error": "%s: %s" % (type(e).__name__, e)})
        out["steps"] = results
    finally:
        try:
            rt.close()
        except Exception as e:
            out["close_error"] = "%s: %s" % (type(e).__name__, e)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if args.json:
        open(args.json, "w", encoding="utf-8").write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
