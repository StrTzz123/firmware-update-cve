/* Guest-only model of RT5350 NVRAM and GPIO for BusyBox/uClibc.
 * Only the two named guest devices are simulated. No flash persistence.
 * All other file descriptors use the normal Linux/MIPS o32 ioctl syscall. */
extern int syscall(int,...);
extern int snprintf(char*,unsigned,const char*,...);
extern int readlink(const char*,char*,unsigned);
extern int strcmp(const char*,const char*);
extern char *strchr(const char*,int);
extern unsigned int strlen(const char*);
extern unsigned int strcspn(const char*,const char*);
extern void *memcpy(void*,const void*,unsigned int);
extern void *fopen(const char*,const char*);
extern int fclose(void*);
extern char *fgets(char*,int,void*);
extern int fprintf(void*,const char*,...);
struct query {int zone, result; char *key, *value;};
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
int ioctl(int fd,unsigned request,void *arg){
    char p[44],file[80];
    snprintf(p,sizeof(p),"/proc/self/fd/%d",fd);
    int n=readlink(p,file,sizeof(file)-1);
    if(n>0){
        file[n]=0;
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
