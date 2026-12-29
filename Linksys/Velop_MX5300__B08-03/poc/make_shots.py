#!/usr/bin/env python3
"""Render the screenshots of the B08-03 report with tools/shot/shot.py.

    python3 -I poc/make_shots.py --rootfs <extracted ubifs root> --evidence <emulation_evidence dir>

Static images 1-3 are cut verbatim from the extracted vendor rootfs (line numbers = file lines),
emulation images 4-5 from the captured transcripts in emulation_evidence/.
"""
import argparse
import json
import pathlib
import subprocess
import sys

SHOT = pathlib.Path("~/FirmwareUpdateAudit/tools/shot/shot.py").expanduser()


def lines_of(path: pathlib.Path, first: int, last: int) -> str:
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    return "\n".join(lines[first - 1:last]) + "\n"


def shot(image_dir: pathlib.Path, name: str, title: str, code: str, lang: str,
         start_line: int = 1, hl=None):
    out = image_dir.resolve() / name
    html = out.with_suffix(".html")
    spec = {"output": str(out), "lang": lang, "start_line": start_line,
            "hl_lines": hl or [], "title": title, "code": code}
    spec_path = out.with_suffix(".json")
    spec_path.write_text(json.dumps(spec, ensure_ascii=False))
    for p in (html, out):
        if p.exists():
            p.unlink()
    r = subprocess.run([sys.executable, "-I", str(SHOT), str(spec_path)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
    print(f"{name}: {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ''} rc={r.returncode}")
    html.unlink(missing_ok=True)
    spec_path.unlink(missing_ok=True)
    if r.returncode != 0 or not out.exists():
        raise SystemExit(f"shot failed: {name}\n{r.stdout}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rootfs", required=True, help="extracted ubifs root of the stock firmware")
    ap.add_argument("--evidence", required=True, help="emulation_evidence directory")
    ap.add_argument("--images", required=True, help="image/ directory of the report")
    ap.add_argument("--only", default="static,emulation", help="static,emulation or both")
    a = ap.parse_args()
    root = pathlib.Path(a.rootfs).resolve()
    ev = pathlib.Path(a.evidence).resolve()
    img = pathlib.Path(a.images).resolve()
    img.mkdir(parents=True, exist_ok=True)

    if "static" in a.only:
        fwcc = root / "usr/sbin/fwcc"
        shot(img, "1.png",
             "usr/sbin/fwcc:15-65  verify_linksys_header() - '.LINKSYS.' magic + POSIX cksum "
             "are the only checks (SKU check commented out)",
             lines_of(fwcc, 15, 65), "bash", 15,
             [[26, 31], [40, 42], [47, 54], [56, 62]])
        shot(img, "2.png",
             "usr/sbin/update:32-70  web-upload flash script: 'source fwcc verify_signature' "
             "(:62), then flash_erase/nandwrite of the whole file (:44,:47)",
             lines_of(root / "usr/sbin/update", 32, 70), "bash", 32,
             [[44, 44], [47, 47], 60, 62, 69])
        shot(img, "3.png",
             "usr/local/lib/lua/5.1/firmwareupdate.lua:212-236  updateNow(): plain 'http:' "
             "update-server URL accepted and stored as fwup_altserver_uri",
             lines_of(root / "usr/local/lib/lua/5.1/firmwareupdate.lua", 212, 236), "lua", 212,
             [[223, 231], [235, 235]])

    if "emulation" in a.only:
        t1 = (ev / "poc_gate_transcript.txt").read_text(encoding="utf-8", errors="replace")
        shot(img, "4_emulation.png",
             "Full-system QEMU (vendor userland booted): vendor fwcc / update verdicts on the forged "
             "image - emulation_evidence/poc_gate_transcript.txt",
             t1, "text", 1, json.loads((ev / "poc_gate_hl.json").read_text()))
        t2 = (ev / "poc_ota_keylines.txt").read_text(encoding="utf-8", errors="replace")
        shot(img, "5_emulation.png",
             "Full-system QEMU: vendor fwupd -m 2 -u http://127.0.0.1:8090 -> forged image fetched over "
             "plaintext HTTP, accepted (Image verification succeeded) - poc_ota_keylines.txt",
             t2, "text", 1, json.loads((ev / "poc_ota_hl.json").read_text()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
