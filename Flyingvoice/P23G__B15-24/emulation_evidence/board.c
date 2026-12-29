/* Volatile Malta compatibility data for the vendor GoAhead process only.
 * Three P2X capacities from /etc_ro/p2x_flyingvoice_device_init.sh.
 * All unrelated requests and all writes remain with the firmware libraries.
 */
extern void *dlsym(void *,const char *);
extern int strcmp(const char *,const char *);
extern char *strcpy(char *,const char *);
extern int dprintf(int,const char *,...);
#define NEXT ((void *)-1L)
static void note(const char *k, const char *v) {
    static unsigned int count;
    if (count++ < 32) dprintf(2,"[LAB-board] %s=%s\n",k,v);
}
int dev_manager_status_get(const char *key, char *dst) {
    const char *v=0;
    if (key && dst) {
        if (!strcmp(key,"now_max_callnumber")) v="200";
        else if (!strcmp(key,"limit_max_callnumber")) v="1000";
        else if (!strcmp(key,"phonebook_num_size")) v="2000";
        else if (!strcmp(key,"lan_if")) v="eth0";
    }
    if(v){strcpy(dst,v); note(key,v); return 0;}
    typedef int (*getfn)(const char *,char *);
    getfn next=(getfn)dlsym(NEXT,"dev_manager_status_get");
    return next ? next(key,dst) : -1;
}
static char *board_network(const char *fn,int index,const char *key) {
    static char port[32]="80",ip[32]="10.0.2.15",mask[32]="255.255.255.0";
    char *v=0;
    if (key) {
        if (!strcmp(key,"lan_webport") || !strcmp(key,"DBID_WEB_PORT")) v=port;
        else if (!strcmp(key,"lan_ipaddr")) v=ip;
        else if (!strcmp(key,"lan_netmask")) v=mask;
    }
    if(v){note(key,v);return v;}
    typedef char *(*getfn)(int,const char *);
    getfn next=(getfn)dlsym(NEXT,fn);
    return next ? next(index,key) : (char *)0;
}
char *nvram_get(int index,const char *key){return board_network("nvram_get",index,key);}
char *nvram_bufget(int index,const char *key){return board_network("nvram_bufget",index,key);}
