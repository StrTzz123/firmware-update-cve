"""Only read pages linked from the firmware UI via this VM's loopback forward."""
from pathlib import Path
import shlex, subprocess, os
OUT=Path(os.environ['BASE'])/'out'
PAGES=[('root','/'),('top','/html/top.html'),('navigation','/html/navi_gen.html'),
       ('status','/cgi-bin/webconfig?page=status'),('upgrade','/cgi-bin/webconfig?page=upgrade'),
       ('upgrade_static','/html/upgrade.html')]
def capture(port, name='', pages=PAGES, host='192.168.0.1'):
    directory=OUT/(name+'http')
    directory.mkdir(exist_ok=True)
    with (OUT/(name+'probes.txt')).open('wb') as log:
        for key, path in pages:
            args=['curl','-q','--noproxy','*','--http1.1','-sS','-i','--raw','--connect-timeout','3',
                  '--max-time','8','-H','Host: '+host,'-H','Connection: close',
                  'http://127.0.0.1:%s%s'%(port,path)]
            cp=subprocess.run(args,capture_output=True)
            (directory/(key+'.http')).write_bytes(cp.stdout)
            (directory/(key+'.stderr')).write_bytes(cp.stderr)
            log.write(b'$ '+shlex.join(args).encode()+b'\n'+cp.stdout+b'\n'+cp.stderr+
                      b'\n[curl exit=%d bytes=%d]\n\n'%(cp.returncode,len(cp.stdout)))
            log.flush()
