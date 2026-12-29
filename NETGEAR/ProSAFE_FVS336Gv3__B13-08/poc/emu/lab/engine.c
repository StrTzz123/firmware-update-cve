/* Guest OpenSSL 0.9.8 dynamic ENGINE for Malta.
 * Back the device's expected engine ID with the standard software methods
 * from the guest's own libcrypto. No cipher or authentication policy changes.
 */
typedef struct engine_st ENGINE;
typedef struct rsa_meth_st RSA_METHOD;
typedef struct dsa_method DSA_METHOD;
typedef struct dh_method DH_METHOD;
extern const RSA_METHOD *RSA_PKCS1_SSLeay(void);
extern const DSA_METHOD *DSA_OpenSSL(void);
extern const DH_METHOD *DH_OpenSSL(void);
extern int ENGINE_set_id(ENGINE *,const char *);
extern int ENGINE_set_name(ENGINE *,const char *);
extern int ENGINE_set_RSA(ENGINE *,const RSA_METHOD *);
extern int ENGINE_set_DSA(ENGINE *,const DSA_METHOD *);
extern int ENGINE_set_DH(ENGINE *,const DH_METHOD *);
extern int strcmp(const char *,const char *);
extern int write(int,const void *,unsigned int);
unsigned long v_check(unsigned long version) {
    return version == 0x00020000UL ? version : 0;
}
int bind_engine(ENGINE *engine,const char *id,const void *fns) {
    (void) fns;
    if (!engine || (id && strcmp(id,"octeon"))) return 0;
    if (!ENGINE_set_id(engine,"octeon") ||
        !ENGINE_set_name(engine,"Malta lab - OpenSSL software methods") ||
        !ENGINE_set_RSA(engine,RSA_PKCS1_SSLeay()) ||
        !ENGINE_set_DSA(engine,DSA_OpenSSL()) ||
        !ENGINE_set_DH(engine,DH_OpenSSL())) return 0;
    const char note[]="[lab] OpenSSL ENGINE loaded (guest libcrypto software)\n";
    write(2,note,sizeof note-1);
    return 1;
}
