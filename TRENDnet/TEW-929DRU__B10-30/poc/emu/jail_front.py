#!/usr/bin/env python3
"""Turn a scratch copy of the extracted vendor rootfs into a qemu-aarch64 "trampoline jail".

- the static x86-64 launcher <jail>/xh runs guest ELFs under <jail>/xh.qemu (copy of the host qemu-aarch64,
  started with -L / = jail root)
- /bin/busybox stays a real ELF; every other aarch64 ELF executable is moved to /real/<path> and replaced by
  a one-line shim `#!/xh /real/<path>:<argv0>`; symlinks to busybox become `#!/xh /bin/busybox:<applet>` shims
  (xh drops the shim path and starts qemu with "-0 <argv0>", so busybox still dispatches on argv[0] and the
  vendor binaries see their usual argv[0])
- <jail>/usr/bin/um_art is a stand-in for the vendor um_art (which reads the board id from the ART flash partition,
  not available in the jail): it prints the board id given on the command line (= the one in the firmware header)

Usage: jail_front.py <jail-copy-of-rootfs> <board-id> <xh-binary> <qemu-aarch64-binary>
(copy of the rootfs is modified in place)
"""
import os
import shutil
import sys
from pathlib import Path

jail, board_id, xh, qemu = sys.argv[1:5]
J = Path(jail)
shutil.copy2(xh, J / 'xh')
shutil.copy2(qemu, J / 'xh.qemu')
(J / 'usr/bin/um_art').write_text('#!/xh /bin/busybox=sh\necho 0x%s\n' % board_id)

n_elf = n_app = 0
links, files = [], []
for root, dirs, names in os.walk(J):
    for name in names:
        p = Path(root) / name
        if os.path.islink(p):
            links.append(p)
        elif p.is_file():
            files.append(p)

busybox = str(J / 'bin/busybox')
for p in links:                                   # first the symlinks, resolving against the untouched tree
    if str(p) in (str(J / 'xh'), str(J / 'xh.qemu'), str(J / 'usr/bin/um_art')):
        continue
    target = os.path.realpath(p)
    rel = '/' + os.path.relpath(p, J)
    if target == busybox:
        os.unlink(p)
        p.write_text('#!/xh /bin/busybox:%s\n' % p.name)
        os.chmod(p, 0o755)
        n_app += 1
    elif target.startswith(str(J) + '/') and target != busybox:
        with open(target, 'rb') as f:
            is_elf = f.read(4) == b'\x7fELF'
        if is_elf and '.so' not in target and os.access(target, os.X_OK):   # never touch shared libraries
            os.unlink(p)
            p.write_text('#!/xh /real%s:%s\n' % ('/' + os.path.relpath(target, J), rel))
            os.chmod(p, 0o755)
            n_app += 1
for p in files:                                   # then the regular ELF executables (shared libraries stay)
    rel = '/' + os.path.relpath(p, J)
    if '.so' in p.name or p.is_symlink():
        continue
    if rel in ('/bin/busybox', '/xh', '/xh.qemu', '/um_art'):
        continue
    with open(p, 'rb') as f:
        if f.read(4) != b'\x7fELF':
            continue
    real = J / 'real' / rel.lstrip('/')
    real.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(p), str(real))
    p.write_text('#!/xh /real%s:%s\n' % (rel, rel))
    os.chmod(p, 0o755)
    n_elf += 1
for p in [J / 'xh', J / 'xh.qemu', J / 'usr/bin/um_art']:
    os.chmod(p, 0o755)
print('fronted %d ELF executables, %d symlinks (busybox applets / ELF links)' % (n_elf, n_app))
