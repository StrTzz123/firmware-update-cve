/* Volatile configuration store for the lab initramfs only. The firmware
 * populates its own defaults. No flash, ioctl, erase, or persistent commit.
 * Freestanding build to use the target's stock uClibc. */
extern void *fopen(const char *, const char *);
extern unsigned fread(void *,unsigned,unsigned,void *);
extern unsigned fwrite(const void *,unsigned,unsigned,void *);
extern int fclose(void *);
extern int rename(const char *,const char *);
extern int snprintf(char *,unsigned,const char *,...);
extern int getpid(void);
extern unsigned strlen(const char *);
#define SIZE 12288
static char ring[32][SIZE];
static unsigned cursor;

static int path_for(char *dest,int bank,const char *key) {
    if (!key || !*key || (unsigned)bank > 65535) return -1;   /* the firmware uses bank 2860 */
    unsigned i=0;
    while(key[i]) {
        if (i>196 || key[i]=='/' || (unsigned char)key[i]<32) return -1;
        ++i;
    }
    int n=snprintf(dest,240,"/lab/state/b%u_%s",(unsigned)bank,key);
    return n>0 && n<240 ? 0 : -1;
}
char *nvram_bufget(int bank,const char *key) {
    char path[240];
    char *v=ring[cursor++ % 32];
    v[0]=0;
    if (path_for(path,bank,key)) return v;
    void *f=fopen(path,"rb");
    if (f) { unsigned n=fread(v,1,SIZE-1,f); v[n]=0; fclose(f); }
    return v;
}
char *nvram_get(int bank,const char *key) { return nvram_bufget(bank,key); }
int nvram_bufset(int bank,const char *key,const char *v) {
    char path[240],temp[64];
    if(path_for(path,bank,key) || !v) return -1;
    unsigned n=strlen(v);
    if(n>=SIZE) return -1;
    snprintf(temp,sizeof(temp),"/lab/state/.tmp_%d",getpid());
    void *f=fopen(temp,"wb");
    if(!f) return -1;
    unsigned done=fwrite(v,1,n,f);
    if(fclose(f) || done!=n) return -1;
    return rename(temp,path);
}
int nvram_set(int bank,const char *key,const char *v) { return nvram_bufset(bank,key,v); }
int nvram_init(int bank) { return 0; }
int nvram_close(int bank) { return 0; }
int nvram_commit(int bank) { return 0; }
