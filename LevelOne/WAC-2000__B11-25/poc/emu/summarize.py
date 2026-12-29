#!/usr/bin/env python3
"""Print the step table of a run_poc.py run from its real result.json (host side)."""
import json, pathlib, sys
r = json.loads(pathlib.Path(sys.argv[1]).read_text())
print("QEMU PID %s, %s start=%s end=%s, qemu_exit=%s" % (r.get("pid"), r["host"], r["start"], r["end"], r.get("qemu_exit")))
print("token in login response: %r | token store candidates: %s" % (r.get("token_in_login_response"), r.get("token_store_candidates")))
print("%-26s %-5s %-28s %s" % ("step", "http", "cgi_response", "guest: sysupgrade_called / delayreboot_called / flash_writes / staged"))
for s in r["steps"]:
    d = s.get("guest_delta")
    g = "%d / %d / %d / %d" % (d["sysupgrade_invoked"], d["delayreboot_called"], d["flash_writes"], d["staged_images"]) if d else "-"
    resp = " ".join(s["response_head"].split())[:64] + (" ...(%d bytes)" % s["response_bytes"] if len(s["response_head"]) >= 600 else "")
    print("%-24s %-5s %-42s %s" % (s["step"], s["status"], resp, g))
