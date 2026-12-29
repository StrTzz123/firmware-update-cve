/* Guest-only lab model for the B10-04 PoC (extends the Codex devices.c, emulation_evidence/malta/).
 *
 * Preloaded with LD_PRELOAD into the vendor userland (unmodified goahead / busybox / nvram_daemon):
 *   - /dev/nvram, /dev/gpio, /dev/watchdog ioctl()   (Codex model, IDLE_RESET + IDLE_KEYS)
 *   - /dev/mtd[0-2] ioctl(): MEMGETINFO / MEMUNLOCK / MEMERASE so that the vendor's in-process
 *     mtd_write() (real read/lseek/write syscalls) stores the "flashed" bytes in regular files
 *     /dev/mtd/0..2 instead of SPI NOR chips.  MEMERASE fills the range with 0xff as a NOR erase does.
 *     Every call is logged to ttyS1.
 *   - /proc/mtd is served from the lab partition table /lab/proc_mtd (lab kernel has no MTD core).
 *   - reboot(): logged and ignored, so the VM stays up after the vendor's SystemReboot() and the
 *     captured "flash" can be hashed.  (busybox init's own reboot(RB_DISABLE_CADT) at start-up is
 *     intercepted as well; it only toggles the Ctrl-Alt-Del behaviour.)
 * No vendor binary is modified. */
extern int syscall(int,...);
extern int snprintf(char*,unsigned,const char*,...);
extern int readlink(const char*,char*,unsigned);
extern int strcmp(const char*,const char*);
extern int strncmp(const char*,const char*,unsigned);
extern char *strchr(const char*,int);
extern unsigned int strlen(const char*);
extern unsigned int strcspn(const char*,const char*);
extern void *memcpy(void*,const void*,unsigned int);
extern void *memset(void*,int,unsigned int);
extern int open(const char*,int,...);
extern int close(int);
extern long write(int,const void*,unsigned int);
extern long read(int,void*,unsigned int);
extern long lseek(int,long,int);
extern void *fopen(const char*,const char*);
extern int fclose(void*);
extern char *fgets(char*,int,void*);
extern int fprintf(void*,const char*,...);
struct query {int zone, result; char *key, *value;};
static const unsigned char ff[1024]={ [0 ... 1023]=0xff };
static void log2(const char *a,const char *b,const char *c){
    int fd=open("/dev/ttyS1",1);
    if(fd<0)return;
    write(fd,"[lab] ",6);if(a)write(fd,a,strlen(a));
    if(b)write(fd,b,strlen(b));
    if(c)write(fd,c,strlen(c));
    write(fd,"\n",1);close(fd);
}
static int nv(unsigned op,struct query *q){
    if(!q || op<1 || op>5) return -1; /* no factory or RF emulation */
    if(op==4) return 0;
    if(q->zone<0 || q->zone>3) return -1;
    char path[40];
    snprintf(path,sizeof(path),"/lab/nv-%d",q->zone);
    if(op==3 || op==5){
        void *f=fopen(path,op==5 ? "w":"a");
        if(!f) return -1;
        if(op==3 && q->key && q->value) fprintf(f,"%s=%s\n",q->key,q->value);
        return fclose(f);
    }
    if(!q->value) return -1;
    q->result=0;
    q->value[0]=q->value[1]=0;
    char buf[1100]; unsigned pos=0;
    void *f=fopen(path,"r");
    if(!f) return 0;
    while(fgets(buf,sizeof(buf),f)){
        buf[strcspn(buf,"\r\n")]=0;
        char *eq=strchr(buf,'=');
        if(!eq || buf[0]=='#') continue;
        if(op==2){
            unsigned k=strlen(buf)+1;
            if(pos+k>=4000) break;
            memcpy(q->value+pos,buf,k);
            pos+=k; q->value[pos]=0;
        }else{
            *eq++=0;
            if(q->key && strcmp(buf,q->key)==0)
                snprintf(q->value,1024,"%s",eq);
        }
    }
    fclose(f);
    return 0;
}
static int mtd_ioctl(int fd,const char *file,unsigned request,void *arg){
    unsigned *u=(unsigned*)arg;
    unsigned n=file[strlen(file)-1]-'0';
    unsigned sizes[3]={0x40000,0xe0000,0x6e0000};   /* Bootloader, Kernel, RootFS (8 MiB SPI NOR layout) */
    char line[96];
    if(request==0x40204d01){                         /* MEMGETINFO */
        if(!arg) return -1;
        memset(u,0,32);
        u[0]=3; u[1]=0x800;                          /* type=MTD_NORFLASH, flags=MTD_WRITEABLE */
        u[2]=n<3?sizes[n]:0x800000; u[3]=0x10000; u[4]=1;
        snprintf(line,sizeof(line),"mtd ioctl MEMGETINFO %s size=0x%x erasesize=0x%x",file,u[2],u[3]);
        log2(line,0,0); return 0;
    }
    /* MEMERASE = _IOW('M',02,erase_info_user): 0x80084d02 on MIPS o32, 0x40084d02 on x86 */
    if(request==0x80084d02 || request==0x40084d02){
        unsigned start=u[0],len=u[1],left=len; long pos,cur;
        /* a real MTD char device keeps the file position across MEMERASE: save it, the vendor's
         * mtd_write() relies on it (erase block n, then write() the data of block n) */
        cur=lseek(fd,0,1);
        lseek(fd,start,0);
        while(left){ unsigned c=left>sizeof(ff)?sizeof(ff):left; long w=write(fd,ff,c); if(w<=0)break; left-=c; }
        pos=lseek(fd,0,1);
        lseek(fd,cur,0);
        snprintf(line,sizeof(line),"mtd ioctl MEMERASE   %s start=0x%x length=0x%x (erased to 0xff, file now 0x%lx bytes)",file,start,len,pos);
        log2(line,0,0); return 0;
    }
    if(request==0x80084d06){ snprintf(line,sizeof(line),"mtd ioctl MEMUNLOCK  %s start=0x%x length=0x%x",file,u[0],u[1]); log2(line,0,0); return 0; }
    if(request==0x40084d05){ snprintf(line,sizeof(line),"mtd ioctl MEMLOCK   %s",file); log2(line,0,0); return 0; }
    snprintf(line,sizeof(line),"mtd ioctl 0x%x on %s (ignored)",request,file); log2(line,0,0); return 0;
}
/* libc's own fopen/open are fetched from libc.so.0 with dlopen so that this wrapper does not recurse. */
extern void *dlopen(const char*,int);
extern void *dlsym(void*,const char*);
static void *r_fopen(const char *path,const char *mode){
    static void *(*real)(const char*,const char*);
    if(!real){ void *h=dlopen("libc.so.0",2); if(h) real=(void *(*)(const char*,const char*))dlsym(h,"fopen"); }
    if(!real) return 0;
    return real(path,mode);
}
void *fopen(const char *path,const char *mode){
    if(path && !strcmp(path,"/proc/mtd")) path="/lab/proc_mtd";
    return r_fopen(path,mode);
}
int open(const char *path,int flags,...){
    static int (*real)(const char*,int,...);
    if(!real){ void *h=dlopen("libc.so.0",2); if(h) real=(int (*)(const char*,int,...))dlsym(h,"open"); }
    if(!real) return -1;
    if(path && !strcmp(path,"/proc/mtd")) path="/lab/proc_mtd";
    return real(path,flags,0666);
}
int reboot(int cmd){
    char line[96],who[32]; int n=0,f;
    who[0]=0;
    f=open("/proc/self/comm",0);
    if(f>=0){ n=(int)read(f,who,sizeof(who)-1); close(f); }
    if(n>0){ who[n]=0; if(n>1 && who[n-1]=='\n') who[n-1]=0; }
    snprintf(line,sizeof(line),"reboot(0x%08x %s) intercepted, caller=<%s>: the VM stays up",
             cmd,cmd==0x01234567?"RB_AUTO_BOOT":cmd==0x89abcdef?"RB_ENABLE_CADT":cmd==0?"RB_DISABLE_CADT":"?",who);
    log2(line,0,0);
    return 0;
}
int ioctl(int fd,unsigned request,void *arg){
    char p[44],file[80];
    snprintf(p,sizeof(p),"/proc/self/fd/%d",fd);
    int n=readlink(p,file,sizeof(file)-1);
    if(n>0){
        file[n]=0;
        if(!strncmp(file,"/dev/mtd",8)) return mtd_ioctl(fd,file,request,arg);
        if(!strcmp(file,"/dev/gpio")) {
#ifdef IDLE_RESET
            /* Active-low reset button released on this board. */
            if(request==0xef && arg) *(unsigned *)arg=1;
#endif
#ifdef IDLE_KEYS
            /* Button idle (active low) and link present (active high). */
            if((request==0xf2 || request==0xeb) && arg) *(unsigned *)arg=1;
#endif
            return 0;
        }
#ifdef IDLE_KEYS
        if(!strcmp(file,"/dev/watchdog")) return 0;
#endif
        if(!strcmp(file,"/dev/nvram")) return nv(request,(struct query*)arg);
    }
    return syscall(4054,fd,request,arg);
}
