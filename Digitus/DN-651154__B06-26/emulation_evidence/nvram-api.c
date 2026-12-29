/* Guest-only public API for programs that bind the library's internal
 * storage functions locally. Never supply a synthetic configuration. */
#include "nvram-ram.c"
extern int atoi(const char*),strcmp(const char*,const char*);
char *nvram_get(const char *k){return nvram_get_(k);}
char *nvram_safe_get(const char *k){char *s=nvram_get_(k);return s?s:"";}
char *nvram_get_default(const char *k,char *d){char *s=nvram_get_(k);return s?s:d;}
int nvram_get_int_default(const char *k,int d){char *s=nvram_get_(k);return s?atoi(s):d;}
int nvram_get_int(const char *k){return nvram_get_int_default(k,0);}
int nvram_safe_get_int(const char *k,int d,int low,int high){
    int n=nvram_get_int(k);return n<low||n>high?d:n;
}
int nvram_match(const char *k,const char *v){
    char *s=nvram_get_(k);return s && v && !strcmp(s,v);
}
int nvram_set(const char *k,const char *v){return _nvram_set(k,v,0);}
int nvram_set_temp(const char *k,const char *v){return _nvram_set(k,v,1);}
int nvram_unset(const char *k){return _nvram_set(k,0,0);}
int nvram_set_int(const char *k,int n){
    char b[32];snprintf(b,sizeof b,"%d",n);return nvram_set(k,b);
}
int nvram_set_int_temp(const char *k,int n){return nvram_set_int(k,n);}
int nvram_set_list_add_temp(const char *k,const char *v){
    char *old=nvram_safe_get(k);
    if (!v || !*v) return -1;
    unsigned l=strlen(v);
    for (char *p=old; *p;) {
        while (*p==' ') ++p;
        unsigned i=0;
        while (p[i] && p[i]!=' ') ++i;
        if (i==l) {
            unsigned j=0;
            while (j<i && p[j]==v[j]) ++j;
            if (j==i) return 0;
        }
        p+=i;
    }
    char b[SIZE];int n=snprintf(b,sizeof b,"%s%s%s",old,*old?" ":"",v);
    return (n<0 || n>=SIZE)?-1:nvram_set_temp(k,b);
}
