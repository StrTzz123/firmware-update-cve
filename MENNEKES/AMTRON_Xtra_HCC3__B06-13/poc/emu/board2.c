/* QEMU 10.2.1 x86_64 Linux, lab-only board extension. Uses QEMU's internal
 * memory API with this server's ABI, not a portable plugin. No firmware edits. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
typedef void MR;
typedef struct Notifier { void (*notify)(struct Notifier *,void *); void *next, *prev; } Notifier;
extern void qemu_add_machine_init_done_notifier(Notifier *);
extern MR *get_system_memory(void);
extern void memory_region_init_ram_ptr(MR *,void *,const char *,uint64_t,void *);
extern void memory_region_add_subregion(MR *,uint64_t,MR *);
extern void memory_region_set_readonly(MR *,bool);
int qemu_plugin_version=4;
static const char *mode;
static void *region(const char *name,uint64_t addr,size_t size,const char *file) {
    MR *mr=calloc(1,4096);
    void *bytes=aligned_alloc(4096,size);
    if(!mr||!bytes) exit(2);
    memset(bytes,file?0xff:0,size);
    if(file) {
        FILE *f=fopen(file,"rb");
        if(!f || fread(bytes,1,size,f)!=0x91200) {fprintf(stderr,"invalid bank2\n"); exit(2);}
        fclose(f);
    }
    memory_region_init_ram_ptr(mr,NULL,name,size,bytes);
    if(file) memory_region_set_readonly(mr,true);
    memory_region_add_subregion(get_system_memory(),addr,mr);
    fprintf(stderr,"[board] %s @ 0x%08lx size 0x%zx\n",name,addr,size);
    return bytes;
}

/* Only simple read/write devices, default size/alignment rules. */
typedef struct {
    uint64_t (*read)(void *,uint64_t,unsigned);
    void (*write)(void *,uint64_t,uint64_t,unsigned);
    void *read_attrs,*write_attrs;
    int endian;
    unsigned char defaults[256];
} IOOps;
extern void memory_region_init_io(MR *,void *,const IOOps *,void *,const char *,uint64_t);
extern void memory_region_add_subregion_overlap(MR *,uint64_t,MR *,int);
typedef struct { uint32_t addr, regs[2048], events; } Device;

extern void cpu_physical_memory_read(uint64_t,void *,uint64_t);
extern void cpu_physical_memory_write(uint64_t,const void *,uint64_t);
static bool sram(uint32_t a,uint32_t n) {
    return a>=0x20000000 && a<0x20030000 && n<=0x20030000-a;
}
static void serial_dma(Device *d,uint32_t off) {
    if(off==8 || off==12) d->regs[(off-8)/4]&=~d->regs[off/4];
    /* DMA1 Stream 7, M0AR -> UART5_DR, complete TX on enable.
       Only the guest SRAM range is allowed. No host devices are touched. */
    if(off!=0xb8 || (d->regs[0xb8/4]&0xc1)!=0x41 || d->regs[0xc0/4]!=0x40005004) return;
    unsigned count=d->regs[0xbc/4], src=d->regs[0xc4/4];
    if(count>0 && count<=4096 && sram(src,count)) {
        uint8_t buf[4096];
        cpu_physical_memory_read(src,buf,count);
        for(unsigned i=0;i<count;i++) cpu_physical_memory_write(0x40005004,buf+i,1);
        d->regs[1]|=1u<<27;
        d->regs[0xbc/4]=0;
        d->regs[0xb8/4]&=~1u;
    }
}

extern void *object_resolve_path_type(const char *,const char *,bool *);
extern void *qdev_get_gpio_in(void *,int);
extern void qemu_set_irq(void *,int);
extern int64_t qemu_clock_get_ns(int);
extern void timer_init_full(void *,void *,int,int,int,void (*)(void *),void *);
extern void timer_mod_ns(void *,int64_t);
static void *adc_timer,*soc;
static void irq(int n) {
    void *pin=qdev_get_gpio_in(soc,n);
    qemu_set_irq(pin,1); qemu_set_irq(pin,0);
}

/* Private socketpair from the MAC to the QEMU hub. Framing: big endian length and Ethernet frame. */
#include <sys/socket.h>
#include <arpa/inet.h>
#include <errno.h>
static int wire=-1;
static Device *mac;
static uint32_t rxdesc,txdesc;
static int nlog;
static void record(char dir,uint8_t *b,unsigned n) {
    if(nlog++>=600) return;
    fprintf(stderr,"[mac] %c %u ",dir,n);
    for(unsigned i=0;i<n && i<54;i++) fprintf(stderr,"%02x",b[i]);
    fprintf(stderr,"\n");
}
static void send_dma(void) {
    if(wire<0 || !mac || !(mac->regs[0x1018/4]&0x2000)) return;
    for(int i=0;i<2;i++) {
        uint32_t v[4],len;
        uint8_t b[1540];
        if(!sram(txdesc,16)) return;
        cpu_physical_memory_read(txdesc,v,16);
        if(!(v[0]&0x80000000)) return;
        unsigned n=v[1]&0x1fff;
        if(n<14||n>1536||!sram(v[2],n)) return;
        len=htonl(n); memcpy(b,&len,4); cpu_physical_memory_read(v[2],b+4,n);
        ssize_t sent=send(wire,b,4+n,MSG_DONTWAIT|MSG_NOSIGNAL);
        if(sent<0 && errno==EAGAIN) return;
        if(sent!=4+n){ fprintf(stderr,"[mac] link write failed %zd\n",sent);wire=-1;return; }
        record('T',b+4,n);
        v[0]&=0x7fffffff; cpu_physical_memory_write(txdesc,v,4);
        txdesc=v[3];
        mac->regs[0x1014/4]|=0x10001;
    }
}
static void recv_dma(void) {
    if(wire<0 || !mac || !(mac->regs[0x1018/4]&2)) return;
    static uint8_t b[4096];
    static unsigned used;
    ssize_t z=recv(wire,b+used,sizeof(b)-used,MSG_DONTWAIT);
    if(z>0) used+=z;
    if(used<4) return;
    uint32_t n,v[4]; memcpy(&n,b,4); n=ntohl(n);
    if(n>1536 || n<14) {fprintf(stderr,"[mac] invalid length %d\n",n);wire=-1;return;}
    if(used<n+4 || !sram(rxdesc,16)) return;
    cpu_physical_memory_read(rxdesc,v,16);
    if(!(v[0]&0x80000000) || n>(v[1]&0x1fff) || !sram(v[2],n)) return;
    record('R',b+4,n);
    cpu_physical_memory_write(v[2],b+4,n);
    used-=n+4; memmove(b,b+n+4,used);
    v[0]=((n+4)<<16)|0x300;  /* report frame length including FCS, first and last */
    cpu_physical_memory_write(rxdesc,v,4);
    rxdesc=v[3];
    mac->regs[0x1014/4]|=0x10040;
    if(mac->regs[0x101c/4]&0x40) irq(61);
}
static uint8_t wlan_state;   /* lab: value forced into the WGM110 module state byte 0x200005a4 (module not modelled) */
static void adc_tick(void *dev) {
    Device *d=dev;
    uint32_t *r=&d->regs[0x58/4];
    if((r[0]&1) && r[1]==7 && r[2]==0x4001214c && sram(r[3],14)) {
        uint16_t v[7]={0,0,0,3023,0,0,0}; /* ch3 3023/4096*3/0.1845 ~12 V */
        cpu_physical_memory_write(r[3],v,sizeof(v));
        d->regs[0]|=1u<<27;
        if(r[0]&0x10) irq(59);
    }
    if(wlan_state) cpu_physical_memory_write(0x200005a4,&wlan_state,1);
    send_dma(); recv_dma();
    timer_mod_ns(adc_timer,qemu_clock_get_ns(1)+1000000);
}
static void setup_adc(Device *dev) {
    bool ambiguous=false;
    soc=object_resolve_path_type("","armv7m",&ambiguous);
    if(!soc||ambiguous) {fprintf(stderr,"missing armv7m\n");exit(3);}
    adc_timer=calloc(1,1024);
    timer_init_full(adc_timer,NULL,1,1,0,adc_tick,dev);
    timer_mod_ns(adc_timer,qemu_clock_get_ns(1)+1000000);
}
static uint16_t phy[32]={[0]=0x3100,[1]=0x782d,[2]=7,[3]=0xc0f1,[4]=0x1e1,[5]=0x41e1,[31]=0x1018};
static void ethernet(Device *d,unsigned off,uint32_t old) {
    uint32_t *r=d->regs;
    if(off==0x10 && (r[4]&1)) {
        unsigned index=(r[4]>>6)&31;
        if(r[4]&2) phy[index]=index==0?0x3100:r[5];
        else r[5]=phy[index];
        r[4]&=~1u;
    }
    if(off==0x100c) rxdesc=r[off/4];
    if(off==0x1010) txdesc=r[off/4];
    if(off==0x1004) send_dma();
    if(off==0x1000) r[off/4]&=~1u;
    if(off==0x1014) r[off/4]=old&~r[off/4];
}

/* ---- lab addition (CVE report job): AMD/Fujitsu command-set model of the external
 * parallel NOR window at 0x60000000. The vendor driver programs 16-bit words with
 * unlock (0xAA@+0xAAA, 0x55@+0x554), write-to-buffer (0x25, count-1, data, 0x29) and
 * erases 128 KiB sectors (0x80, unlock, 0x30). Command writes are consumed, data words
 * can only clear bits. Programming/erase complete immediately; a 0x70 status read
 * returns DQ7=1 once. Only the vendor sequences are modelled. ---- */
#define NOR_BASE 0x60000000u
#define NOR_SIZE 0x4000000u
static uint8_t *nor_bytes;
static int nor_unlock, nor_armed, nor_wb, nor_status, nor_erases, nor_programs;
static uint32_t wb_base, wb_count; static unsigned wb_n;
static struct { uint32_t a; uint16_t v; } wb[540];
static uint16_t nor_half(uint32_t a){ uint16_t v; memcpy(&v,nor_bytes+(a-NOR_BASE),2); return v; }
static void nor_program_word(uint32_t a,uint16_t v){ uint16_t o=nor_half(a),n=o&v; memcpy(nor_bytes+(a-NOR_BASE),&n,2); }
static uint64_t nor_rd(void *dev,uint64_t at,unsigned sz){
    uint64_t v=0; unsigned i;
    for(i=0;i<sz && i<8;i++){
        uint8_t b=0x80;
        if(!nor_status) b=nor_bytes[at+i];
        v|=(uint64_t)b<<(8*i);
    }
    if(nor_status) nor_status=0;   /* status was polled: back to array reads */
    return v;
}
static void nor_wr(void *dev,uint64_t at,uint64_t v,unsigned sz){
    uint32_t a=NOR_BASE+(at&~1ull), off=at&~1ull; uint16_t val=v&0xffff; unsigned i;
    if(nor_wb){
        if(a==wb_base && wb_n==wb_count+1 && val==0x29){
            for(i=0;i<wb_n && i<540;i++) nor_program_word(wb[i].a,wb[i].v);
            nor_programs++; wb_n=wb_count+2; nor_wb=0;
            if(nor_programs<=2 || nor_programs%512==0) fprintf(stderr,"[nor] program #%d block %08x words %u\n",nor_programs,wb_base,wb_count+1);
            return;
        }
        if(a==wb_base && wb_count==0xffffffffu){ wb_count=val; return; }
        if(wb_n<540 && wb_n<=wb_count){ wb[wb_n].a=a; wb[wb_n].v=val; wb_n++; return; }
        nor_wb=0; return;
    }
    if((off&0xfff)==0xaaa && val==0xaa){ nor_unlock=1; nor_status=0; return; }
    if(nor_unlock==1 && (off&0xfff)==0x554 && val==0x55){ nor_unlock=2; return; }
    if(nor_unlock==2 && val==0x25){ nor_wb=1; wb_base=a&0xffff0000u; wb_count=0xffffffffu; wb_n=0; nor_unlock=0; return; }
    if(nor_unlock==2 && val==0x80 && (off&0xfff)==0xaaa){ nor_armed=1; nor_unlock=0; return; }
    if(nor_armed && nor_unlock==2 && val==0x30){
        uint32_t s=a&~0x1ffffu;
        fprintf(stderr,"[nor] erase #%d sector %08x\n",++nor_erases,s);
        memset(nor_bytes+(s-NOR_BASE),0xff,0x20000); nor_armed=0; nor_unlock=0; return;
    }
    if(val==0x70){ nor_status=1; nor_unlock=0; return; }
    if(val==0xf0 || val==0xff){ nor_status=0; nor_unlock=0; nor_armed=0; return; }
    nor_unlock=0;
}
static const IOOps nor_ops={.read=nor_rd,.write=nor_wr};
static void nor_model(void){
    MR *mr=calloc(1,4096);
    nor_bytes=aligned_alloc(4096,NOR_SIZE); memset(nor_bytes,0xff,NOR_SIZE);
    memory_region_init_io(mr,NULL,&nor_ops,NULL,"lab.nor",NOR_SIZE);
    memory_region_add_subregion_overlap(get_system_memory(),NOR_BASE,mr,10);
    fprintf(stderr,"[board] lab.nor @ 0x60000000 size 0x4000000 (AMD command set model)\n");
}

/* The firmware compares wall-clock seconds before opening LAN listeners.
   Advance the TR register in BCD with QEMU virtual time, retaining guest writes. */
static bool ticking;
static int64_t base_ns;
static unsigned unbcd(unsigned x) { return (x&15)+10*((x>>4)&15); }
static unsigned bcd(unsigned n) { return ((n/10)<<4)|(n%10); }
static uint32_t rtc_tr(uint32_t tr) {
    if(!ticking) return tr;
    unsigned sec=unbcd(tr)+60*unbcd(tr>>8)+3600*unbcd(tr>>16);
    sec+=(qemu_clock_get_ns(1)-base_ns)/1000000000;
    return bcd(sec%60)|(bcd(sec/60%60)<<8)|(bcd(sec/3600%24)<<16);
}
static uint64_t rd(void *dev,uint64_t at,unsigned sz) {
    Device *d=dev;
    uint32_t addr=d->addr+(at&~3ull),v=d->regs[at/4];
    switch(addr) {
        case 0x40023800: v=(v&~0x2a020002)|((v&0x15010001)<<1); break; /* osc, PLL ready */
        case 0x40023808: v=(v&~12)|((v&3)<<2); break; /* SWS */
        case 0x40023870: case 0x40023874: v=(v&~2)|((v&1)<<1); break; /* LSE, LSI */
        case 0x40002800: v=rtc_tr(v); break;
        case 0x4000280c: v=(v&~0x40)|((v&0x80)>>1)|0x37; break; /* RTC sync and init */
    }
    v=(v>>((at&3)*8)) & (0xffffffffu>>(32-sz*8));
    if(d->events++<120) fprintf(stderr,"[board] read%u 0x%08lx => 0x%08x\n",sz,d->addr+at,v);
    return v;
}
static void wr(void *dev,uint64_t at,uint64_t v,unsigned sz) {
    Device *d=dev;
    unsigned shift=(at&3)*8;
    uint32_t mask=(0xffffffffu>>(32-sz*8))<<shift;
    uint32_t old=d->regs[at/4];
    d->regs[at/4]=(d->regs[at/4]&~mask)|((v<<shift)&mask);
    if(d->addr==0x40002800 && at==0) base_ns=qemu_clock_get_ns(1);
    if(d->addr==0x40026400 && (at==8||at==12)) d->regs[(at-8)/4]&=~d->regs[at/4];
    if(d->addr==0x40028000) ethernet(d,at,old);
    if(d->addr==0x40026000) serial_dma(d,at);
    if(d->events++<120) fprintf(stderr,"[board] write%u 0x%08lx <= 0x%08lx\n",sz,d->addr+at,v);
}
static const IOOps ops={.read=rd,.write=wr};
static Device *device(uint32_t addr,size_t size,const char *name) {
    MR *mr=calloc(1,4096);
    Device *d=calloc(1,sizeof(*d)); d->addr=addr;
    if(size>sizeof(d->regs)) exit(2);
    memory_region_init_io(mr,NULL,&ops,d,name,size);
    memory_region_add_subregion_overlap(get_system_memory(),addr,mr,10);
    fprintf(stderr,"[board] %s @ 0x%08x size 0x%zx\n",name,addr,size);
    return d;
}
static void ready(Notifier *n,void *opaque) {
    region("lab.flash2",0x08100000,0x100000,"_work/bank2.bin");
    region("lab.sram3",0x20020000,0x10000,NULL);
    if(!strcmp(mode,"mode=memory")) return;
    Device *rcc=device(0x40023800,0x400,"lab.clocks");
    rcc->regs[0]=0x83; rcc->regs[1]=0x24003010;
    device(0x40002800,0x400,"lab.rtc");
    device(0x40007000,0x400,"lab.power");
    device(0x40023c00,0x400,"lab.flash-regs");
    if(!strcmp(mode,"mode=clocks")) return;
    device(0xa0000000,0x1000,"lab.fsmc");
    region("lab.extmem",0x6c000000,0x200000,NULL);
    if(!strcmp(mode,"mode=extmem")) return;
    memset(region("lab.blankbank",0x60000000,0x4000000,NULL),0xff,0x4000000);
    nor_model();
    if(!strcmp(mode,"mode=blank")) return;
    memset(region("lab.otp-blank",0x1fff7000,0x1000,NULL),0xff,0x1000);
    if(!strcmp(mode,"mode=otp")) return;
    device(0x40026000,0x400,"lab.dma1");
    if(!strcmp(mode,"mode=uart")) return;
    setup_adc(device(0x40026400,0x400,"lab.dma2"));
    mac=device(0x40028000,0x1400,"lab.eth");
    ticking=!strcmp(mode,"mode=rtc") || !strcmp(mode,"mode=final");
    if(getenv("B0613_LINK") && (ticking || !strcmp(mode,"mode=lan") || !strcmp(mode,"mode=long"))) wire=atoi(getenv("B0613_LINK"));
}
static Notifier init={.notify=ready};
int qemu_plugin_install(uint64_t id, const void *info, int argc, char **argv) {
    mode=strdup(argc?argv[0]:"mode=memory");
    if(getenv("B0613_WLAN_STATE")) wlan_state=strtoul(getenv("B0613_WLAN_STATE"),NULL,0);
    qemu_add_machine_init_done_notifier(&init);
    return 0;
}
