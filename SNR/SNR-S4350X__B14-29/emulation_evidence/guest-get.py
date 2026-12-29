"""Single root HTTP request via a private emulated serial port. Guest side."""
import os, socket, termios, tty
fd = os.open('/dev/ttyS0', os.O_RDWR | os.O_NOCTTY)
tty.setraw(fd)
a = termios.tcgetattr(fd)
a[4] = a[5] = termios.B115200
termios.tcsetattr(fd, termios.TCSANOW, a)
print('B14-29 HTTP relay ready on ttyS0', flush=True)
request = bytearray()
while not request.endswith(b'\r\n\r\n') and len(request) < 4096:
    request.extend(os.read(fd,1))
assert request.startswith(b'GET / HTTP/1.1\r\n') and request.endswith(b'\r\n\r\n')
print('ttyS0 received',len(request),'bytes, HTTP GET / to 127.0.0.1:80',flush=True)
response = bytearray()
try:
    with socket.create_connection(('127.0.0.1',80),timeout=5) as sock:
        sock.sendall(request)
        while True:
            chunk = sock.recv(16384)
            if not chunk:
                break
            response.extend(chunk)
    status = 'OK'
except OSError as e:
    status = '%s %s' % (type(e).__name__, e)
print('guest result:',status,'bytes:',len(response),flush=True)
payload = memoryview(('%d %s\n' % (len(response),status)).encode() + response)
while payload:
    payload = payload[os.write(fd,payload):]
termios.tcdrain(fd)
os.close(fd)
