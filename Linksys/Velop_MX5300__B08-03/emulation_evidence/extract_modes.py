"""Use UBIFS inode permission bits, without privileged chown or host set-id bits."""
import os, sys
from pathlib import Path
from ubireader.ubifs import output
from ubireader.scripts.ubireader_extract_files import main
dest=Path('_work/fs').resolve()
def mode(path, inode):
    if not os.path.islink(path):
        assert Path(path).resolve().is_relative_to(dest)
        os.chmod(path, inode['ino'].mode & 0o1777)
output._set_file_perms=mode
sys.argv=['ubireader_extract_files', '-k', '-o', str(dest), '_work/root.ubi']
sys.exit(main())
