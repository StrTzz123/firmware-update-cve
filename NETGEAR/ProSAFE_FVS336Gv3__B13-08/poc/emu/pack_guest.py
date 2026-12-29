#!/usr/bin/env python3
"""Pack the lab initramfs (<report_dir>/_work/emu/guest.cpio) for B13-08.

Content: the vendor base rootfs (BusyBox initramfs embedded in the vendor kernel) with the CramFS
app partition under /pfrm2.0 (both produced by prepare_rootfs.py), plus these lab overlays:
  lab/start           rdinit (see lab_start.sh)
  lab/umi.so          umiIoctl -> ENODEV (no Octeon UMI driver on Malta), LD_PRELOAD'ed from rc
  pfrm2.0/lib/libocteon.so = lab/engine.so  (httpd's OpenSSL "octeon" ENGINE -> firmware's own
                      software RSA/DSA/DH methods; Malta has no crypto accelerator)
  sbin/rc, pfrm2.0/etc/sqliteInit, pfrm2.0/etc/sslvpnInit : vendor scripts with the same three
                      diagnostic edits as the Codex run (emulation_evidence/diagnose.sh, no-accelerator.sh)
  sbin/reboot         lab stub (lab_reboot.sh)
  lab/*.ko            Debian Malta kernel modules (NIC, VLAN, bridge, loop, block2mtd)
No vendor binary and no vendor script of the update chain is modified."""
import os, stat, subprocess, sys, pathlib
RD = pathlib.Path(__file__).resolve().parents[2]
W = RD/'_work'; EMU = W/'emu'; ROOT = W/'root'/'rootfs'; LAB = RD/'poc'/'emu'
os.chdir(EMU)
def sh(*a): subprocess.run(a, check=True)
for n in ('umi', 'engine'):
    if not os.path.exists(f'{n}.so'):
        sh('/usr/bin/clang', '--target=mips64-linux-gnuabin32', '-mabi=n32', '-march=mips64r2', '-msoft-float',
           '-fPIC', '-ffreestanding', '-O2', '-c', str(LAB/'lab'/f'{n}.c'), '-o', f'{n}.o')
        sh('/usr/bin/ld.lld', '-m', 'elf32btsmipn32', '-shared', '--hash-style=sysv', '-o', f'{n}.so', f'{n}.o')
def edit(src, fn):
    out = []
    for line in (ROOT/src).read_text().split('\n'):
        out.extend(fn(line))
    return '\n'.join(out)
rc = edit('sbin/rc', lambda l: [l] + (['export LD_PRELOAD=/lab/umi.so'] if l == 'export LD_LIBRARY_PATH=/pfrm2.0/lib' else []))
rc = rc.replace('/bin/sh ./platformInit 2>/dev/null', '/bin/sh ./platformInit 2>/dev/console')
sqliteInit = edit('pfrm2.0/etc/sqliteInit', lambda l: [l] + (['echo "[lab] schema rc=$?"'] if l.endswith('< $DB_SQL_FILENAME') else []))
def f(l):
    if l == '$PFRM_SSLVPN_DIR/bin/httpd': return [l, 'echo "[lab] httpd rc=$?"']
    if l.startswith('mknod /dev/octcrypto '): return ['echo "[lab] Malta has no /dev/octcrypto"']
    return [l]
sslvpnInit = edit('pfrm2.0/etc/sslvpnInit', f)
ino = 0
def add(f, name, mode, data=b'', major=0, minor=0):
    global ino
    ino += 1
    nb = os.fsencode(name) + b'\0'
    f.write(b'070701' + ''.join('%08x' % v for v in [ino, mode, 0, 0, 1, 0, len(data), 0, 0, major, minor, len(nb), 0]).encode())
    f.write(nb)
    f.write(b'\0' * (-f.tell() % 4)); f.write(data); f.write(b'\0' * (-f.tell() % 4))
def include(p):
    m = p.lstat().st_mode
    if stat.S_ISDIR(m):
        if p != ROOT: add(f, str(p.relative_to(ROOT)), m)
        if p == ROOT/'dev': return          # device nodes belong to the guest (devtmpfs)
        for c in sorted(p.iterdir()): include(c)
    elif stat.S_ISLNK(m): add(f, str(p.relative_to(ROOT)), m, os.fsencode(os.readlink(p)))
    elif stat.S_ISREG(m): add(f, str(p.relative_to(ROOT)), m, p.read_bytes())
    else: raise ValueError(str(p))
with open('guest.cpio', 'wb') as f:
    include(ROOT)
    add(f, 'dev/console', 0o20600, b'', 5, 1); add(f, 'dev/null', 0o20666, b'', 1, 3)
    add(f, 'lab', 0o40755); add(f, 'lab-flash', 0o40755)
    for mod in sorted((EMU/'lib/modules').glob('*.ko')): add(f, 'lab/' + mod.name, 0o100644, mod.read_bytes())
    for name, data in [('lab/start', (LAB/'lab_start.sh').read_bytes()), ('lab/reboot.sh', (LAB/'lab_reboot.sh').read_bytes()),
                       ('lab/umi.so', open('umi.so', 'rb').read()), ('lab/engine.so', open('engine.so', 'rb').read()),
                       ('sbin/rc', rc.encode()), ('pfrm2.0/etc/sqliteInit', sqliteInit.encode()),
                       ('pfrm2.0/etc/sslvpnInit', sslvpnInit.encode())]:
        add(f, name, 0o100755, data)
    add(f, 'pfrm2.0/lib/libocteon.so', 0o100755, open('engine.so', 'rb').read())
    add(f, 'sbin/reboot', 0o100755, (LAB/'lab_reboot.sh').read_bytes())
    add(f, 'TRAILER!!!', 0); f.write(b'\0' * (-f.tell() % 512))
print('guest.cpio bytes', os.path.getsize('guest.cpio'))
