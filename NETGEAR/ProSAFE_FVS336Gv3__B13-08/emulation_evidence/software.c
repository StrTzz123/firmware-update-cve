/* Guest-only OpenSSL provider selection. Use the firmware's own OpenSSL
 * software engine in place of the Octeon accelerator, when available.
 * No SSL, cipher, certificate, entropy or authentication operations emulated. */
typedef struct engine_st ENGINE;
extern ENGINE *ENGINE_get_first(void);
extern ENGINE *ENGINE_get_next(ENGINE *);
extern const char *ENGINE_get_id(const ENGINE *);
extern int strcmp(const char *, const char *);
extern int write(int, const void *, unsigned int);
ENGINE *ENGINE_by_id(const char *id) {
    if (!id) return 0;
    const char *wanted = !strcmp(id,"octeon") ? "openssl" : id;
    for (ENGINE *e=ENGINE_get_first(); e; e=ENGINE_get_next(e)) {
        const char *name=ENGINE_get_id(e);
        if (name && !strcmp(name,wanted)) {
            if (wanted != id) {
                const char msg[]="[lab] using the OpenSSL software engine\n";
                write(2,msg,sizeof msg-1);
            }
            return e;
        }
    }
    return 0;
}
