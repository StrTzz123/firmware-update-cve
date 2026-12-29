/* Board wiring for this server's qemu-system-mips 10.2.1 build only.
 * Uses exported QEMU board APIs in addition to the TCG plugin entry point.
 * No persistent backing. Never modify the input image. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <stddef.h>
#include <stdbool.h>
typedef struct { void (*notify)(void *,void *); void *next; void *prev; } Notifier;
extern void qemu_add_machine_init_done_notifier(Notifier *);
extern void *get_system_io(void), *get_system_memory(void);
extern void memory_region_init_alias(void *,void *,const char *,void *,uint64_t,uint64_t);
extern void memory_region_init_ram_ptr(void *,void *,const char *,uint64_t,void *);
extern void memory_region_set_readonly(void *,bool);
extern void memory_region_add_subregion_overlap(void *,uint64_t,void *,int);
typedef union { max_align_t align; unsigned char opaque[4096]; } Region;
static Region com[2],rom;
static unsigned char data[524288] __attribute__((aligned(4096)));
#include "nor.h"
#include "chip.h"
static void wire(void *self,void *arg) {
    void *sys=get_system_memory();
    for(int n=0;n<2;n++) {
        memory_region_init_alias(com+n,NULL,n?"bd-uart1":"bd-uart0",get_system_io(),n?0x2f8:0x3f8,8);
        memory_region_add_subregion_overlap(sys,0x18000300+n*0x100,com+n,10);
    }
    if(chip)init_chip(sys);
    if(flash_mode){init_nor(sys);return;}
    memory_region_init_ram_ptr(&rom,NULL,"bd-bootrom",sizeof(data),data);
    memory_region_set_readonly(&rom,true);
    memory_region_add_subregion_overlap(sys,0x1c000000,&rom,10);
}
static Notifier ready={.notify=wire};
int qemu_plugin_version=5;
int qemu_plugin_install(uint64_t id,const void *info,int argc,char **argv) {
    flash_mode=argc>0 && strcmp(argv[0],"flash=on")==0;
    chip=argc>1 && !strcmp(argv[1],"chip=on");
    schan=argc>2 && !strcmp(argv[2],"schan=on");
    raw_sys=argc>3 && !strcmp(argv[3],"rawsys=on");
    FILE *f=fopen("_work/unpacked/rom.bin","rb");
    if(!f || fread(data,1,sizeof(data),f)!=sizeof(data)) return -1;
    fclose(f);
    qemu_add_machine_init_done_notifier(&ready);
    return 0;
}
