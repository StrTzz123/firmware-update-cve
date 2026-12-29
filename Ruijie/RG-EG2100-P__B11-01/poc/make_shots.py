#!/usr/bin/env python3
"""B11-01 -- render the report screenshots from the captured evidence with tools/shot/shot.py.

    python3 make_shots.py <report_dir> <shot.py>

Evidence inputs (real captured text, committed next to this script):
  evidence/dis_rc_handling.txt       annotated MIPS32 disassembly of libupgrade.so.1.1
  evidence/rpm_parse_official.txt    poc/rpm_parse.py on the vendor package
  evidence/rpm_parse_poc_restamped.txt  poc/rpm_parse.py on the attacker-built package
  emu/emu_log.txt                    poc/emu/run_emulation.sh console log (qemu-mipsel, 74Kf)
"""
import json, os, subprocess, sys

R, SHOT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
E = os.path.join(R, "poc", "evidence")

def pick(lines, keep):
    """keep: list of predicates -> returns (selected lines, original line numbers)"""
    out = [(i + 1, l) for i, l in enumerate(lines) if any(k(l) for k in keep)]
    return out

def spec(name, title, numbered, hl_pred, lang="text", gap="    ..."):
    code, nums, hl = [], [], []
    last = None
    for n, l in numbered:
        if last is not None and n != last + 1:
            code.append(gap); nums.append(None)
        code.append(l.rstrip("\n")); nums.append(n)
        if hl_pred(l): hl.append(len(code))
        last = n
    start = nums[0] if nums[0] is not None else 1
    sp = {"output": os.path.join(R, "image", name), "lang": lang, "start_line": start,
          "hl_lines": hl, "title": title, "code": "\n".join(code)}
    os.makedirs(os.path.join(R, "poc", "shots"), exist_ok=True)
    json.dump(sp, open(os.path.join(R, "poc", "shots", name.replace(".png", ".json")), "w"), indent=1)
    subprocess.run([sys.executable, SHOT, os.path.join(R, "poc", "shots", name.replace(".png", ".json"))], check=True)
    print("rendered image/%s  (%d lines, hl=%s)" % (name, len(code), hl))

def main():
    dis = open(os.path.join(E, "dis_rc_handling.txt")).read().split("\n")
    spec("1.png",
         "rootfs/lib/libupgrade.so.1.1 @0x4525c, 0x45778-0x457fc, 0x45944-0x459d8 - rpmReadPackageFile() result handling (MIPS32, GOT resolved)",
         [(i + 1, l) for i, l in enumerate(dis) if l.strip()],
         lambda l: l.strip().split(":")[0] in ("4525c", "45794", "457a4", "457e4", "457ec", "457f4", "459d4"),
         gap="          ...")
    for name, fn, title in (
        ("2.png", "rpm_parse_official.txt",
         "official EG_RGOS11.9(4)B12P3_EG2100-P_08181723_install.bin - signature header carries no signature tag, payload MD5 tag is stale"),
        ("4.png", "rpm_parse_poc_restamped.txt",
         "attacker-built poc_restamped.bin - every unkeyed digest re-computed (all MATCH), still no signature tag")):
        txt = open(os.path.join(E, fn)).read().split("\n")
        sel = pick(txt, [lambda l: l.startswith(("file      :", "lead      :", "signature header", "  tag 62 ", "  tag 1000", "  tag 1004", "  tag 269", "  tag 1007", "  >>")),
                         lambda l: l.startswith(("RPMSIGTAG", "recomputed", "payload @"))])
        spec(name, "poc/rpm_parse.py: " + title, sel,
             lambda l: ">> " in l or "MISMATCH" in l or ("MATCH" in l) and name == "4.png")
    log = open(os.path.join(R, "poc", "emu", "emu_log.txt"), "rb").read().split(b"\n")
    log = [l.decode("latin1").rstrip("\r").replace("\t", "  ") for l in log]
    sel = [(i + 1, l) for i, l in enumerate(log)
           if l.startswith("####") or "rpm2cpio exit=0" in l or "exit=0" in l or "size=" in l
           or ("bytes at 0x800" in l and "B11-01" in l)]
    spec("3_emulation.png",
         "poc/emu/run_emulation.sh - firmware's own /usr/bin/rpm2cpio (librpm.so.2.0.0) under qemu-mipsel -cpu 74Kf, bubblewrap jail",
         sel, lambda l: ("exit=0" in l and "[official]" not in l) or "B11-01 POC" in l)

if __name__ == "__main__":
    main()
