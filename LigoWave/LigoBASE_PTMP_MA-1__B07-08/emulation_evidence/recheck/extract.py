"""Restore UBIFS read/write/execute bits without host chown or setuid."""
import os, stat, sys
from pathlib import Path
from ubireader.ubifs import output
from ubireader.scripts.ubireader_extract_files import main
base = Path(sys.argv[sys.argv.index('-o')+1]).resolve()
assert not base.exists()
def mode_only(path, inode):
    m = inode["ino"].mode
    p = Path(path)
    if stat.S_ISREG(m) or stat.S_ISDIR(m):
        assert not p.is_symlink() and p.resolve().is_relative_to(base)
        os.chmod(p, m & 0o777)
output._set_file_perms = mode_only
sys.exit(main())
