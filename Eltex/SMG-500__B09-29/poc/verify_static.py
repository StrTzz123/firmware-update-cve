#!/usr/bin/env python3
"""Static evidence check for B09-29 (Eltex SMG-500). usage: verify_static.py <extracted_root> (<dir with ex/ fs/ fs_upd/ tar/)"""
import re, subprocess, sys
from pathlib import Path

R = Path(sys.argv[1])
EX, FS, FSU, TAR = R / "ex", R / "fs/fs", R / "fs_upd/fs_upd", R / "tar/image"


def sh(cmd, cwd=None):
    r = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, errors="replace")
    return (r.stdout + r.stderr).rstrip()


def show(path, a, b=None):
    b = b or a
    lines = path.read_bytes().decode("latin1").split("\n")
    print(f"--- {path.relative_to(R)} L{a}-{b} (file has {len(lines)} lines)")
    for i in range(a, min(b, len(lines)) + 1):
        print(f"{i:5d}\t{lines[i-1].rstrip()}")


def off(path, needle):
    """file offset(s) of a byte string"""
    data = path.read_bytes()
    return [hex(m.start()) for m in re.finditer(re.escape(needle.encode()), data)]


print("=== 1. package identity")
for n in ("version", "buildinfo", "image.hash"):
    print(f"{n}: {TAR.joinpath(n).read_bytes()!r}")
print("devnames:", repr((EX / "etc/devnames").read_bytes()))

print("\n=== 2. snmpd.conf")
show(EX / "etc/config/snmpd.conf", 1, 12)

print("\n=== 3. cfg.yaml (snmp + autoupdate)")
cfg = EX / "etc/config/cfg.yaml"
show(cfg, 2876, 2886)
show(cfg, 3172, 3192)
print("grep Snmp/AutoUpdate keys:", sh(f"grep -n -i -E '^(Snmp|AutoUpdate)|^ +enable:' etc/config/cfg.yaml | head -60", cwd=EX))

print("\n=== 4. who starts snmpd / networkd / webspp")
print(sh("cat etc/inittab", cwd=EX))
print(sh("grep -rn -E 'snmpd|networkd' etc/inittab etc/init.d etc/rc.d 2>/dev/null | head -20", cwd=EX))
print(sh("grep -n -E 'snmpd' install usr/bin/smg/*.sh *.sh 2>/dev/null | head -30", cwd=FS))
print(sh("ls -la | head -60", cwd=FS))

print("\n=== 5. snmpd strings (file offsets)")
snmpd = FS / "snmpd"
for s in (b"smgUpdateFw", b"Usage: SET value", b"/tmp/firmware/fw_copy_XXXXXX", b"tftp -g -r %s -l %s %s",
          b"/usr/local/scripts/test_firmware", b"reboot -f", b"rm -Rf /tmp/firmware", b"ELTEX-TMG", b"tmg.c"):
    print(f"{s!r}: {off(snmpd, s.decode())}")

print("\n=== 6. networkd strings (file offsets)")
nd = FS / "networkd"
for s in ("catch DHCP 66/67/43 options", "update by DHCP", "wget %s http://%s/%s -O /tmp/firmware/firmware.tar.gz",
          "wget %s --no-check-certificate https://%s/%s -O /tmp/firmware/firmware.tar.gz",
          "/usr/local/scripts/get_firmware tftp %s %s", "get_firmware ftp",
          "manifest: local firmware version: %s remote firmware version: %s", "X-User: ECSU", "rm -rf /tmp/firmware/"):
    print(f"{s!r}: {off(nd, s)}")

print("\n=== 7. webspp strings (file offsets)")
w = FS / "webspp"
for s in ("mkdir /tmp/firmware", "/tmp/firmware/firmware.tar.gz", "/usr/local/scripts/test_firmware backup",
          "/usr/local/scripts/test_firmware", "reboot"):
    print(f"{s!r}: {off(w, s)}")
print("sha256 of key files:")
print(sh(f"sha256sum {snmpd} {nd} {w} {EX}/usr/bin/bootloader {EX}/usr/local/scripts/test_firmware"))

print("\n=== 8. bootloader")
print(sh(f"file {EX}/usr/bin/bootloader; ls -la {EX}/usr/bin/bootloader"))
print(sh(f"strings -a -n 4 {EX}/usr/bin/bootloader | head -80"))
show(EX / "usr/local/scripts/upd_bootloader", 1, 60)
