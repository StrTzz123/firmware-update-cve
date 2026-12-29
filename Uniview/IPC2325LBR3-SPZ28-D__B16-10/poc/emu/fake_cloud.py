#!/usr/bin/env python3
"""Stand-in for the vendor cloud: serves a directory over plain HTTP and logs every request.

usage: python3 -I fake_cloud.py <docroot> <port> <log>
Runs inside the loopback-only network namespace together with QEMU (netns_run.sh), so it
is reachable only from the emulated camera through QEMU's slirp (guest address 192.168.0.2).
"""
import http.server
import sys
from pathlib import Path

root, port, log = Path(sys.argv[1]).resolve(), int(sys.argv[2]), Path(sys.argv[3])


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        src = (root / self.path.lstrip('/')).resolve()
        assert str(src).startswith(str(root))
        data = src.read_bytes()
        with log.open('a') as f:
            f.write('REQUEST from guest %s: %s %s %s\n' % (self.client_address[0], self.command, self.path,
                                                          self.request_version))
            for k, v in self.headers.items():
                f.write('    %s: %s\n' % (k, v))
            f.write('    -> 200 OK, %d bytes, cleartext HTTP (no TLS)\n' % len(data))
        self.send_response(200)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Content-Type', 'application/zip')
        self.end_headers()
        self.wfile.write(data)


http.server.ThreadingHTTPServer(('0.0.0.0', port), H).serve_forever()
