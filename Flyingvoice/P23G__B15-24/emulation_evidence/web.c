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
    if (!k || count>=70) return;
    if (strstr(k,"ipaddr") || strstr(k,"WEB_PORT") || strstr(k,"_if") ||
        strstr(k,"ip_type") || strstr(k,"_ip") || strstr(k,"_mode") ||
        strstr(k,"callnumber") || strstr(k,"_port") || strstr(k,"OperationMode") ||
        strstr(k,"HTTP_DISABLE") || strstr(k,"SSL_DISABLE") || strstr(k,"SSL_PORT")) {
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
static char *board_network(const char *fn,int index,const char *key) {
    static char port[32]="80",ip[32]="10.0.2.15",mask[32]="255.255.255.0";
    static char zero[32]="0", one[32]="1";
    watch(fn,key);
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
