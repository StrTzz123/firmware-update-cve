#!/usr/bin/env python3
"""Send one command to the guest's serial console shell and print its output.

    serial_cmd.py <serial.sock> <seconds to read> <command>

The socket is the QEMU chardev opened by vm_poc.py (HOLD > 0); poc_guest.sh
leaves `/bin/sh -i` on /dev/console at the end of the PoC.
"""
import os, socket, sys, time

sock_path, seconds, cmd = sys.argv[1], float(sys.argv[2]), sys.argv[3]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(sock_path)
s.settimeout(0.5)
t0 = time.time()
out = b''
while time.time() - t0 < 0.5:          # drain pending console output
    try:
        out += s.recv(65536)
    except socket.timeout:
        break
s.sendall(cmd.encode() + b'\n')
t0 = time.time()
while time.time() - t0 < seconds:
    try:
        b = s.recv(65536)
        if not b:
            break
        out += b
    except socket.timeout:
        pass
os.write(1, out.replace(b'\r\n', b'\n'))
