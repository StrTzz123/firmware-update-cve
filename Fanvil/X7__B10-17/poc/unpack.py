"""Preserve UBIFS file permissions in an unprivileged extraction. No chown."""
import os, stat
from ubireader.ubifs import output
from ubireader.scripts.ubireader_extract_files import main


def mode_only(path, inode):
    if not os.path.islink(path):
        os.chmod(path, stat.S_IMODE(inode['ino'].mode) & 0o1777)


def log_node(path, mode, dev):
    print('Guest device:', os.path.relpath(path), oct(mode), os.major(dev), os.minor(dev))
    raise PermissionError("use guest devtmpfs")


output._set_file_perms = mode_only
os.mknod = log_node
main()
