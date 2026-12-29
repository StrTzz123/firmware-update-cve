"""UBIFS extraction that restores the inode permission bits (no chown / set-id on the host)."""
import os, sys
from pathlib import Path
from ubireader.ubifs import output
from ubireader.scripts.ubireader_extract_files import main
dest = Path(sys.argv[2]).resolve()
def mode(path, inode):
    if not os.path.islink(path):
        assert Path(path).resolve().is_relative_to(dest)
        os.chmod(path, inode['ino'].mode & 0o1777)
output._set_file_perms = mode
sys.argv = ['ubireader_extract_files', '-k', '-o', str(dest), sys.argv[1]]
sys.exit(main())
