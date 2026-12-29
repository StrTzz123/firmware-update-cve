#!/usr/bin/env python3
"""Run a command with its standard streams on a pseudo-terminal.

The vendor netflash checks tcgetattr(1); when stdout is not a terminal it redirects
stdout/stderr to /dev/null and prints nothing.  Running it on a pty keeps its
messages visible.  --stdin FILE gives the child a binary file on fd 0 instead
(needed for the CGI multipart body).
"""
import os
import pty
import select
import sys


def main():
    args = sys.argv[1:]
    stdin_file = None
    if args and args[0] == "--stdin":
        stdin_file = args[1]
        args = args[2:]
    pid, fd = pty.fork()
    if pid == 0:
        if stdin_file:
            f = os.open(stdin_file, os.O_RDONLY)
            os.dup2(f, 0)
        os.execvp(args[0], args)
        os._exit(127)
    try:
        while True:
            r, _, _ = select.select([fd], [], [], 900)
            if not r:
                break
            try:
                data = os.read(fd, 65536)
            except OSError:
                break
            if not data:
                break
            sys.stdout.buffer.write(data.replace(b"\r\n", b"\n").replace(b"\r", b""))
            sys.stdout.buffer.flush()
    finally:
        _, status = os.waitpid(pid, 0)
    sys.exit(os.waitstatus_to_exitcode(status))


if __name__ == "__main__":
    main()
