from pathlib import Path
import sys, zlib, struct
import subprocess as sp, time, shlex, signal, json, os
def stopped(*args): raise KeyboardInterrupt
signal.signal(signal.SIGTERM,stopped)
signal.signal(signal.SIGHUP,stopped)
out=Path("out")
work=Path("_work").resolve()
def check():
    ps=sp.run(["pgrep","-a","qemu-system"],stdout=sp.PIPE,text=True).stdout
    if str(work) in ps or "B05-03-" in ps: raise RuntimeError("B05-03 VM already running")
if __name__=='__main__':
    check()
    cmd=["qemu-system-arm","-name","B05-03-vendor","-M","virt,highmem=off","-cpu","cortex-a15","-m","512M","-smp","1","-accel","tcg","-nodefaults","-no-user-config","-display","none","-monitor","none","-qmp","stdio","-serial","file:out/vendor-console.log","-nic","none","-no-reboot","-kernel",str(work/"Image"),"-append","console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 keep_bootcon loglevel=8 rdinit=/init panic=-1"]
    prefix='vendor'
    if '--aligned' in sys.argv:
        # Linux Image wants PHYS_OFFSET+0x8000. Rewrap for virt; payload stays identical.
        prefix='aligned'
        image=(work/'Image').read_bytes()
        hdr=bytearray((work/'maki.img').read_bytes()[323052:323116])
        struct.pack_into('>I',hdr,4,0)
        struct.pack_into('>II',hdr,16,0x40008000,0x40008000)
        struct.pack_into('>I',hdr,4,zlib.crc32(hdr))
        q=work/'virt.uImage'
        q.write_bytes(hdr+image)
        cmd[cmd.index('-kernel')+1]=str(q)
        cmd[cmd.index('-serial')+1]='file:out/aligned-console.log'
    (out/f"{prefix}.cmd").write_text(shlex.join(cmd)+"\n")
    with (out/f"{prefix}.stderr").open('wb') as err,(out/f"{prefix}.qmp").open('wb') as f:
        p=sp.Popen(cmd,stdin=sp.PIPE,stdout=f,stderr=err)
        try:
            def send(exe,**a):
                p.stdin.write(json.dumps({"execute":exe,"arguments":a}).encode()+b'\n')
                p.stdin.flush()
            send("qmp_capabilities")
            for n in [1,3,5]:
                time.sleep(n)
                if p.poll() is not None: break
                send("query-status")
                send("human-monitor-command",**{"command-line":"info registers"})
            if p.poll() is None: send("quit")
        finally:
            try: p.wait(3)
            except sp.TimeoutExpired: p.kill(); p.wait()
            (out/f"{prefix}.status").write_text(f"pid={p.pid} returncode={p.returncode} serial_bytes={(out/(prefix+'-console.log')).stat().st_size}\n")
            check()
