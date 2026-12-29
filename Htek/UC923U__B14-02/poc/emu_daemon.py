#!/usr/bin/env python3
"""Persistent harness driver: boot the UC923U rootfs once, then execute JSON steps dropped into <ctl>/cmd.

Step kinds: {"kind":"guest","cmd":"...","timeout":45} | {"kind":"http",...} | {"kind":"http_retry",...}
            {"kind":"sleep","s":1} | {"kind":"shutdown"}
Results are written to <ctl>/out/<n>.json ; status in <ctl>/status.json
"""
import sys, json, time, socket, os, dataclasses, traceback
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from pathlib import Path
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import build_adapter_from_profile
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime
from experiments.mvp_guardrailed_harness.env_paths import resolve_kernel_mipsel

rootfs = Path(sys.argv[1]).resolve()
work = Path(sys.argv[2])
ctl = Path(sys.argv[3])
cmd_dir, out_dir = ctl / "cmd", ctl / "out"
cmd_dir.mkdir(parents=True, exist_ok=True); out_dir.mkdir(parents=True, exist_ok=True)
for stale in list(cmd_dir.glob("*.json")): stale.unlink()

def raw_http(port, method, path, headers=None, body=None, timeout=15.0):
    hdrs = {"Host": "192.168.0.1", "Connection": "close"}
    if headers: hdrs.update(headers)
    if body is not None and "Content-Length" not in hdrs:
        hdrs["Content-Length"] = str(len(body))
    req = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n"
    data = req.encode() + (body.encode() if isinstance(body, str) else (body or b""))
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    s.settimeout(timeout)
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

def status(state, **kw):
    rec = {"state": state, "t": time.time(), **kw}
    (ctl / "status.json").write_text(json.dumps(rec, default=str))
    print("STATUS", json.dumps(rec, default=str)[:400], flush=True)

profile = discover_firmware_profile(rootfs, firmware_id="htek_uc923u")
profile = dataclasses.replace(profile, web_daemon="/bin/true", web_daemon_cmd="/bin/true")
adapter, factory_kv = build_adapter_from_profile(profile, rootfs)
provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
spec = BootProfileSpec(firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
                       builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
                       synth_kv={}, var_overlays={}, init_daemons=[], timeout_s=300)
rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=resolve_kernel_mipsel(), work_dir=work,
                       boot_timeout_s=300, readiness_wait_s=2.0, enable_resource_closure=False)
port = None
try:
    info = rt.boot(spec, provenance)
    port = info.get("host_port")
    status("booted", arch=info.get("arch"), host_port=port, port_forwards=info.get("port_forwards"),
           boot_s=info.get("boot_s"), profile={"arch": profile.arch, "libc": list(profile.libc), "bus_mode": profile.bus_mode})
    last = time.time()
    running = True
    while running:
        files = sorted(cmd_dir.glob("*.json"))
        if not files:
            if time.time() - last > 1500:
                status("idle_timeout"); break
            time.sleep(0.2); continue
        last = time.time()
        for f in files:
            name = f.name
            try:
                st = json.loads(f.read_text())
            except Exception as e:
                st = {"kind": "error", "msg": str(e)}
            f.unlink()
            res = {"cmd": st, "t": time.time()}
            try:
                k = st.get("kind")
                if k == "guest":
                    rc, o = rt._run_guest(st["cmd"], timeout=float(st.get("timeout", 45.0)))
                    res.update(rc=rc, out=o)
                elif k == "sleep":
                    time.sleep(float(st["s"]))
                elif k == "http":
                    t0 = time.time()
                    resp = raw_http(port, st.get("method", "GET"), st["path"], st.get("headers"), st.get("body"),
                                    timeout=float(st.get("timeout", 15.0)))
                    res.update(resp=resp[: int(st.get("max", 1500))].decode("latin1", "replace"), bytes=len(resp),
                               elapsed=round(time.time() - t0, 3))
                elif k == "http_retry":
                    tries = int(st.get("tries", 20)); interval = float(st.get("interval", 0.3))
                    attempts = []; got = b""
                    for i in range(tries):
                        t0 = time.time()
                        try:
                            got = raw_http(port, st.get("method", "GET"), st["path"], st.get("headers"), st.get("body"),
                                           timeout=float(st.get("timeout", 2.0)))
                            attempts.append({"i": i, "bytes": len(got), "dt": round(time.time() - t0, 3)})
                            if got: break
                        except Exception as e:
                            attempts.append({"i": i, "error": f"{type(e).__name__}: {e}", "dt": round(time.time() - t0, 3)})
                        time.sleep(interval)
                    res.update(resp=got[: int(st.get("max", 1500))].decode("latin1", "replace"), bytes=len(got),
                               try_index=(attempts[-1]["i"] if attempts else None), attempts=attempts)
                elif k == "shutdown":
                    running = False
            except Exception as e:
                res.update(error=f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-1500:])
            (out_dir / name).write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
            print("DONE", name, json.dumps(res, default=str)[:300], flush=True)
finally:
    try:
        rt.close()
    except Exception as e:
        print("close error", e, flush=True)
    status("closed")
