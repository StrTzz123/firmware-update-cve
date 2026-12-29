/* Minimal ARM EABI init for the disk-format control only. No vendor code. */
typedef unsigned long U;
static long syscall5(long nr,U a,U b,U c,U d,U e) {
    register U r0 __asm__("r0")=a, r1 __asm__("r1")=b, r2 __asm__("r2")=c;
    register U r3 __asm__("r3")=d, r4 __asm__("r4")=e, r7 __asm__("r7")=nr;
    __asm__ volatile ("svc 0" : "+r"(r0) : "r"(r1),"r"(r2),"r"(r3),"r"(r4),"r"(r7) : "memory", "cc");
    return (long)r0;
}
#define call(n,a,b,c) syscall5(n,(U)(a),(U)(b),(U)(c),0,0)
static void say(const char *s) {
    int n=0; while(s[n]) n++;
    call(4,1,s,n);
}
static void number(long x) {
    char s[16]; int p=15; s[p]=0;
    if(x<0) { say("-"); x=-x; }
    do {s[--p]='0'+(x%10); x/=10;} while(x);
    say(s+p); say("\n");
}
static void show(const char *path) {
    say(path); say("\n");
    int fd=call(5,path,0,0); char b[1024]; long n;
    if(fd<0) {number(fd); return;}
    while((n=call(3,fd,b,sizeof(b)))>0) call(4,1,b,n);
    call(6,fd,0,0);
}
static void load(const char *path) {
    long fd=call(5,path,0,0);
    say("finit_module "); say(path); say(" rc=");
    if(fd<0) { number(fd); return; }
    number(call(379,fd,"",0));
    call(6,fd,0,0);
}
static void mountfs(const char *fs,const char *dir) {
    long r=syscall5(21,(U)fs,(U)dir,(U)fs,0,0);
    if(r) {say("mount ");say(fs);say(" rc=");number(r);}
}
void _start(void) {
    mountfs("devtmpfs","/dev");
    long con=call(5,"/dev/console",2,0);
    if(con>=0) for(int i=0;i<=2;i++) call(63,con,i,0);
    say("CONTROL ONLY - diagnostic PID 1 running. Firmware is a read-only disk.\n");
    mountfs("proc","/proc"); mountfs("sysfs","/sys");
    load("/virtio_mmio.ko"); load("/virtio_blk.ko");
    long t[2]={2,0}; call(162,t,0,0);
    show("/proc/partitions"); show("/sys/block/vda/ro"); show("/sys/block/vda/size");
    int fd=call(5,"/dev/vda",0,0);
    if(fd>=0) {
        unsigned char b[16]; long n=call(3,fd,b,sizeof(b));
        const char *hex="0123456789abcdef";
        say("vda first bytes: ");
        for(int i=0;i<n;i++){
            char s[4]={hex[b[i]>>4],hex[b[i]&15],' ',0};say(s);
        }
        say("\n");call(6,fd,0,0);
    } else { say("open /dev/vda rc=");number(fd); }
    say("CONTROL END - poweroff\n");
    call(88,0xfee1dead,0x28121969,0x4321fedc);
    for(;;) call(29,0,0,0);
}
