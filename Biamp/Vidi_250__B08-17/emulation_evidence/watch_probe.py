import os, pathlib, re, subprocess as sp, sys, time
p=pathlib.Path
o=p('out')
proc=p('/proc',sys.argv[1])
seen=False
while proc.exists():
    try:
        if (proc/'stat').read_text().split()[2]=='Z': break
    except OSError: break
    for pidfile in p('_work/tmp').glob('mvp_microvm_*/qemu.pid'):
        try:
            pid=int(pidfile.read_text())
            args=p('/proc',str(pid),'cmdline').read_bytes().replace(b'\0',b' ').decode()
        except (OSError,ValueError):continue
        if str(pidfile.parent.resolve()) not in args:continue
        if not seen:
            (o/'harness_qemu.txt').write_text(f"{pid} {args}\n")
            seen=True
        port=re.search(r'hostfwd=tcp:127.0.0.1:(\d+)-[\d.]+:80\b',args)
        if not port:continue
        if not (pidfile.parent/'ttyS0.sock').exists(): continue
        if 't0' not in globals():t0=time.monotonic()
        if time.monotonic()-t0<4:continue
        with (o/'harness_curl.log').open('ab') as fp:
            rc=sp.run(['curl','-q','--noproxy','*','-iv','--max-time','2','-H','Host: 192.168.0.1','-H','Connection: close',f'http://127.0.0.1:{port[1]}/'],stdout=fp,stderr=sp.STDOUT).returncode
        print('harness curl',port[1],rc,flush=True)
        if rc==0:sys.exit()
        time.sleep(1.5)
    time.sleep(.2)
