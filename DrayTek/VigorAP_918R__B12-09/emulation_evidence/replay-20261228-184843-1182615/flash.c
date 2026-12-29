/* ARM Linux EABI, for the temporary /b12/Config file in this guest only.
 * Basic NAND geometry from the UBI image. This does not model ECC or OOB.
 * Linux UAPI: mtd/mtd-abi.h, struct mtd_info_user and erase_info_user.
 */
typedef unsigned int u32;
extern int readlink(const char *,char *,unsigned);
extern int snprintf(char *,unsigned,const char *,...);
extern int strcmp(const char *,const char *);
extern int open(const char *,int,...);
extern int close(int);
extern int write(int,const void *,unsigned);
extern int lseek(int,int,int);
extern long syscall(long,...);
struct info { unsigned char type,pad[3]; u32 flags,size,erase,page,oob; unsigned long long padding; };
struct erase {u32 start,len;};
#define SIZE (2U*1024*1024)
static int is_config(int fd) {
    char path[48],dst[96];
    snprintf(path,sizeof path,"/proc/self/fd/%d",fd);
    int n=readlink(path,dst,sizeof dst-1);
    if(n<0) return 0;
    dst[n]=0;
    return !strcmp(dst,"/b12/Config");
}
static void trace(u32 op) {
    int f=open("/b12/flash.log",1|64|1024,0600);
    if(f>=0) {
        char msg[40];
        int n=snprintf(msg,sizeof msg,"Config ioctl 0x%08x\n",op);
        if(lseek(f,0,2)<16384) write(f,msg,n);
        close(f);
    }
}
int ioctl(int fd, unsigned op, void *arg) {
    if ((op & 0xff00)==0x4d00 && is_config(fd)) {
        trace(op);
        switch(op) {
        case 0x80204d01: /* MEMGETINFO */
            if(!arg) return -1;
            *(struct info *)arg=(struct info){.type=4,.flags=0x400,.size=SIZE,
                       .erase=131072,.page=2048,.oob=64};
            return 0;
        case 0x40084d0b: /* MEMGETBADBLOCK, all blocks healthy */
            return 0;
        case 0x40084d06: /* MEMUNLOCK */
        case 0x40084d05: /* MEMLOCK */
            return 0;
        case 0x40084d02: { /* MEMERASE on the guest RAM file */
            struct erase *e=arg;
            if(!e || e->start>SIZE || e->len>SIZE-e->start) return -1;
            int tmp=open("/b12/Config",1);
            if(tmp<0) return -1;
            if(lseek(tmp,e->start,0)<0) { close(tmp); return -1; }
            unsigned char page[2048];
            for (unsigned i=0;i<sizeof page;i++) page[i]=255;
            for (unsigned left=e->len;left;) {
                unsigned n=left>sizeof page?sizeof page:left;
                int wrote=write(tmp,page,n);
                if(wrote<=0) { close(tmp); return -1; }
                left-=wrote;
            }
            close(tmp);
            return 0;
        }}
    }
    return (int)syscall(54L,fd,op,arg); /* __NR_ioctl on 32-bit ARM */
}
