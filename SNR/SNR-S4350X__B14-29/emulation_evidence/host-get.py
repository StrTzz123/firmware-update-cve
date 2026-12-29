"""One local curl request, passed through QEMU serial to guest 127.0.0.1:80."""
import os, sys, socket, subprocess, shlex, time
from pathlib import Path
w,o = (Path(os.environ[x]) for x in ['W','O'])
tag = sys.argv[1]
log = o/('guest-'+tag+'.log')
for _ in range(360):
    if log.is_file() and b'B14-29 HTTP relay ready on ttyS0' in log.read_bytes():
        break
    if (o/(tag+'.run')).exists() and 'exit=' in (o/(tag+'.run')).read_text():
        sys.exit('Guest ended before HTTP relay')
    time.sleep(0.5)
else:
    sys.exit('No guest relay ready marker')
with socket.socket(socket.AF_UNIX) as uart, socket.socket() as server:
    uart.settimeout(12)
    uart.connect(str(w/(tag+'.sock')))
    server.bind(('127.0.0.1',0))
    server.listen(1)
    server.settimeout(5)
    port = server.getsockname()[1]
    print('127.0.0.1:%d -> private QEMU PCI serial -> guest 127.0.0.1:80' % port)
    print(subprocess.check_output(['ss','-lnt','sport','=',str(port)],text=True))
    cmd = ['curl','-q','--noproxy','*','--max-time','18','--http1.1','-v','-i','--raw',
           '-H','Host: 192.168.0.1','-H','Connection: close','http://127.0.0.1:%d/' % port]
    print(shlex.join(cmd),flush=True)
    with (o/(tag+'.curl.stdout')).open('wb') as stdout, (o/(tag+'.curl.stderr')).open('wb') as stderr:
        client = subprocess.Popen(cmd,stdout=stdout,stderr=stderr)
        try:
            with server.accept()[0] as conn:
                conn.settimeout(6)
                req = b''
                while b'\r\n\r\n' not in req and len(req)<4096:
                    chunk = conn.recv(4096)
                    if not chunk: break
                    req += chunk
                assert req.startswith(b'GET / HTTP/1.1\r\n') and req.endswith(b'\r\n\r\n')
                (o/(tag+'.request')).write_bytes(req)
                uart.sendall(req)
                reader = uart.makefile('rb')
                size,status = reader.readline(512).split(b' ',1)
                print('Guest connection:',status.decode().strip(),'HTTP response bytes:',int(size))
                remaining = int(size)
                while remaining>0:
                    reply = reader.read(min(16384,remaining))
                    if not reply: raise EOFError('incomplete serial reply')
                    conn.sendall(reply)
                    remaining -= len(reply)
        finally:
            print('curl exit',client.wait(timeout=20))
