#!/usr/bin/env python3
"""Launch one isolated Malta VM. Capture stdout and stderr separately, close this child in all cases."""
import json,os,pathlib,shlex,signal,socket,subprocess,sys,time
P=pathlib.Path
D=P.cwd()
W=D/'_work'
O=P(__file__).resolve().parent
K=P.home()/'datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta'
tag=sys.argv[1]
assert tag.isalnum()
def path(name,ext):return O/(name+'.'+tag+'.'+ext)
def stop(*args):raise SystemExit(130)
for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,stop)
for line in subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines():
    if str(D)+'/' in line:raise SystemExit('VM still active for this run')
con=path("console","log")
stat=path("guest","txt")
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
target="192.168.1.254"
cmd=['/usr/bin/qemu-system-mips','-M','malta','-cpu','24Kf','-m','256','-smp','1','-accel','tcg','-display','none','-monitor','none','-no-reboot',
     '-kernel',str(K),'-initrd',str(W/(sys.argv[2]+'.cpio.gz')),
     '-append','console=ttyS0,115200 rdinit=/lab/early rootfstype=ramfs panic=-1 loglevel=7 lab_boa=1',
     '-nic',f'user,model=pcnet,restrict=on,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:{port}-{target}:80',
     '-serial','file:'+str(con),'-serial','file:'+str(stat),'-pidfile',str(W/(tag+'.pid'))]
path('qemu','sh').write_text(shlex.join(cmd)+'\n')
def get(p):return p.read_bytes() if p.exists() else b''
def at(marker,limit):
    until=time.monotonic()+limit
    while time.monotonic()<until and vm.poll() is None:
        if marker in get(stat) or marker in get(con):return True
        if b'Kernel panic' in get(con):break
        time.sleep(.5)
    return False
def snapshot(stage):
    command=['ss','-lntp','sport','=',str(port)]
    r=subprocess.run(command,capture_output=True)
    path("ss-"+stage,"txt").write_bytes(r.stdout+r.stderr)
    return f'pid={vm.pid},'.encode() in r.stdout
def probe(stage,route='/'):
    url=f'http://127.0.0.1:{port}{route}'
    curl=['/usr/bin/curl','-q','--noproxy','*','--http1.1','-i','--raw','-sS','--connect-timeout','2','--max-time','5','-H','Host: '+target,'-H','Connection: close',url]
    r=subprocess.run(curl,capture_output=True)
    path('curl-'+stage,'out').write_bytes(r.stdout)
    path('curl-'+stage,'err').write_bytes(r.stderr)
    log[stage]={'command':shlex.join(curl),'exit':r.returncode,'bytes':len(r.stdout),'first_line':r.stdout.split(b'\r\n',1)[0][:120].decode('latin1')}
    print(stage,log[stage],flush=True)
start=time.monotonic()
with path("qemu","stderr").open("wb") as err:
    vm=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=err,stderr=err)
    log={'pid':vm.pid,'host_port':port,'guest':target+':80','started':time.strftime('%FT%T%z')}
    print('started',log,flush=True)
    try:
        log['factory_seen']=at(b'=== END factory ===',75)
        log['probe_seen']=at(b'=== END probe ===',16)
        if vm.poll() is None and snapshot('probe'):probe("probe")
        if tag=="stock" and log.get("probe",{}).get("exit")==0:
            # Follow only the URL to which the factory index sends a normal browser.
            route="/cgi-bin/dispatcher.cgi?cmd=0"
            if ('window.location.href="'+route+'"').encode() in get(path("curl-probe","out")):
                probe("landing",route)
        log['final_seen']=at(b'=== END final ===',18)
        if vm.poll() is None and snapshot('final'):probe("final")
        time.sleep(.7)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try:vm.wait(timeout=6)
            except subprocess.TimeoutExpired:vm.kill();vm.wait()
        log['vm_exit']=vm.returncode
        log['elapsed']=round(time.monotonic()-start,2)
        log['remaining_this_run']=[x for x in subprocess.run(['pgrep','-a','qemu-system'],capture_output=True,text=True).stdout.splitlines() if str(D)+'/' in x]
        path('run','json').write_text(json.dumps(log,indent=2)+'\n')
        print('stopped',log['vm_exit'],log['remaining_this_run'],flush=True)
