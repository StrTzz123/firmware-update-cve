"""Unpack the build subset of the pinned Linux tree on the remote filesystem."""
import pathlib,os,tarfile,sys,concurrent.futures,threading
root='linux-6.1.100'
areas=('arch/arm/','tools/include/','tools/scripts/','tools/build/','tools/lib/subcmd/','tools/arch/arm/')
drivers=('amba','base','bus','char','clk','clocksource','cpuidle','dma','firmware','gpio','hwspinlock','iommu','irqchip','of','pinctrl','power','regulator','reset','rtc','soc','tty','virtio','watchdog','block','md','mtd','mailbox','perf','misc','cache','cpufreq','nvmem','memory','connector','mux','pwm','clocksource','hwmon','input','pci','pnp','platform','ras','ptp','pps','thermal','vfio','irqchip','hwtracing','leds')
skip={'Documentation','sound','samples','rust','LICENSES'}
def want(p):
    if '/' not in p or os.path.basename(p).startswith(('Kconfig','Makefile','Kbuild')): return True
    if p.startswith('arch/arm/boot/dts/'): return False
    if p.startswith(areas): return True
    if p.startswith('drivers/'):
        return p.split('/')[1] in drivers or p.startswith(('drivers/net/virtio','drivers/net/net','drivers/net/loopback','drivers/net/dummy','drivers/net/tun.','drivers/net/ethernet/eth','drivers/net/Space','drivers/net/mii','drivers/net/phy/','drivers/net/mdio/'))
    return p.split('/')[0] not in skip|{'arch','tools'}
sem=threading.Semaphore(192)
def put(name,content,mode):
    try:
        with open(name,'wb') as f: f.write(content)
        if mode&0o111: os.chmod(name,0o755)
    finally: sem.release()
with tarfile.open(fileobj=sys.stdin.buffer,mode='r|',bufsize=512*1024) as t, concurrent.futures.ThreadPoolExecutor(12) as pool:
    dirs=set()
    futures=[]
    for f in t:
        if not f.name.startswith(root+'/') or '..' in f.name.split('/'): continue
        if not f.isfile() or not want(f.name[len(root)+1:]): continue
        parent=os.path.dirname(f.name)
        if parent not in dirs:
            os.makedirs(parent,exist_ok=True)
            dirs.add(parent)
        sem.acquire()
        futures.append(pool.submit(put,f.name,t.extractfile(f).read(),f.mode))
    for fut in futures: fut.result()
    print(len(futures),'files')
