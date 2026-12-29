/* Guest only: one volatile NOR Config partition for the AP's MTD library.
 * Keep the vendor NVRAM routines, file format and factory initializer intact. */
extern int strcmp(const char *,const char *);
extern void *fopen64(const char *,const char *);
extern int snprintf(char *,unsigned int,const char *,...);
extern int readlink(const char *,char *,unsigned int);
extern int syscall(int,...);
extern int pwrite(int,const void *,unsigned int,long);
extern void *memset(void *,int,unsigned int);
extern int write(int,const void *,unsigned int);
#define BYTES 1048576u
void *fopen(const char *name,const char *mode) {
    return fopen64(!strcmp(name,"/proc/mtd")?"/b14-mtd":name,mode);
}
static int is_config(int fd) {
    char name[64],path[96];
    snprintf(name,sizeof(name),"/proc/self/fd/%d",fd);
    int n=readlink(name,path,sizeof(path)-1);
    if(n<0) return 0;
    path[n]=0;
    return !strcmp(path,"/dev/mtd0");
}
int ioctl(int fd,unsigned long request,void *arg) {
    if((request & 0xff00) == 0x4d00 && is_config(fd)) {
        unsigned *v=arg;
        switch(request & 255) {
        case 1: /* MEMGETINFO */
            memset(v,0,32); *(unsigned char *)v=3;
            v[1]=0xc00; v[2]=BYTES; v[3]=65536; v[4]=1; return 0;
        case 2: { /* MEMERASE */
            if (v[0] > BYTES || v[1] > BYTES-v[0]) return -1;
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
