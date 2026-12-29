/* _emu_helper.c - emulation bootstrap for B11-30 (NOT part of the vendor firmware).
 *
 * The vendor config DB is a SysV shared-memory segment keyed by ftok("/cfgshm",1).
 * On a real device it is created by initd and the factory default account
 * (admin/admin) is written by libfds' fds_sys_localuser_dfltEntry_init().
 * In the QEMU emulation initd cannot run (it needs the Realtek switch kernel
 * drivers), so this tiny program calls the SAME two vendor functions and then
 * stays alive to keep the SHM segment attached for the CGI processes.
 */
extern int cfg_init(void);
extern int fds_sys_localuser_dfltEntry_init(void);
extern int puts(const char *);
extern int pause(void);

int helper_main(int argc, char **argv)
{
    int r = cfg_init();
    if (r != 0) {
        puts("[helper] cfg_init failed");
        return 2;
    }
    fds_sys_localuser_dfltEntry_init();
    puts("[helper] fds_sys_localuser_dfltEntry_init done");
    for (;;)
        pause();
    return 0;
}
