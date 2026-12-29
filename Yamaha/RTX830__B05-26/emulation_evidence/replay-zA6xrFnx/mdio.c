/* Minimal local board wiring for the installed x86-64 QEMU 10.2.1 only.
 * Uses exported machine/device interfaces; not portable as a stable plugin API.
 * No guest instruction or memory edits in this component.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct Notifier {
  void (*notify)(struct Notifier*,void*);
  void *next, *prev;
} Notifier;
extern void qemu_add_machine_init_done_notifier(Notifier *);
extern void *object_resolve_path(const char*,bool*);
extern const char *object_get_typename(void*);
extern void *get_system_memory(void);
extern void *sysbus_mmio_get_region(void*,int);
extern void memory_region_init_alias(void*,void*,const char*,void*,uint64_t,uint64_t);
extern void memory_region_add_subregion_overlap(void*,uint64_t,void*,int);
extern void *qdev_get_gpio_in(void*,int);
extern void *qemu_chr_find(const char*);
extern void *serial_mm_init(void*, uint64_t, int, void*, int, void*, int);
static _Alignas(max_align_t) unsigned char window[16384];
int qemu_plugin_version=5;
#include "tick.h"
#include "release.h"
#include "twsi.h"
#include "usb.h"
#include "mdio.h"
static void map_armada(Notifier *n,void *unused) {
  bool multi=false;
  void *a9=NULL;
  int i;for(i=0;i<32;++i) {
    char path[96];snprintf(path,sizeof path,"/machine/unattached/device[%d]",i);
    a9=object_resolve_path(path,&multi);
    if(a9&&!strcmp(object_get_typename(a9),"a9mpcore_priv"))break;
  }
  if (!a9 || multi || strcmp(object_get_typename(a9),"a9mpcore_priv")) {
    fprintf(stderr,"lab: unexpected machine layout, stop\n");exit(1);
  }
  void *sys=get_system_memory(), *mp=sysbus_mmio_get_region(a9,0);
  memory_region_init_alias(window,NULL,"lab.a9",mp,0,0x2000);
  memory_region_add_subregion_overlap(sys,0xf100c000,window,10);
  fprintf(stderr,"lab: private A9 registers incl. timer, GIC aliased at 0xf100c000\n");
  install_tick(sys,i);
  storage(sys);
  tw_init(sys);
  add_usb(sys,a9);
  add_mac(sys);
  void *ch=qemu_chr_find("lab16550");
  if(ch){
    serial_mm_init(sys,0xf1012000,2,qdev_get_gpio_in(a9,44-32),15625000,ch,2);
    fprintf(stderr,"lab: 16550 at 0xf1012000, register stride 4, interrupt 44\n");
  }
}
static Notifier ready={.notify=map_armada};
int qemu_plugin_install(uint64_t id, const void*info, int argc, char **argv) {
  qemu_add_machine_init_done_notifier(&ready);
  return 0;
}
