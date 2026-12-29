"""Extract the single static UBI volume (rootfs) of the LigoBASE uImage with ubi-reader.

Only the rwx bits stored in the UBIFS inodes are restored on the host; no chown, no
setuid/sticky bits, no device nodes.  Usage:
    python -I extract.py <firmware.img> <output_dir>
"""
import os
import stat
import sys
from pathlib import Path

fw, out = sys.argv[1], Path(sys.argv[2]).resolve()
assert not out.exists(), out
out.mkdir(parents=True)

from ubireader.ubifs import output  # noqa: E402  (conda env: iotverify)
from ubireader.scripts.ubireader_extract_files import main  # noqa: E402


def mode_only(path, inode):
    m = inode["ino"].mode
    p = Path(path)
    if stat.S_ISREG(m) or stat.S_ISDIR(m):
        assert not p.is_symlink() and p.resolve().is_relative_to(out)
        os.chmod(p, m & 0o777)


output._set_file_perms = mode_only
sys.argv = ["ubireader_extract_files", "-k", "-s", "64", "-p", "131072", "-o", str(out), fw]
sys.exit(main())
