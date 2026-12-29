#!/usr/bin/env python3
"""Pull the Bionic runtime the firmware's binaries need out of Google's Android
API 19 (armeabi-v7a) emulator system image with debugfs (no mounting needed).

Run from the scratch directory that holds system.img; output goes to ./system.
"""
import hashlib, pathlib, re, subprocess

base = pathlib.Path("_work/system") if pathlib.Path("_work/system.img").exists() \
    else pathlib.Path("system")
image = "_work/system.img" if pathlib.Path("_work/system.img").exists() else "system.img"


def dump(p):
    local = base / p
    if local.is_file():
        return
    assert re.fullmatch(r"(bin|lib)/[a-zA-Z0-9_+.\-]+", p)
    local.parent.mkdir(exist_ok=True, parents=True)
    subprocess.run(["debugfs", "-R", f"dump /{p} {local}", image], check=True,
                   stdout=subprocess.DEVNULL)
    assert local.read_bytes()[:4] == b"\x7fELF", p
    local.chmod(0o755 if p.startswith("bin/") else 0o644)
    print(hashlib.sha256(local.read_bytes()).hexdigest(), p, flush=True)
    dyn = subprocess.check_output(["readelf", "-d", str(local)]).decode()
    for name in re.findall(r"Shared library: \[([^\]]+)\]", dyn):
        dump("lib/" + name)


for p in ["bin/linker", "bin/mksh", "bin/logwrapper", "lib/libc.so", "lib/libm.so",
          "lib/libdl.so", "lib/libstdc++.so", "lib/libz.so", "lib/liblog.so",
          "lib/libtinyalsa.so", "lib/libutils.so", "lib/libbinder.so"]:
    dump(p)

# Android timezone database used by icu / localtime in the vendor binaries
zone = base / "usr/share/zoneinfo"
zone.mkdir(parents=True, exist_ok=True)
if not (zone / "tzdata").exists():
    subprocess.run(["debugfs", "-R", "dump /usr/share/zoneinfo/tzdata " + str(zone / "tzdata"),
                    image], check=True, stdout=subprocess.DEVNULL)
    (zone / "tzdata").chmod(0o644)
    print(hashlib.sha256((zone / "tzdata").read_bytes()).hexdigest(), "usr/share/zoneinfo/tzdata")
