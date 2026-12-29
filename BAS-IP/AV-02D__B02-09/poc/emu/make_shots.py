#!/usr/bin/env python3
"""Render the report screenshots from the real evidence text files.

    python3 -I make_shots.py <report_dir>

Every image is produced with tools/shot/shot.py from text that was captured on
the server (static strings / disassembly of the firmware, guest transcripts of
the full-system emulation kept in poc/emu/evidence/).
"""
import pathlib, subprocess, sys

R = pathlib.Path(sys.argv[1]).resolve()
E = R / "poc" / "emu" / "evidence"
SHOT = R.parents[2] / "tools" / "shot" / "shot.py"


def text(name):
    t = (E / name).read_text(errors="replace").replace("\r\n", "\n")
    return "\n".join(l for l in t.splitlines() if not l.startswith("@@END_")).strip("\n") + "\n"


def between(t, first_marker, last_marker=None):
    lines = t.splitlines()
    out, on = [], False
    for l in lines:
        if not on and first_marker in l:
            on = True
        if on:
            out.append(l)
        if on and last_marker and last_marker in l:
            break
    return "\n".join(out) + "\n"


def hl_of(t, needles):
    return [i for i, l in enumerate(t.splitlines(), 1) if any(n in l for n in needles)]


shots = []

# 1) core: hard-coded update configuration (incl. the ZIP password) in bas_upd
t = text("static_bas_upd_init_disasm.txt")
shots.append(("1.png", "bin/bas_upd @ 0x2820-0x2840 (.init_array, Thumb-2): updater configuration - password \"Sheej2hu\", device /dev/block/nande",
              t, hl_of(t, ['"Sheej2hu"', "/dev/block/nande", "192.168.2.251", "bl #0x5874"])))

# 2) bas_upd strings + imports: no crypto, CRC only, no-check command
t = text("static_bas_upd_strings.txt")
shots.append(("2.png", "bin/bas_upd: strings (file offsets) and DT_NEEDED / crypto imports - only ZipCrypto + CRC-32, explicit 'update-nck' command",
              t, hl_of(t, ["Sheej2hu", "without check", "update-nck", "crc error", "NEEDED"])))

# 3) desktop web backend: plain-HTTP OTA base, update routes, bas_upd arguments
t = text("static_desktop_strings.txt")
shots.append(("3.png", "bin/desktop + http/js/app.3024cf86.js: OTA base URL (plain HTTP), firmware update routes and bas_upd arguments",
              t, hl_of(t, ["cdn.bas-ip.com", "update-nck", "system/firmware/update", "system/firmware/update/file", "/var/bin/bas_upd"])))

# 4) emulation: vendor updater running inside the emulated device
head = ("# full-system QEMU (qemu-system-arm -M virt, Cortex-A15, Debian armmp 6.1 kernel, unmodified /dnake rootfs,\n"
        "# # vendor init.rc) - lab shell in the guest, 2026-12-29\n")
t = head + between(text("emu_bas_upd_usage.txt"), "$ sha256sum", "without check file and reboot")
shots.append(("4_emulation.png", "emulated AV-02D: unmodified /var/bin/bas_upd (sha256 da26d5e1...) prints its command list",
              t, hl_of(t, ["da26d5e1", "$ bas_upd", "usage:", "update-nck", "without check"])))

# 5) emulation: OTA flow against a rogue update server + genuine vendor package as control
a = between(text("emu_ota_rogue_server.txt"), "== attacker package", "url:/poc-ota.img")
b = between(text("emu_check_vendor_package.txt"), "=== [bas_upd check] vendor-ota.img", "url: /dnake/data/update/vendor-ota.img")
t = ("# guest transcript, rogue update server = busybox httpd 127.0.0.1:8080 serving the attacker-made poc-ota.img\n"
     "# # (ZipCrypto members 'version.json' + 'ota.img' encrypted with the hard-coded password)\n"
     + a + "\n# control: genuine vendor package av-02d-3.14.2-ota.img (fetched from cdn.bas-ip.com over plain HTTP)\n"
     "# # placed in /dnake/data/update, 'bas_upd check' (same vendor binary, same emulation)\n" + b)
shots.append(("5_emulation.png", "emulated AV-02D: bas_upd downloads attacker bundle and checks version.json -> OK; vendor package stops at version gate (rc=34)",
              t, hl_of(t, ["ver 9.99.99", "url: http://127.0.0.1:8080", "/dnake/bin/curl", "check: 'version.json'", "\nOK"[-2:], "[rc=2]", "ver 3.14.2 at 26.10.2026", "[rc=34]"])))

spec_dir = R / "poc" / "emu" / "shot_specs"
spec_dir.mkdir(parents=True, exist_ok=True)
for name, title, code, hl in shots:
    spec = spec_dir / (name + ".json")
    spec.write_text(__import__("json").dumps({"output": str(R / "image" / name), "lang": "text",
                                              "start_line": 1, "hl_lines": sorted(set(hl)),
                                              "title": title, "code": code}))
    subprocess.run([sys.executable, str(SHOT), str(spec)], check=True)
    (R / "image" / name).with_suffix(".html").unlink(missing_ok=True)
    print(name, len(code.splitlines()), "lines, hl", sorted(set(hl)))
