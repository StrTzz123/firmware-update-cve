#!/usr/bin/env python3
"""Assemble the emulated WatchGuard Dimension guest (Ubuntu 20.04 amd64 base + vendor tree).
--fresh re-creates <work>/vm/rootfs from scratch (base tarball, extra distro packages, vendor tree, payload).

usage: build_vm.py <work_dir> [--fresh]
 - <work>/dl_base/ubuntu-base-20.04.5-base-amd64.tar.gz  -> <work>/vm/rootfs   (guest root filesystem)
 - <work>/deb_data/opt/watchguard/dimension              -> <work>/vm/rootfs/opt/watchguard/dimension (verbatim)
 - <work>/payload/*                                     -> <work>/vm/rootfs/root/poc/   (PoC files, init script)
Nothing is executed from the downloaded archives; the tarball is extracted with the 'tar' filter (traversal-safe; device nodes skipped).
"""
import os, shutil, subprocess, sys, tarfile

W = os.path.abspath(sys.argv[1])
rootfs = os.path.join(W, 'vm', 'rootfs')
base_tar = os.path.join(W, 'dl_base', 'ubuntu-base-20.04.5-base-amd64.tar.gz')

if '--fresh' in sys.argv or not os.path.isdir(rootfs):
    if os.path.isdir(rootfs):
        shutil.rmtree(rootfs)
    os.makedirs(rootfs)
    with tarfile.open(base_tar, 'r:gz') as tf:
        members = [m for m in tf.getmembers() if m.isreg() or m.isdir() or m.issym() or m.islnk()]
        skipped = len(tf.getmembers()) - len(members)
        tf.extractall(rootfs, members=members, filter='tar')
    print('base rootfs extracted (%d special files skipped)' % skipped)
    # extra Ubuntu 20.04 packages the vendor code shells out to (file/lsb_release are not in ubuntu-base)
    for deb in sorted(os.listdir(os.path.join(W, 'dl_pkgs'))):
        subprocess.check_call(['dpkg-deb', '-x', os.path.join(W, 'dl_pkgs', deb), rootfs])
    print('extra distro packages unpacked:', ', '.join(sorted(os.listdir(os.path.join(W, 'dl_pkgs')))))

dst = os.path.join(rootfs, 'opt', 'watchguard', 'dimension')
if os.path.isdir(dst):
    shutil.rmtree(dst)
os.makedirs(os.path.dirname(dst), exist_ok=True)
shutil.copytree(os.path.join(W, 'deb_data', 'opt', 'watchguard', 'dimension'), dst, symlinks=True)
print('vendor tree copied -> /opt/watchguard/dimension')

pdst = os.path.join(rootfs, 'root', 'poc')
if os.path.isdir(pdst):
    shutil.rmtree(pdst)
shutil.copytree(os.path.join(W, 'payload'), pdst, symlinks=True)
shutil.copy2(os.path.join(W, 'vm', 'init'), os.path.join(rootfs, 'init'))
os.chmod(os.path.join(rootfs, 'init'), 0o755)
print('payload + /init copied -> /root/poc, /init')

# status directories used by the vendor code (sys_info_api.py: TASK_REQ_PATH / TASK_STAT_PATH / UPLOAD_PATH)
for d in ('var/opt/watchguard/dimension/system/task-requests',
          'var/opt/watchguard/dimension/system/task-status',
          'var/opt/watchguard/dimension/upload'):
    os.makedirs(os.path.join(rootfs, d), exist_ok=True)
print('rootfs ready: %s' % rootfs)
