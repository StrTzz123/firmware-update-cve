#!/usr/bin/env python3
"""Run the vendor Boot ROM loader load_image() 0x8400AB60 (Unicorn, MIPS32 BE) on test images.

usage: emu_loader.py <bootstrap.bin> <images_dir> [--json out.json] [--only name.bin ...]
<images_dir> holds the files written by craft_images.py and its manifest.json.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootemu
from bootemu import BootRom, OUT, P
STUBS = BootRom.STUBS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bootstrap")
    ap.add_argument("images")
    ap.add_argument("--json")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    images = Path(a.images)
    man = json.loads((images / "manifest.json").read_text())
    boot = Path(a.bootstrap).read_bytes()
    br = BootRom(boot)
    print(f"bootstrap.bin {len(boot)} bytes sha256={hashlib.sha256(boot).hexdigest()} "
          f"-> mapped at {bootemu.BASE:#x}; unicorn {bootemu.unicorn.__version__} MIPS32 BE")
    print(f"vendor code under test: load_image() {bootemu.LOAD:#x}, crc32() {bootemu.CRC32:#x}, "
          f"block decoder {bootemu.DECODER:#x}")
    print("stand-ins (environment only):")
    for k, v in STUBS.items():
        print(f"  {k:#010x}  {v}")
    names = a.only or list(man["images"])
    rows = []
    for name in names:
        blob = (images / name).read_bytes()
        patch = man["patch"]
        r = br.load_image(blob, name=b"flash:" + name.encode(), expect_len=man["decompressed_len"])
        exp = man["expect_memory_sha256"][name]
        mem = bytes(br.uc.mem_read(P(OUT + patch["offset"]), len(patch["old"]))) if r["memory_at_entry"] else b""
        r["file"] = name
        r["file_sha256"] = hashlib.sha256(blob).hexdigest()
        r["memory_equals_expected_image"] = r["memory_at_entry"]["sha256"] == exp if r["memory_at_entry"] else None
        r["expected_memory_sha256"] = exp
        r["bytes_at_patch_va"] = mem[:10].decode("latin1") if mem else None
        rows.append(r)
        print(f"\n=== {name} ({len(blob)} bytes, sha256 {r['file_sha256'][:16]}...)")
        print(f"guest file name : flash:{name}")
        print(f"console (head)  : {r['console_head']!r}")
        print(f"stub calls      : " + ", ".join(f"{k}={v}" for k, v in r["stub_calls"].items()))
        print(f"events          : {r['events']}")
        for e in r["console_errors"]:
            print(f"console error   : {e}")
        ii = r["image_info"]
        print(f"image-info struct filled: load address {ii['load_address_hdr+0x08']}, version {ii['version_hdr+0x18']!r}, "
              f"header-0x20 bytes {ii['field_0x20_hdr+0x20']}")
        if r["memory_at_entry"]:
            print(f"memory @0x{OUT:08x} ({r['memory_at_entry']['len']} bytes): sha256={r['memory_at_entry']['sha256']}")
            print(f"  expected sha256 (decompressed image): {exp}  -> equal: {r['memory_equals_expected_image']}")
            print(f"  bytes at patch VA {patch['va']}: {r['bytes_at_patch_va']!r}")
        print(f"console (tail)  : {r['console_tail']!r}")
        print(f"VERDICT: {r['verdict']}   [{r['seconds']} s]")
    if a.json:
        Path(a.json).write_text(json.dumps({"bootstrap_sha256": hashlib.sha256(boot).hexdigest(),
                                            "stubs": {f"{k:#010x}": v for k, v in STUBS.items()}, "rows": rows}, indent=1) + "\n")
        print("\nwrote", a.json)


if __name__ == "__main__":
    main()
