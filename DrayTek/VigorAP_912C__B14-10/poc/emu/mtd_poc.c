/* Guest only: volatile stand-in MTD partitions for the AP's MTD library.
 * Derived from emulation_evidence/mtd.c (Codex). Differences:
 *   - a second partition /dev/mtd1 labelled "firmware" (16 MiB RAM file) was added so that
 *     the vendor `mtd erase firmware` / `mtd -n write - firmware` calls issued by goahead's
 *     setFwbyApm handler have a target whose bytes can be dumped afterwards.
 * Vendor NVRAM routines, file formats and the factory initializer stay intact. */
extern int strcmp(const char *,const char *);
extern void *fopen64(const char *,const char *);
extern int snprintf(char *,unsigned int,const char *,...);
extern int readlink(const char *,char *,unsigned int);
extern int syscall(int,...);
extern int pwrite(int,const void *,unsigned int,long);
extern void *memset(void *,int,unsigned int);
#define CFG_BYTES 1048576u
#define FW_BYTES  16777216u
void *fopen(const char *name,const char *mode) {
    return fopen64(!strcmp(name,"/proc/mtd")?"/b14-mtd":name,mode);
}
/* 0 = not an emulated partition, 1 = Config (/dev/mtd0), 2 = firmware (/dev/mtd1) */
static int part(int fd) {
    char name[64],path[96];
    snprintf(name,sizeof(name),"/proc/self/fd/%d",fd);
    int n=readlink(name,path,sizeof(path)-1);
    if(n<0) return 0;
    path[n]=0;
    if(!strcmp(path,"/dev/mtd0")) return 1;
    if(!strcmp(path,"/dev/mtd1")) return 2;
    return 0;
}
int ioctl(int fd,unsigned long request,void *arg) {
    int p=part(fd);
    if((request & 0xff00) == 0x4d00 && p) {
        unsigned *v=arg;
        unsigned bytes = p==1 ? CFG_BYTES : FW_BYTES;
        switch(request & 255) {
        case 1: /* MEMGETINFO: type=MTD_NORFLASH(3), flags=0xc00, size, erasesize, writesize=1 */
            memset(v,0,32); *(unsigned char *)v=3;
            v[1]=0xc00; v[2]=bytes; v[3]=65536; v[4]=1; return 0;
        case 2: { /* MEMERASE: fill [start,start+len) with 0xFF */
            if (v[0] > bytes || v[1] > bytes-v[0]) return -1;
            char buf[1024];
            memset(buf,255,sizeof(buf));
            unsigned len=v[1],pos=v[0];
            while(len) {
                unsigned count=len>sizeof(buf)?sizeof(buf):len;
                if(pwrite(fd,buf,count,pos)!=(int)count) return -1;
                len-=count; pos+=count;
            }
            return 0;
        }
        case 6: /* MEMUNLOCK */
            return 0;
        }
    }
    return syscall(4054,fd,request,arg); /* Linux MIPS o32 ioctl */
}
