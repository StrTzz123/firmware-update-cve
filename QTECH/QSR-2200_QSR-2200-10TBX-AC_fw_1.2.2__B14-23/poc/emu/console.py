#!/usr/bin/env python3
"""Talk to the serial console of the guest started by run_vm.py.

  console.py <emu_dir> read  [--quiet 3] [--timeout 90] [--all]   print new console output
  console.py <emu_dir> send  [--cr] [--pace 0.03] <text>           type text into the guest
  console.py <emu_dir> stop                                        terminate the VM

`read` remembers its position in <emu_dir>/console.offset, so consecutive calls print only
new output; `--all` prints the whole log and resets the position to the end.
"""
import os
import sys
import time
from pathlib import Path


def read(emu, quiet, timeout, everything):
    log = emu / 'console.log'
    pos_file = emu / 'console.offset'
    end = log.stat().st_size if log.exists() else 0
    pos = 0 if everything else int(pos_file.read_text() or 0)
    t0 = time.monotonic()
    last = pos
    while True:
        size = log.stat().st_size if log.exists() else 0
        now = time.monotonic()
        if size != last:
            last = size
        elif size and now - t0 > 1 and _quiet_for(log, size) >= quiet:
            break
        if now - t0 > timeout:
            break
        time.sleep(0.25)
    end = log.stat().st_size
    with log.open('rb') as f:
        f.seek(min(pos, end))
        data = f.read(end - min(pos, end))
    pos_file.write_text(str(end))
    text = data.decode('utf-8', 'replace').replace('\r\n', '\n').replace('\r', '')
    sys.stdout.write(text)
    sys.stdout.flush()
    if not data:
        sys.stdout.write('[console: no new output]\n')


def _quiet_for(log, size):
    # approximated through mtime resolution of the log file
    return time.time() - log.stat().st_mtime


def send(emu, text, cr, pace):
    fifo = str(emu / 'console.in')
    fd = os.open(fifo, os.O_WRONLY)
    try:
        for ch in text:
            os.write(fd, ch.encode())
            time.sleep(pace)
        if cr:
            os.write(fd, b'\r')
    finally:
        os.close(fd)


def stop(emu):
    (emu / 'console.stop').touch()


def main():
    emu = Path(sys.argv[1]).resolve()
    cmd = sys.argv[2]
    args = sys.argv[3:]
    opts = {'--quiet': 3.0, '--timeout': 90, '--pace': 0.03}
    flags = {'--cr': False, '--all': False}
    rest = []
    i = 0
    while i < len(args):
        if args[i] in opts:
            opts[args[i]] = float(args[i + 1])
            i += 2
        elif args[i] in flags:
            flags[args[i]] = True
            i += 1
        else:
            rest.append(args[i])
            i += 1
    if cmd == 'read':
        read(emu, opts['--quiet'], opts['--timeout'], flags['--all'])
    elif cmd == 'send':
        send(emu, ' '.join(rest), flags['--cr'], opts['--pace'])
    elif cmd == 'stop':
        stop(emu)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
