/* In-guest serial endpoints only. Provide terminals, no PTZ responses. */
extern int openpty(int *, int *, char *, void *, void *);
extern int symlink(const char *, const char *);
extern void perror(const char *);
extern int pause(void);
extern void _exit(int) __attribute__((noreturn));
void _start(void) {
    const char *paths[] = {"/dev/ttyS0","/dev/ttyS1","/dev/ttyS2","/dev/ttyS3","/dev/rs485"};
    for (unsigned i=0; i<sizeof(paths)/sizeof(paths[0]); i++) {
        char name[128]; int master,slave;
        if (openpty(&master,&slave,name,0,0) || symlink(name,paths[i])) {
            perror(paths[i]);
            _exit(1);
        }
    }
    for (;;) pause();
}
