#!/usr/bin/env python3
"""B12-17 emulation driver.

Boots the unpacked NB3800 rootfs in the IotAgentQemu live QEMU harness (full-system,
armhf), forwards guest tcp/22 and tcp/80 to host loopback, then exposes a tiny control
HTTP server on 127.0.0.1:
    GET  /status            -> boot info JSON
    POST /run   (body=cmd)  -> run one shell command in the guest (serial console)
    GET  /<file>            -> static file from --serve (the guest fetches it as
                               http://<host_ip>:<port>/<file> through QEMU user networking)
    POST /shutdown          -> close the VM and exit
The driver always closes the VM when it exits (including on timeout / exception).
"""
import argparse, http.server, json, os, sys, threading, time, traceback
from pathlib import Path

sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import (
    build_adapter_from_profile, discover_companion_init_daemons,
)
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime
from experiments.mvp_guardrailed_harness.env_paths import resolve_arm_virt_kernel

STATE = {"rt": None, "lock": threading.Lock(), "stop": threading.Event(), "log": None,
         "serve": None, "info": {}}


def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    print(line, flush=True)
    try:
        with open(STATE["log"], "a") as w:
            w.write(line + "\n")
    except Exception:
        pass


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "b1217drv"

    def log_message(self, fmt, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/status":
            self._send(200, json.dumps(STATE["info"]))
            return
        rel = p.lstrip("/")
        base = STATE["serve"].resolve()
        f = (base / rel).resolve()
        if not str(f).startswith(str(base) + os.sep) or not f.is_file():
            self._send(404, "not found", "text/plain")
            return
        self._send(200, f.read_bytes(), "application/octet-stream")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode("utf-8", "replace")
        if self.path.split("?")[0] == "/run":
            with STATE["lock"]:
                try:
                    rc, out = STATE["rt"]._run_guest(body, timeout=90.0)
                except Exception as e:
                    rc, out = -1, f"EXC {type(e).__name__}: {e}"
            log(f"RUN rc={rc} :: {body[:110]!r}")
            self._send(200, json.dumps({"rc": rc, "out": out}))
        elif self.path.split("?")[0] == "/shutdown":
            STATE["stop"].set()
            self._send(200, json.dumps({"ok": True}))
        else:
            self._send(404, "not found", "text/plain")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--serve", required=True)
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--max-seconds", type=float, default=1500)
    ap.add_argument("--boot-timeout", type=float, default=240)
    a = ap.parse_args()
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    STATE["log"] = str(work / "driver.log")
    STATE["serve"] = Path(a.serve)
    rootfs = Path(a.rootfs).resolve()
    profile = discover_firmware_profile(rootfs, firmware_id="B12_17")
    log(f"profile arch={profile.arch} libc={profile.libc} bus={profile.bus_mode}/{profile.bus_variant} "
        f"web={profile.web_daemon} cmd={profile.web_daemon_cmd!r} supported={profile.supported_by_substrate} "
        f"kv={profile.factory_kv_count}")
    adapter, factory_kv = build_adapter_from_profile(profile, rootfs)
    provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
    spec = BootProfileSpec(
        firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
        builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
        synth_kv={}, var_overlays={}, init_daemons=discover_companion_init_daemons(profile, rootfs),
        timeout_s=a.boot_timeout,
    )
    kernel = resolve_arm_virt_kernel()
    rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=kernel, work_dir=work / "run",
                           guest_ports=[22, 80], boot_timeout_s=a.boot_timeout, readiness_wait_s=8,
                           enable_resource_closure=False)
    STATE["rt"] = rt
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    ctl_port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    log(f"control server on 127.0.0.1:{ctl_port}")
    try:
        t0 = time.time()
        info = rt.boot(spec, provenance)
        gip = info.get("guest_ip") or "192.168.0.1"
        octs = gip.split(".")
        host_ip = ".".join(octs[:3] + ["3" if octs[3] == "2" else "2"])
        try:
            info["qemu_command"] = " ".join(rt.vm._qemu_command())
            info["qemu_pid"] = rt.vm.qemu_pid()
        except Exception as e:
            info["qemu_command"] = f"unavailable: {e}"
        info.update({"ctl_port": ctl_port, "guest_ip": gip, "host_ip": host_ip,
                     "kernel": str(kernel), "boot_wall_s": round(time.time() - t0, 1)})
        STATE["info"] = info
        (work / "boot.json").write_text(json.dumps(info, ensure_ascii=False, indent=1))
        log("BOOTED " + json.dumps({k: info.get(k) for k in ("boot_outcome", "ok", "host_port", "port_forwards", "guest_ip", "boot_s", "qemu_boot_s", "readiness", "shims_failed", "daemons_failed_count")}))
    except BaseException as e:
        log("BOOT FAILED: " + repr(e))
        log(traceback.format_exc())
        (work / "boot_failed.txt").write_text(traceback.format_exc())
        try:
            rt.close()
        except Exception:
            pass
        httpd.shutdown()
        return 2
    try:
        end = time.time() + a.max_seconds
        while not STATE["stop"].is_set() and time.time() < end:
            STATE["stop"].wait(2.0)
        log("stopping (timeout)" if not STATE["stop"].is_set() else "stopping (shutdown requested)")
    finally:
        try:
            rt.close()
        except Exception as e:
            log("close error: " + repr(e))
        httpd.shutdown()
        log("CLOSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
