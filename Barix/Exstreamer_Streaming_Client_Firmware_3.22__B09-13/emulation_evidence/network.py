"""Isolated user networking and a single port forward to the guest candidate."""
import re,subprocess as sp
def add(args,d):
    a=args.index('-nic'); del args[a:a+2]
    pic=d.name.endswith(('-pic','-flash','-web','-final','-chain'))
    args[args.index('isapc')]='pc,hpet=off' if pic else 'pc'
    args[args.index('486')]='486,-apic' if pic else 'pentium3'
    args[args.index('in_asm,cpu_reset')]+=',trace:pcnet_*'
    args+=['-netdev','user,id=lab,ipv6=off,restrict=on,net=10.0.2.0/24,dhcpstart=10.0.2.15,hostfwd=tcp:127.0.0.1:0-10.0.2.15:80',
           '-device','pcnet,netdev=lab,mac=02:54:00:09:0d:01,addr=04.0,romfile=',
           '-object','filter-dump,id=pcap,netdev=lab,file='+str(d/'guest.pcap')]
def config(hmp,d):
    width='l' if d.name.endswith('-net') else 'w' # retain first HMP syntax failure for reproducibility
    # BIOS substitute for PCI enumeration of slot 4, route all PIIX PIRQs to IRQ4.
    for reg,value in [(0x80002010,0x9801),(0x80002004,0x5),(0x80000860,0x04040404)]:
        hmp('o /%s 0xcf8 0x%x'%(width,reg))
        hmp('o /%s 0xcfc 0x%x'%(width,value))
        hmp('i /%s 0xcfc'%width)
    hmp('info pci');hmp('info mtree -f')
    usernet=hmp('info usernet')
    port=int(re.search(r'127\.0\.0\.1\s+(\d+)\s+10\.0\.2\.15\s+80\b',usernet)[1])
    (d/'host_port.txt').write_text(str(port)+'\n')
    return port
def probe(port,d,n):
    assert 1024 < port <= 65535 and port==int((d/'host_port.txt').read_text())
    path={8:'/menu.html',9:'/index.html',11:'/uifstatus.html',13:'/uiupdate.html',15:'/uistatus.html',20:'/uistatus.html',16:'/basic.css'}.get(n,'/')
    cmd=['curl','-q','--noproxy','*','--http1.1','--connect-timeout','2','--max-time','4','--verbose','--raw','-i','-H','Host: 10.0.2.15','-H','Connection: close',f'http://127.0.0.1:{port}{path}']
    import shlex
    (d/f'curl{n}.cmd').write_text(shlex.join(cmd)+'\n')
    cp=sp.run(cmd,stdout=sp.PIPE,stderr=sp.PIPE,timeout=7)
    (d/f'curl{n}.stdout').write_bytes(cp.stdout)
    (d/f'curl{n}.stderr').write_bytes(cp.stderr)
    (d/f'curl{n}.exit').write_text(str(cp.returncode)+'\n')
    print('GET',path,port,'curl',cp.returncode,len(cp.stdout),'bytes',flush=True)
