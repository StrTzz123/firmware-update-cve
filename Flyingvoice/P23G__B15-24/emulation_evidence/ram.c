/* Volatile Malta compatibility data for the vendor GoAhead process only.
 * Three P2X capacities from /etc_ro/p2x_flyingvoice_device_init.sh.
 * All unrelated requests and all writes remain with the firmware libraries.
 */
extern void *dlsym(void *,const char *);
extern int strcmp(const char *,const char *);
extern char *strcpy(char *,const char *);
extern int dprintf(int,const char *,...);
#define NEXT ((void *)-1L)
extern char *strstr(const char *,const char *);
extern int *__errno_location(void);
static void watch(const char *fn,const char *k) {
    static unsigned count;
    if (!k || count>=200) return;
    if (strstr(k,"pass")||strstr(k,"PASS")||strstr(k,"PWD")||strstr(k,"pwd")||
        strstr(k,"user")||strstr(k,"USER")||strstr(k,"auth")||strstr(k,"AUTH")||
        strstr(k,"key")||strstr(k,"KEY")||strstr(k,"SECRET")||strstr(k,"secret")) return;
    if (*k) {
        ++count;
        dprintf(2,"[LAB-query] %s %.56s\n",fn,k);
    }
}
static void note(const char *k, const char *v) {
    static unsigned int count;
    if (count++ < 32) dprintf(2,"[LAB-board] %s=%s\n",k,v);
}
int dev_manager_status_get(const char *key, char *dst) {
    watch("status",key);
    const char *v=0;
    if (key && dst) {
        if (!strcmp(key,"now_max_callnumber")) v="200";
        else if (!strcmp(key,"limit_max_callnumber")) v="1000";
        else if (!strcmp(key,"phonebook_num_size")) v="2000";
        else if (!strcmp(key,"lan_if")) v="eth0";
        else if (!strcmp(key,"has_ipv6")) v="0";
        else if (!strcmp(key,"lan_with_ip_in_bridge")) v="1";
    }
    if(v){strcpy(dst,v); note(key,v); return 0;}
    typedef int (*getfn)(const char *,char *);
    getfn next=(getfn)dlsym(NEXT,"dev_manager_status_get");
    return next ? next(key,dst) : -1;
}
static struct {const char *key; char value[64];} defaults[]={
    {"WebInit",""},{"OperationMode",""},{"lan_netmask",""},{"lan_webport",""},
    {"DBID_WEB_PORT",""},{"DBID_WEB_HTTP_DISABLE",""},{"DBID_WEB_SSL_DISABLE",""}
};
extern char *fgets(char *,int,void *);
extern int fclose(void *);
extern void *fopen(const char *,const char *);
extern char *strchr(const char *,int);
extern unsigned int strlen(const char *);
static int loaded=0;
static int read_factory(void){
    const char *paths[]={"/etc_ro/system_default","/etc_ro/ipphone/ipphone_default","/etc_ro/FLYINGVOICE_default","/etc_ro/p2x_flyingvoice_default",0};
    char line[4096];
    if(loaded) return 0;
    for(int i=0;paths[i];++i){
        void *fp=fopen(paths[i],"r");
        if(!fp) return -1;
        while(fgets(line,sizeof(line),fp)){
            char *eq=strchr(line,'=');
            if(!eq) continue;
            *eq++=0;
            for(unsigned j=0;j<sizeof(defaults)/sizeof(defaults[0]);++j){
                if(strcmp(line,defaults[j].key)) continue;
                char *end=strchr(eq,'\r'); if(end) *end=0;
                end=strchr(eq,'\n'); if(end) *end=0;
                if(strlen(eq)<sizeof(defaults[j].value)) strcpy(defaults[j].value,eq);
                break;
            }
        }
        fclose(fp);
    }
    for(unsigned j=0;j<sizeof(defaults)/sizeof(defaults[0]);++j) if(!defaults[j].value[0]) return -1;
    loaded=1;
    return 0;
}
int nvram_init(int index) {
    int rc=read_factory();
    dprintf(2,"[LAB-ram] nvram_init index=%d factory_rc=%d\n",index,rc);
    return rc;
}
static char *board_network(const char *fn,int index,const char *key) {
    static char port[32]="80",ip[32]="10.0.2.15",mask[32]="255.255.255.0";
    static char zero[32]="0", one[32]="1";
    watch(fn,key);
    if(key && !read_factory()){
        for(unsigned j=0;j<sizeof(defaults)/sizeof(defaults[0]);++j)
            if(!strcmp(key,defaults[j].key)){note(key,defaults[j].value); return defaults[j].value;}
    }
    char *v=0;
    if (key) {
        if (!strcmp(key,"lan_webport") || !strcmp(key,"DBID_WEB_PORT")) v=port;
        else if (!strcmp(key,"lan_ipaddr")) v=ip;
        else if (!strcmp(key,"lan_netmask")) v=mask;
        else if (!strcmp(key,"DBID_WEB_HTTP_DISABLE") || !strcmp(key,"DBID_WEB_SSL_DISABLE")) v=zero;
        else if (!strcmp(key,"OperationMode")) v=one;
    }
    if(v){note(key,v);return v;}
    typedef char *(*getfn)(int,const char *);
    getfn next=(getfn)dlsym(NEXT,fn);
    return next ? next(index,key) : (char *)0;
}
char *nvram_get(int index,const char *key){return board_network("nvram_get",index,key);}
char *nvram_bufget(int index,const char *key){return board_network("nvram_bufget",index,key);}

/* Keep socket behavior unchanged. Record AF_INET and AF_INET6 listeners only. */
int bind(int fd,const void *sa,unsigned len){
    typedef int (*call)(int,const void *,unsigned);
    int r=((call)dlsym(NEXT,"bind"))(fd,sa,len);
    int e=*__errno_location();
    const unsigned char *p=sa;
    if (p && len>=4 && (p[0]==2 || p[0]==10))
        dprintf(2,"[LAB-net] bind fd=%d family=%d port=%d rc=%d errno=%d\n",fd,p[0],p[2]*256+p[3],r,r?e:0);
    *__errno_location()=e;
    return r;
}
int listen(int fd,int n){
    typedef int (*call)(int,int);
    int r=((call)dlsym(NEXT,"listen"))(fd,n);
    int e=*__errno_location();
    dprintf(2,"[LAB-net] listen fd=%d backlog=%d rc=%d errno=%d\n",fd,n,r,r?e:0);
    *__errno_location()=e;
    return r;
}

/* Record startup resource failures in the guest, never file contents. */
extern void vsyslog(int,const char *,__builtin_va_list);
extern int getpid(void);
static int filtered(const char *p){
    return !p || strstr(p,"nvram") || strstr(p,"fv_devmanage") || strstr(p,"passwd") ||
       strstr(p,"key") || strstr(p,"auth") || strstr(p,"shadow") || strstr(p,"cert");
}
static void missing(const char *fn,const char *p) {
    static int count;
    int e=*__errno_location();
    if (count<40 && !filtered(p)) {
        count++;
        dprintf(2,"[LAB-file] %s %.90s errno=%d\n",fn,p,e);
    }
    *__errno_location()=e;
}
void *fopen(const char *p,const char *m) {
    typedef void *(*call)(const char *,const char *);
    void *r=((call)dlsym(NEXT,"fopen"))(p,m);
    if(!r) missing("fopen",p);
    return r;
}
int open(const char *p,int flags,...) {
    typedef int (*call)(const char *,int,...);
    int m=0;
    if(flags & 0x100) {
        __builtin_va_list ap; __builtin_va_start(ap,flags);
        m=__builtin_va_arg(ap,int); __builtin_va_end(ap);
    }
    int r=((call)dlsym(NEXT,"open"))(p,flags,m);
    if(r<0) missing("open",p);
    return r;
}
int socket(int family,int type,int protocol){
    typedef int (*call)(int,int,int);
    int r=((call)dlsym(NEXT,"socket"))(family,type,protocol);
    int e=*__errno_location();
    if(family==2||family==10||r<0)
        dprintf(2,"[LAB-net] socket family=%d type=%d fd=%d errno=%d\n",family,type,r,r<0?e:0);
    *__errno_location()=e;
    return r;
}
void syslog(int prio,const char *fmt,...) {
    __builtin_va_list ap;
    __builtin_va_start(ap,fmt);
    int e=*__errno_location();
    if(!filtered(fmt)) dprintf(2,"[LAB-syslog] pid=%d priority=%d format=%.120s\n",getpid(),prio,fmt);
    *__errno_location()=e;
    vsyslog(prio,fmt,ap); __builtin_va_end(ap);
}
