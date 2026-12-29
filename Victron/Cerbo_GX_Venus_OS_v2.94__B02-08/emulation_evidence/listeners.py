# Tag the VM's listening sockets from /proc when BusyBox lacks netstat -p.
import os, glob
sockets={}
for proto in ('tcp','tcp6','udp','udp6'):
    path='/proc/net/'+proto
    if not os.path.exists(path): continue
    for line in open(path).readlines()[1:]:
        fields=line.split()
        if fields[3] != ('0A' if proto.startswith('tcp') else '07'):
            continue
        sockets['socket:['+fields[9]+']']=(proto,int(fields[1].split(':')[1],16))
for proc in glob.glob('/proc/[0-9]*'):
    for fd in glob.glob(proc+'/fd/*'):
        try:
            key=os.readlink(fd)
            if key in sockets:
                print(*sockets[key],os.path.basename(proc),os.readlink(proc+'/exe'),key)
        except OSError: pass
