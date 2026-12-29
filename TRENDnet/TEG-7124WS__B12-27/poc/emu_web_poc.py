#!/usr/bin/env python3
"""B12-27 Level-1 emulation (full-system QEMU, mipseb malta): boot the TEG-7124WS rootfs with the
IotAgentQemu live harness and run the vendor's real firmware-update validation chain on a forged image.

Everything printed here is captured verbatim from the guest console / host sockets."""
import sys, os, json, time, socket, argparse, hashlib, threading, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, "/home/tangzhizhuo/IotAgentQemu")
from pathlib import Path
from experiments.mvp_guardrailed_harness import family_live_backend as flb
from experiments.mvp_guardrailed_harness.resource_closure import discover_firmware_profile
from experiments.mvp_guardrailed_harness.family_adapter import FirmwareFamilyAdapter, ReadinessProbe
from experiments.mvp_guardrailed_harness.vm_substrate import extract_factory_kv
from experiments.mvp_guardrailed_harness.contracts import BootProfileSpec, KvOrigin, KvProvenanceEntry
from experiments.mvp_guardrailed_harness.env_paths import resolve_kernel_mipseb

ap = argparse.ArgumentParser()
ap.add_argument("--rootfs", required=True)
ap.add_argument("--work", required=True)
ap.add_argument("--forged", required=True)
ap.add_argument("--vendor-imag", required=True)
ap.add_argument("--log", required=True)
ap.add_argument("--boot-timeout", type=float, default=420.0)
args = ap.parse_args()

rootfs = Path(args.rootfs).resolve()
work = Path(args.work).resolve()
work.mkdir(parents=True, exist_ok=True)
TR = open(args.log + ".txt", "w", buffering=1)
JL = open(args.log + ".jsonl", "w", buffering=1)
T0 = time.time()

def say(msg):
    line = "[%7.1fs] %s" % (time.time() - T0, msg)
    print(line, flush=True)
    TR.write(line + "\n")

def rec(kind, **kw):
    JL.write(json.dumps({"t": round(time.time() - T0, 1), "kind": kind, **kw}, ensure_ascii=False) + "\n")

_orig_make_substrate = flb.make_substrate
def _make_substrate(*a, **k):
    k["memory_mb"] = 512
    return _orig_make_substrate(*a, **k)
flb.make_substrate = _make_substrate

FILES = {}
def load_files():
    forged = open(args.forged, "rb").read()
    bad = bytearray(forged); bad[64 + 4096] ^= 0x01
    FILES["/forged.imag"] = forged
    FILES["/bad.imag"] = bytes(bad)
    FILES["/v.imag"] = open(args.vendor_imag, "rb").read()

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def do_GET(self):
        data = FILES.get(self.path)
        if data is None:
            self.send_error(404); return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        say(f"HOST-HTTP: served {self.path} ({len(data)} bytes) to {self.client_address[0]}")
    def log_message(self, *a):
        pass

def http(port, method, path, headers=None, body=b"", timeout=120.0, label=""):
    hdrs = {"Host": "192.168.0.1", "Connection": "close"}
    if headers: hdrs.update(headers)
    hdrs["Content-Length"] = str(len(body))
    req = (f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n").encode()
    t = time.time()
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        s.settimeout(timeout)
        s.sendall(req)
        if body:
            s.sendall(body)
        chunks = []
        while True:
            b = s.recv(65536)
            if not b: break
            chunks.append(b)
        s.close()
        resp = b"".join(chunks)
        head = resp[:1200].decode("latin1")
        say(f"HTTP {label}: {method} {path} -> {len(resp)} bytes in {time.time()-t:.1f}s")
        say("    " + head[:900].replace("\r\n", "\n    ").replace("\n    \n", "\n    "))
        rec("http", label=label, method=method, path=path, request_headers=hdrs, body_bytes=len(body),
            resp_bytes=len(resp), resp_head=head, secs=round(time.time() - t, 1))
        return resp
    except Exception as e:
        say(f"HTTP {label}: {method} {path} FAILED: {type(e).__name__}: {e}")
        rec("http_error", label=label, method=method, path=path, error=f"{type(e).__name__}: {e}")
        return b""

profile = discover_firmware_profile(rootfs, firmware_id="B12-27")
adapter = FirmwareFamilyAdapter(
    family_id="auto_b12_27", vendor="trendnet", arch=profile.arch, bus_mode="cfm",
    factory_kv_extractor=extract_factory_kv,
    web_daemon="/bin/uhttpd -p 8000 -h /www -u /api -a b -X d",   # verbatim from rootfs/etc/rc:258
    init_daemons=("/bin/ubusd",),                                 # verbatim from rootfs/etc/rc:250-252
    default_builtin_shims=("guest_kv_busd_cfm",),
    readiness_probe=ReadinessProbe(port=8000, path="/", min_body_bytes=32),
)
factory_kv = extract_factory_kv(rootfs)
provenance = {k: KvProvenanceEntry(key=k, value=v, origin=KvOrigin.FACTORY) for k, v in factory_kv.items()}
spec = BootProfileSpec(
    firmware_id=adapter.family_id, arch=adapter.arch, rootfs_path=str(rootfs),
    builtin_shim_ids=list(adapter.default_builtin_shims), factory_kv=factory_kv,
    synth_kv={}, var_overlays={}, init_daemons=list(adapter.init_daemons), timeout_s=args.boot_timeout,
)
rt = None
srv = None
try:
    load_files()
    for k, v in FILES.items():
        say(f"host fixture {k}: {len(v)} bytes md5 {hashlib.md5(v).hexdigest()}")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv_port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    say(f"host HTTP fixture listening on 127.0.0.1:{srv_port} (guest reaches it as 192.168.0.2:{srv_port})")

    kernel = resolve_kernel_mipseb()
    say(f"kernel={kernel} rootfs={rootfs} arch={adapter.arch} web_daemon='{adapter.web_daemon}'")
    rt = flb.FamilyLiveRuntime(adapter, rootfs, kernel_path=kernel, work_dir=work, guest_ports=[8000],
                               boot_timeout_s=args.boot_timeout, readiness_wait_s=25.0,
                               enable_resource_closure=False)
    info = rt.boot(spec, provenance)
    say("boot info: " + json.dumps({k: info.get(k) for k in ("ok", "boot_outcome", "arch", "boot_s", "qemu_boot_s",
        "host_port", "port_forwards", "readiness", "daemons_failed_count", "shims_failed")}, ensure_ascii=False))
    rec("boot", **{k: (str(v) if not isinstance(v, (int, float, bool, list, dict, type(None))) else v)
                   for k, v in info.items()})
    hp = info.get("host_port")
    try:
        say("qemu argv: " + " ".join(rt.vm._qemu_command()))
    except Exception as e:
        say("qemu argv unavailable: %r" % e)

    def g(cmd, timeout=120.0, label=""):
        try:
            rc, out = rt._run_guest(cmd, timeout=timeout)
        except Exception as e:
            rc, out = -1, f"<{type(e).__name__}: {e}>"
        say(f"GUEST$ {cmd}\n    rc={rc} out={out[:2500]}")
        rec("guest", cmd=cmd, rc=rc, out=out[:8000], label=label)
        return rc, out

    g("uname -a; netstat -ltn; ps", label="state")
    g("ls -la /www/cgi-bin; ls /etc/sophos", label="state")
    # what the device itself writes at boot (Mercury.snos strings 0x23b57ac..0x23b5820): recreate verbatim
    g("printf 'SERIES_MAGIC:09600001\\nSERIES_NAME:TEG-RTL93xx\\nMAGIC_NUMBER:0x60520003\\n' > /tmp/Env_Info.txt; cat /tmp/Env_Info.txt",
      label="env_info")
    g("mkdir -p /tmp/cgi /tmp/app /tmp/upgrade; ls -la /tmp", label="prep")

    say("=== A. HTTP entry point without credentials (uhttpd JWT gate)")
    http(hp, "GET", "/", label="index")
    small = (b"--B1227POC\r\nContent-Disposition: form-data; name=\"file\"; filename=\"x.imag\"\r\n\r\n"
             b"not an image\r\n--B1227POC--\r\n")
    http(hp, "POST", "/cgi-bin/data.cgi?image_upload",
         {"Content-Type": "multipart/form-data; boundary=B1227POC"}, small, label="image_upload_noauth")
    http(hp, "POST", "/cgi-bin/data.cgi?image_check", {"Content-Type": "application/x-www-form-urlencoded"},
         b"", label="image_check_noauth")

    def run_case(tag, urlpath, localname):
        say(f"=== case {tag}: reset upgrade state left by the previous case (cgi_upgrade_handle.sh holds for 12 s)")
        g("cd /", label=tag)
        g("sleep 14", timeout=60.0, label=tag)
        g("rm -f /tmp/Firmware_holding.txt /tmp/Firmware_uploading.txt /tmp/cgi/cgic_progress /tmp/Firmware.img", label=tag)
        g("rm -rf /tmp/upgrade; ls -la /tmp", label=tag)
        say(f"=== case {tag}: fetch {urlpath} into the guest with the vendor curl (plaintext HTTP, no credentials)")
        g(f"/bin/curl -s -o /tmp/{localname} http://192.168.0.2:{srv_port}{urlpath}; echo curl_rc=$?", timeout=300.0, label=tag)
        g(f"ls -la /tmp/{localname}; md5sum /tmp/{localname}", label=tag)
        g("printf -- '--B1227POC\\r\\nContent-Disposition: form-data; name=\"file\"; filename=\"" + localname +
          "\"\\r\\nContent-Type: application/octet-stream\\r\\n\\r\\n' > /tmp/body.bin", label=tag)
        g(f"cat /tmp/{localname} >> /tmp/body.bin", timeout=300.0, label=tag)
        g("printf -- '\\r\\n--B1227POC--\\r\\n' >> /tmp/body.bin", label=tag)
        g("echo 'export QUERY_STRING=image_upload' > /tmp/run.sh", label=tag)
        g("echo 'export REQUEST_METHOD=POST' >> /tmp/run.sh", label=tag)
        g("echo \"export CONTENT_TYPE='multipart/form-data; boundary=B1227POC'\" >> /tmp/run.sh", label=tag)
        g("echo 'export CONTENT_LENGTH=$(stat -c %s /tmp/body.bin)' >> /tmp/run.sh", label=tag)
        g("echo '/www/cgi-bin/data.cgi < /tmp/body.bin > /tmp/out.txt 2> /tmp/err.txt' >> /tmp/run.sh", label=tag)
        g("echo 'echo cgi_rc=$?; cat /tmp/out.txt; echo; cat /tmp/err.txt' >> /tmp/run.sh", label=tag)
        g("sh /tmp/run.sh", timeout=400.0, label=tag)
        g("cat /tmp/out.txt; echo; stat -c %s /tmp/out.txt /tmp/err.txt", label=tag)
        g("ls -la /tmp/Firmware.img; md5sum /tmp/Firmware.img", label=tag)
        say(f"=== case {tag}: data.cgi image_check (the device's own validation chain)")
        g("echo 'export QUERY_STRING=image_check' > /tmp/run2.sh", label=tag)
        g("echo 'export REQUEST_METHOD=POST' >> /tmp/run2.sh", label=tag)
        g("echo 'export CONTENT_TYPE=application/x-www-form-urlencoded' >> /tmp/run2.sh", label=tag)
        g("echo 'export CONTENT_LENGTH=0' >> /tmp/run2.sh", label=tag)
        g("echo '/www/cgi-bin/data.cgi < /dev/null > /tmp/out2.txt 2> /tmp/err2.txt' >> /tmp/run2.sh", label=tag)
        g("echo 'echo cgi_rc=$?; cat /tmp/out2.txt; echo; cat /tmp/err2.txt' >> /tmp/run2.sh", label=tag)
        g("sh /tmp/run2.sh", timeout=400.0, label=tag)
        g("cat /tmp/out2.txt; echo; stat -c %s /tmp/out2.txt /tmp/err2.txt", label=tag)
        g("ls -la /tmp/Firmware_holding.txt /tmp/cgi/cgic_progress", label=tag)
        g("ls -la /tmp/upgrade /tmp/upgrade/image", label=tag)
        g("cat /tmp/upgrade/file_info.txt", label=tag)
        g("cat /tmp/upgrade/image/image.txt", label=tag)
        g("md5sum /tmp/upgrade/image/series_vmlinux.bix", label=tag)
        g("cd /tmp/upgrade/image; ./iss_imagecheck.sh 0x60520003", label=tag)
        g("ls /etc/sophos", label=tag)
        g("cat /tmp/Env_Info.txt", label=tag)

    run_case("forged", "/forged.imag", "forged.imag")
    run_case("forged_bad_crc", "/bad.imag", "bad.imag")
    run_case("genuine", "/v.imag", "v.imag")
    say("=== DONE")
except Exception:
    say("EXCEPTION:\n" + traceback.format_exc())
    rec("exception", tb=traceback.format_exc())
finally:
    if rt is not None:
        try:
            rt.close()
            say("runtime closed")
        except Exception as e:
            say("close failed: %r" % e)
    if srv is not None:
        try:
            srv.shutdown()
            say("host HTTP fixture stopped")
        except Exception as e:
            say("fixture stop failed: %r" % e)
    TR.close(); JL.close()
