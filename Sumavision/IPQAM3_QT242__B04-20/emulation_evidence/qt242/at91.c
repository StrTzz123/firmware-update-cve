/* Minimal QT242 board support. QEMU 10.2.1 x86-64 system build.
 * Partial AT91 timer, AIC, USART0, volatile NOR, MACB and configuration pins.
 * The model uses internal QEMU interfaces and does not edit the guest program.
 * Other register addresses in the AT91 region act as latches.
 */
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef struct { void (*notify)(void *,void *); void *next,*prev; } Notifier;
typedef struct { u64 (*read)(void *,u64,unsigned); void (*write)(void *,u64,u64,unsigned);
    void *readattrs,*writeattrs; int endian; unsigned char defaults[160]; } Ops;
extern void qemu_add_machine_init_done_notifier(Notifier *);
extern void *qemu_get_cpu(int), *qdev_get_gpio_in(void *,int), *get_system_memory(void);
extern void qemu_set_irq(void *,int);
extern void memory_region_init_io(void *,void *,const Ops *,void *,const char *,u64);
extern void memory_region_add_subregion_overlap(void *,u64,void *,int);
extern void timer_init_full(void *,void *,int,int,int,void (*)(void *),void *);
extern void timer_mod(void *,int64_t);
extern int64_t qemu_clock_get_ns(int);
extern void qemu_plugin_register_atexit_cb(u64,void (*)(u64,void *),void *);
int qemu_plugin_version=5;
static _Alignas(max_align_t) unsigned char mmio[4096], timer[512];
static void *irq;
static FILE *uart,*events;
#define BASE 0xfff00000U
#define AIC 0xfffff000U
#define TC  0xfffa0000U
#define US  0xfffb0000U
#define BIT(x) (1U<<(x))
static u32 regfile[0x100000/4];
#define REG(a) regfile[((u32)(a)-BASE)>>2]
static u32 enabled,pending,active,umask_tx,tmask,started,timeout_latch;
static unsigned ticks,taken,txcount,uartirq,reads,writes;
static int64_t period=1000000;
#include "usart-rx.c"
#include "emac.c"
#include "config-io.c"
static void update(void){
    if(umask_tx&(2|rxready)) pending|=BIT(6); else pending&=~BIT(6);
    if(timeout_latch&tmask) pending|=BIT(17); else pending&=~BIT(17);
    if(nc){if(em_isr&em_ie)pending|=BIT(21);else pending&=~BIT(21);}
    qemu_set_irq(irq,!active && (enabled&pending));
}
static void tick(void *opaque){
    if(!started) return;
    ticks++;serial_tick();timeout_latch=16;update();
    timer_mod(timer,qemu_clock_get_ns(1)+period);
}
static u64 rd(void *opaque,u64 off,unsigned size){
    u32 a=BASE+off,v=REG(a);reads++;
    if(nc && a-MAC<256)return em_read(a-MAC);
    switch(a){
    case AIC+0x100:
        if(!active && (enabled&pending)){
            active=__builtin_ctz(enabled&pending);
            if(active==21)emirq++;else if(active==17)taken++;else if(active==6)uartirq++;
            v=REG(AIC+0x80+4*active);update();
        }else v=0;
        break;
    case AIC+0x108:v=active;break;
    case AIC+0x10c:v=pending;break;
    case AIC+0x110:v=enabled;break;
    case TC+0x20:v=timeout_latch;timeout_latch=0;update();break;
    case TC+0x2c:v=tmask;break;
    case US+0x10:v=umask_tx;break;
    case US+0x14:v=0x202|rxready;break;
    case US+0x18:v=rxbyte;rxready=0;update();break;
    case 0xfffffc28:v=0x00200001;break; /* 12 MHz x 33 */
    case 0xfffffc30:v=0x302;break;     /* div 6 for this BSP's table */
    }
    return v;
}
static void wr(void *opaque,u64 off,u64 data,unsigned size){
    u32 a=BASE+off,v=data;writes++; if(nc && a-MAC<256){em_write(a-MAC,v);return;} REG(a)=v;
    if(config_io && (a==PC+0x30 || a==PC+0x34))config_pin(a,v);
    switch(a){
    case AIC+0x120: enabled|=v;break;
    case AIC+0x124: enabled&=~v;break;
    case AIC+0x128: pending&=~v;break;
    case AIC+0x130: active=0;break;
    case TC:
        if(v&2)started=0;
        if(v&1)started=1;
        if(started && (v&4)){
            u32 count=REG(TC+0x1c);
            if(count>100 && count<65536) period=((int64_t)count+1)*32000000000LL/66000000;
            fprintf(events,"TC0 start count=%u period_ns=%ld\n",count,(long)period);
            timer_mod(timer,qemu_clock_get_ns(1)+period);
        }
        break;
    case TC+0x24:tmask|=v;break;
    case TC+0x28:tmask&=~v;break;
    case US+8:umask_tx|=v;break;
    case US+0xc:umask_tx&=~v;break;
    case US+0x1c:if(txcount++<1048576)fputc((unsigned char)v,uart);break;
    default:return;
    }
    update();
}
static const Ops ops={.read=rd,.write=wr};
#include "nor.c"
static void ready(void *n,void *data){
    if(getenv("LAB_NOR"))flash_init();
    serial_setup();
    em_start();
    logic_init();
    irq=qdev_get_gpio_in(qemu_get_cpu(0),0);
    timer_init_full(timer,NULL,1,1,0,tick,NULL);
    memory_region_init_io(mmio,NULL,&ops,NULL,"lab-at91-mmio",0x100000);
    memory_region_add_subregion_overlap(get_system_memory(),BASE,mmio,10);
    fprintf(events,"AT91 partial model mapped at 0xfff00000\n");
}
static Notifier note={.notify=ready};
static void done(u64 id,void *opaque){
    fprintf(events,"timer events=%u irq17=%u irq6=%u tx=%u reads=%u writes=%u enabled=%08x pending=%08x active=%u\n",
            ticks,taken,uartirq,txcount,reads,writes,enabled,pending,active);
    if(flash)fprintf(events,"NOR identify=%u prog=%u sector erase=%u\n",ids,programs,erases);
    save_flash();
    if(config_io)fprintf(events,"serial clocks main=%u duc0=%u duc1=%u\n",bitcnt,duc_bits[0],duc_bits[1]);
    if(nc)fprintf(events,"EMAC rx=%u tx=%u drop=%u irq=%u imr=%x rxq=%x txq=%x\n",emrx,emtx,emdrop,emirq,em_ie,rxq,txq);
    fprintf(events,"USART0 RX supplied=%u ready=%u imr=%x\n",rxbytes,rxready,umask_tx);
    fflush(events);fflush(uart);
}
int qemu_plugin_install(u64 id,const void *info,int argc,char **argv){
    if(argc!=2)return -1;
    if(strncmp(argv[0],"uart=",5)||strncmp(argv[1],"events=",7))return -1;
    uart=fopen(argv[0]+5,"wb");events=fopen(argv[1]+7,"w");
    if(!uart||!events)return -1;
    setbuf(uart,NULL);setbuf(events,NULL);
    qemu_add_machine_init_done_notifier(&note);
    qemu_plugin_register_atexit_cb(id,done,NULL);
    return 0;
}
