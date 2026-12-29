#!/usr/bin/env python3
"""Boot the Netis NC21 rootfs once in the live QEMU harness and run command groups read from a file.

usage: vm_session.py <rootfs> <cmdfile> <transcript> [share_dir]
Each paragraph (blank-line separated) of <cmdfile> is ONE guest command (may be several lines,
each line <= 180 bytes: serial console limit). Lines starting with '## ' are titles.
Nothing touches a real device: everything runs inside the throw-away VM.
"""
import http.server, json, socket, sys, threading, time
from pathlib import Path

sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from experiments.mvp_guardrailed_harness.run_dcal37_emulation_benchmark import (  # noqa: E402
    build_adapter_from_profile, discover_companion_init_daemons,
)
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile  # noqa: E402
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry  # noqa: E402
from experiments.mvp_guardrailed_harness.family_live_backend import FamilyLiveRuntime  # noqa: E402
from experiments.mvp_guardrailed_harness.env_paths import resolve_kernel_mipsel  # noqa: E402


class Runtime:
    """thin wrapper: boot once, log every guest command + raw output to the transcript"""

    def __init__(self, rootfs, transcript, share=None, port_var="PORT"):
        self.log_f = open(transcript, "a")
        self.n = 0
        self.srv = None
        self.port = 0
        if share:
            class Quiet(http.server.SimpleHTTPRequestHandler):
                def log_message(self, *a):
                    pass
            self.srv = http.server.ThreadingHTTPServer(
                ("127.0.0.1", 0), lambda *a, **k: Quiet(*a, directory=share, **k))
            threading.Thread(target=self.srv.serve_forever, daemon=True).start()
            self.port = self.srv.server_address[1]
        rootfs = Path(rootfs).resolve()
        profile = discover_firmware_profile(rootfs, firmware_id=rootfs.name)
        adapter, factory_kv = build_adapter_from_profile(profile, rootfs)
        provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
        spec = BootProfileSpec(
            firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
            builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
            synth_kv={}, var_overlays={}, init_daemons=discover_companion_init_daemons(profile, rootfs),
            timeout_s=150.0)
        self.rt = FamilyLiveRuntime(adapter, rootfs, kernel_path=resolve_kernel_mipsel(), boot_timeout_s=150.0,
                                    readiness_wait_s=20.0, enable_resource_closure=True, max_closure_rounds=2)
        t0 = time.time()
        self.info = self.rt.boot(spec, provenance)
        self.hp = self.info["host_port"]
        self.log("boot: outcome=%s boot_s=%s host_port=%s port_forwards=%s readiness=%s (%.1fs wall)" % (
            self.info.get("boot_outcome"), self.info.get("boot_s"), self.hp, self.info.get("port_forwards"),
            self.info.get("readiness"), time.time() - t0))
        self.arch = profile.arch

    def log(self, s=""):
        print(s, flush=True)
        self.log_f.write(s + "\n")
        self.log_f.flush()

    def g(self, cmd, timeout=45.0, title="", subst=True):
        """run one (multi-line) guest command; $PORT is replaced by the file-server port"""
        if subst:
            cmd = cmd.replace("$PORT", str(self.port))
        self.n += 1
        self.log("\n### [guest %d] %s" % (self.n, title))
        self.log("$ " + cmd.replace("\n", "\n> "))
        try:
            rc, out = self.rt._run_guest(cmd, timeout=timeout)
            out = (out or "").strip()
            # drop the console echo of the command itself (may be wrapped by the tty)
            lines = out.splitlines()
            body = []
            skip = True
            joined = "".join(cmd.split())
            acc = ""
            for ln in lines:
                if skip:
                    acc += ln.replace(" ", "")
                    if len(acc) >= len(joined):
                        skip = False
                        rest = acc[len(joined):]
                        if rest:
                            body.append(rest)
                    continue
                body.append(ln)
            out = "\n".join(body).strip()
            self.log(out)
            self.log("[rc=%d]" % rc)
            return rc, out
        except Exception as e:
            self.log("[EXCEPTION] %s: %s" % (type(e).__name__, str(e)[:600]))
            return -999, ""

    def http(self, method, path, headers=None, body=None, timeout=60.0, title=""):
        hdrs = {"Host": "192.168.0.1", "Connection": "close"}
        if headers:
            hdrs.update(headers)
        raw = body.encode("latin1") if isinstance(body, str) else (body or b"")
        if body is not None:
            hdrs.setdefault("Content-Length", str(len(raw)))
        req = (f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n").encode("latin1")
        self.n += 1
        self.log("\n### [host %d] %s" % (self.n, title))
        self.log("$ curl -s http://127.0.0.1:%d%s%s" % (self.hp, path, (" -d '%s'" % body[:300]) if isinstance(body, str) and body else ""))
        s = socket.create_connection(("127.0.0.1", self.hp), timeout=timeout)
        s.sendall(req + raw)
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
        resp = b"".join(chunks).decode("latin1")
        self.log(resp if len(resp) <= 1600 else resp[:1600] + "\n... (%d bytes total)" % len(resp))
        return resp

    def ubus(self, sid, obj, fun, params, idx=1, title=""):
        body = json.dumps({"jsonrpc": "2.0", "id": idx, "method": "call", "params": [sid, obj, fun, params]})
        resp = self.http("POST", "/ubus", {"Content-Type": "application/json"}, body, title=title or ("POST /ubus (jsonrpc call) %s.%s sid=%s" % (obj, fun, sid)))
        head, _, payload = resp.partition("\r\n\r\n")
        if "chunked" in head.lower():
            body, rest = b"", payload
            while True:
                line, _, rest = rest.partition("\r\n")
                try:
                    n = int(line.split(";")[0], 16)
                except ValueError:
                    break
                if n == 0:
                    break
                body += rest[:n].encode("latin1")
                rest = rest[n + 2:]
            payload = body.decode("latin1")
        try:
            return json.loads(payload)
        except Exception:
            return {"raw": resp}

    def close(self):
        try:
            self.rt.close()
            self.log("vm closed")
        except Exception as e:
            self.log("close error: %s" % e)
        if self.srv:
            self.srv.shutdown()
        self.log_f.close()


if __name__ == "__main__":
    rootfs, cmdfile, transcript = sys.argv[1:4]
    share = sys.argv[4] if len(sys.argv) > 4 else None
    groups, cur, title = [], [], ""
    for line in open(cmdfile).read().splitlines():
        if line.startswith("## "):
            continue
        if not line.strip():
            if cur:
                groups.append((title, "\n".join(cur)))
                cur, title = [], ""
            continue
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        cur.append(line)
    if cur:
        groups.append((title, "\n".join(cur)))
    rt = Runtime(rootfs, transcript, share)
    try:
        for title, cmd in groups:
            to = 240.0 if "wget" in cmd else 60.0
            rt.g(cmd, timeout=to, title=title)
    finally:
        rt.close()
