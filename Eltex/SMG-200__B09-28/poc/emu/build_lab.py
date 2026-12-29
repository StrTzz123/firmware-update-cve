#!/usr/bin/env python3
"""B09-28 lab build: everything the emulated SMG-200 needs, in <work_dir>.

usage: build_lab.py <work_dir> [forge] [disk] [initrd]     (no step names = all; run extract.py first)

  forge   <work>/poc/*.bin, manifest.json   forged packages (forge.py) + hard links in <work>/tftp/
  disk    <work>/emmc.raw                   eMMC stand-in, 4 ext4 partitions (make_disk.py)
  initrd  <work>/observed.gz                vendor rootfs image + /lab-init (lab-init.sh): ext2 -> gzip
"""
import gzip, hashlib, json, shutil, subprocess, sys
from pathlib import Path

W = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent
py = sys.executable
steps = set(sys.argv[2:]) or {"forge", "disk", "initrd"}


def run(cmd, **kw):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


if "forge" in steps:
    run([py, "-I", here / "forge.py", W / "pk/image", W / "poc"])
    (W / "tftp").mkdir(exist_ok=True)
    for p in sorted((W / "poc").glob("*.bin")):
        dst = W / "tftp" / p.name
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        try:
            dst.hardlink_to(p)
        except OSError:
            shutil.copyfile(p, dst)

if "disk" in steps:
    run([py, "-I", here / "make_disk.py", W])

if "initrd" in steps:
    # rootfs copy with /lab-init (mode 0755, uid/gid 0), as in the Codex bring-up
    shutil.copyfile(W / "disk", W / "observed.ext2")
    for cmd in ["write %s /lab-init" % (here / "lab-init.sh"),
                "set_inode_field /lab-init mode 0100755",
                "set_inode_field /lab-init uid 0",
                "set_inode_field /lab-init gid 0",
                "stat /lab-init"]:
        r = subprocess.run(["debugfs", "-w", "-R", cmd, str(W / "observed.ext2")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(r.stdout)
        if r.returncode:
            raise SystemExit("debugfs failed: " + cmd)
    with open(W / "observed.ext2", "rb") as i, open(W / "observed.gz", "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=1, mtime=0) as o:
            shutil.copyfileobj(i, o)

info = {p.name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        for p in [W / "emmc.raw", W / "observed.gz"] + sorted((W / "tftp").glob("*.bin"))}
(W / "lab_files.json").write_text(json.dumps(info, indent=2) + "\n")
print(json.dumps(info, indent=2))
