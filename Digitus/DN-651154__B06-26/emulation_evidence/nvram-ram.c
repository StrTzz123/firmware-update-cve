/* Board storage for this short-lived QEMU guest. All values come from the
 * firmware. No host files, key logging, factory overrides or persistence. */
extern void *fopen(const char*,const char*);
extern int fclose(void*), unlink(const char*), rename(const char*,const char*);
extern int mkdir(const char*,unsigned), getpid(void);
extern int snprintf(char*,unsigned,const char*,...);
extern unsigned fread(void*,unsigned,unsigned,void*),fwrite(const void*,unsigned,unsigned,void*),strlen(const char*);
#define STORE "/lab/kv"
#define SIZE 4096
static int path_for(char *p,const char *key) {
    static const char hex[]="0123456789abcdef";
    if (!key || !key[0] || strlen(key)>120) return -1;
    int n=snprintf(p,256,STORE "/");
    while (*key) {
        unsigned char c=*key++;
        p[n++]=hex[c>>4];
        p[n++]=hex[c&15];
    }
    p[n]=0;
    return 0;
}
char *nvram_get_(const char *key) {
    static char slots[64][SIZE];
    static unsigned index;
    char path[256];
    if (path_for(path,key)) return 0;
    void *f=fopen(path,"rb");
    if (!f) return 0;
    char *dst=slots[index++%64];
    unsigned n=fread(dst,1,SIZE-1,f);
    fclose(f);
    dst[n]=0;
    return dst;
}
int _nvram_set(const char *key,const char *value,int ephemeral) {
    char path[256],tmp[64];
    if (path_for(path,key)) return -1;
    if (!value) { unlink(path); return 0; }
    unsigned len=strlen(value);
    if (len>=SIZE) return -1;
    mkdir(STORE,0700);
    snprintf(tmp,sizeof(tmp),"/lab/temp.%d",getpid());
    void *f=fopen(tmp,"wb");
    if (!f) return -1;
    int ok=fwrite(value,1,len,f)==len;
    if (fclose(f) || !ok) { unlink(tmp); return -1; }
    return rename(tmp,path);
}
int nvram_clear(void) {
    static unsigned generation;
    char tmp[64];
    snprintf(tmp,sizeof(tmp),"/lab/cleared.%d.%u",getpid(),generation++);
    rename(STORE,tmp);
    return mkdir(STORE,0700);
}
/* Write-through to the RAM store, never to flash. */
int nvram_commit(void) { return 0; }
