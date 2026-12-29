#!/usr/bin/env python3
"""Fake TRENDnet auto-update server for the B14-17 PoC: plain HTTPS with a self-signed certificate.

Serves <docroot>/autofw/TEW-921DAP/V1/{firmware-info.txt,release-note.txt,TEW921DAP_FW9.99B99.bin}
and appends every request (method, path, User-Agent, TLS version, status, bytes) to <logfile>.

usage: python3 -I fake_autofw_server.py <docroot> <cert.pem> <key.pem> <logfile> [port]
"""
import datetime
import http.server
import ssl
import sys
import threading
from pathlib import Path

docroot, cert, key, logfile = map(Path, sys.argv[1:5])
port = int(sys.argv[5]) if len(sys.argv) > 5 else 18443
lock = threading.Lock()


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(docroot), **kw)

    def log_message(self, fmt, *args):
        pass

    def _log(self, status, size):
        tls = '-'
        try:
            tls = self.connection.version()
        except Exception:
            pass
        line = '%s client=%s tls=%s "%s %s %s" ua=%r status=%s bytes=%s\n' % (
            datetime.datetime.now().astimezone().isoformat(timespec='seconds'), self.client_address[0], tls,
            self.command, self.path, self.request_version, self.headers.get('User-Agent'), status, size)
        with lock:
            with logfile.open('a') as f:
                f.write(line)
                f.flush()

    def send_head(self):
        path = self.translate_path(self.path)
        size = Path(path).stat().st_size if Path(path).is_file() else 0
        head = super().send_head()
        code = head.code if hasattr(head, 'code') else 200 if head else 404
        self._log(code, size)
        return head


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(str(cert), str(key))
httpd = Server(('127.0.0.1', port), Handler)
httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
with logfile.open('a') as f:
    f.write('%s fake autofw server listening on https://127.0.0.1:%d docroot=%s cert_cn=www.trendnet.com (self-signed)\n' % (
        datetime.datetime.now().astimezone().isoformat(timespec='seconds'), port, docroot))
httpd.serve_forever()
