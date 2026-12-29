/* Small TCG observer for qemu-system-arm on this host. Hook memory accesses
 * to the guest's RAM-backed peripheral range. All firmware bytes are unmodified. */
#include <stdlib.h>
#include <time.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
typedef uint64_t id_tcg;
typedef uint32_t info_tcg;
typedef void (*mcb)(unsigned, info_tcg, uint64_t, void*);
extern size_t qemu_plugin_tb_n_insns(const void *);
extern void *qemu_plugin_tb_get_insn(const void *, size_t);
extern uint64_t qemu_plugin_insn_vaddr(const void *);
extern void qemu_plugin_register_vcpu_tb_trans_cb(id_tcg, void (*)(id_tcg,void*));
extern void qemu_plugin_register_vcpu_mem_cb(void*,mcb,int,int,void*);
extern bool qemu_plugin_mem_is_store(info_tcg);
int qemu_plugin_version=5;
static FILE *tx,*io;
static volatile uint8_t *mem;
static unsigned limit;
#define REG(a) (*(volatile uint32_t *)(mem+(a)))
/* Partial DW-style FIFO/SSI + volatile W25Q64-compatible flash, 8 MiB.
 * Use the actual dump for data reads. No programming or erase is committed. */
#define SSI 0xf0500000U
#define S(i) REG(SSI+(i))
static uint8_t flash[1<<23];
static const uint8_t jedec[]={0xef,0x40,0x17};
static bool wel;
static unsigned ncmd,op,offset,rxpos,left,requests;
static uint8_t nextbyte(void) {
    unsigned pos=rxpos++;
    switch(op) {
        case 0x9f:return pos<sizeof(jedec)?jedec[pos]:0xff;
        case 0x05:return wel?2:0;
        case 0x35: case 0x15:return 0;
        case 0x03: case 0x0b: case 0x3b: case 0x6b: case 0xbb: case 0xeb:
             return flash[(offset+pos)&0x7fffff];
        default:return 0xff;
    }
}
static void fill_rx(void) {
    S(0x24)=left>32?32:left;
    S(0x28)=6|(left?8:0);
    if(left){
        uint32_t data=nextbyte();
        if((S(0)&15)==15)data=(data<<8)|nextbyte();
        S(0x60)=data;
    }
}
static void spi(unsigned reg,bool w,uint32_t v) {
    unsigned mode=(S(0)>>8)&3;
    if(w && (reg==0x18||reg==0x1c) && v>=32) S(reg)=31;
    if(w && reg==0 && mode==1) ncmd=0;
    if(reg!=0x60)return;
    if(!w) {
        if(left){left--;fill_rx();}
    } else if(mode==1) {
        if(!ncmd){
            op=v&255;offset=rxpos=0;
            if(op==6)wel=true;
            if(op==4)wel=false;
            static unsigned ops;
            if(ops++<300)fprintf(io,"command=%02x\n",op);
        }
        else if(ncmd<=3)offset=(offset<<8)|(v&255);
        else if(op==2 && wel)flash[(offset+rxpos++)&0x7fffff]&=v;
        ++ncmd;
        if(ncmd==4 && wel && (op==0x20 || op==0xd8 || op==0x52)) {
            unsigned len=op==0x20?4096:(op==0x52?32768:65536);
            memset(flash+((offset&0x7fffff)&~(len-1)),255,len);
            fprintf(io,"volatile erase %06x len=%u\n",offset,len);
            wel=false;
        }
    } else if(mode==2) {
        left=(S(4)&65535)+1;
        if(requests++<1000) fprintf(io,"RX op=%02x addr=%06x pos=%u count=%u width=%u\n",op,offset,rxpos,left,(S(0)&15)+1);
        fill_rx();
    }
}
/* Model the observed paired SSI DMA transfers. No access to real hardware. */
#define DM(i) REG(0xe0300000U+(i))
#define IRQ REG(0xe0200030U)
#define BITDMA (1U<<23)
static unsigned dmas,enabled;
static int ram_ok(uint32_t a,unsigned n) {
    return a>=0xa0000000U && a<0xa8000000U && n<=0xa8000000U-a && !(a&3);
}
static void dma(uint32_t a,uint32_t v) {
    if(a==0xe03003a0) {
        unsigned mask=(v>>8)&255;
        enabled=(enabled&~mask)|(v&mask);
        DM(0x3a0)=enabled;
    }
    if(a==0xe0300338) {
        DM(0x2c0)&=~v;DM(0x2e8)&=~v;
        if(!DM(0x2e8)){DM(0x360)=0;IRQ&=~BITDMA;}
    }
    if(a==SSI+0x4c && dmas>=758 && dmas<780)fprintf(io,"ctrl=%08x op=%02x channels=%x\n",v,op,enabled);
    if(a==SSI+0x4c && (v&3)==2 && (enabled&2)){
        uint32_t d=DM(0x68);
        if(!ram_ok(d,20))return;
        unsigned src=REG(d),n=REG(d+16)&0xfff;
        if(dmas++<9000)fprintf(io,"TX op=%02x addr=%06x src=%08x dst=%08x n=%u llp=%08x wel=%d\n",op,offset,src,REG(d+4),n,REG(d+8),wel);
        if(REG(d+4)!=SSI+0x60 || !ram_ok(src,n) || !n || REG(d+8)!=0)return;
        if(wel && op==2) {
            for(unsigned i=0;i<n;i++)flash[(offset+rxpos++)&0x7fffff]&=mem[src+i];
            wel=false;
        }
        enabled&=~2; DM(0x3a0)=enabled;
        DM(0x2c0)=2;DM(0x2e8)=2;DM(0x360)=1;
        IRQ|=BITDMA;
        return;
    }
    if(a!=SSI+0x4c || (v&3)!=3 || (enabled&3)!=3)return;
    unsigned desc=DM(0x10);
    if(!ram_ok(desc,20))return;
    unsigned src=REG(desc),dst=REG(desc+4),n=REG(desc+16)&0xfff;
    if(dmas++<9000)fprintf(io,"DMA op=%02x addr=%06x pos=%u src=%08x dst=%08x n=%u llp=%08x\n",op,offset,rxpos,src,dst,n,REG(desc+8));
    if(src!=SSI+0x60 || !ram_ok(dst,n) || REG(desc+8)!=0 || !n)return;
    for(unsigned i=0;i<n;i++)mem[dst+i]=nextbyte();
    enabled&=~3;DM(0x3a0)=enabled;
    DM(0x2c0)=3; DM(0x2e8)=3; DM(0x360)=1;
    IRQ|=BITDMA;
}
static void access_mmio(unsigned cpu,info_tcg info,uint64_t va,void *pcptr) {
    if(va<0xe0000000UL || va>0xfffffffcUL || (va&3))return;
    uint32_t a=va,pc=(uintptr_t)pcptr,v=REG(a);
    bool w=qemu_plugin_mem_is_store(info);
    if(w)dma(a,v);
    if(w && a>=0xe0600000 && a<0xe0602000) {
        static unsigned netlog,txno;
        if(a==0xe0601004) {
            unsigned base=REG(0xe0601010);
            if(ram_ok(base,32*32)) for(unsigned slot=0;slot<32;slot++) {
                uint32_t d=base+32*slot;
                if(!(REG(d)&0x80000000U))continue;
                unsigned n=REG(d+4)&0x7ff,b=REG(d+8);
                if(n>=14 && n<1600 && b>=0xa0000000 && b<0xa7fff000 && txno++<150) {
                    fprintf(io,"frame slot=%u len=%u eth=%02x%02x",slot,n,mem[b+12],mem[b+13]);
                    if(n>=42 && mem[b+12]==8 && mem[b+13]==6)fprintf(io," ARP op=%u src=%u.%u.%u.%u target=%u.%u.%u.%u",mem[b+21],mem[b+28],mem[b+29],mem[b+30],mem[b+31],mem[b+38],mem[b+39],mem[b+40],mem[b+41]);
                    if(n>=38 && mem[b+12]==8 && mem[b+13]==0)fprintf(io," IPv4 proto=%u src=%u.%u.%u.%u ports=%u,%u",mem[b+23],mem[b+26],mem[b+27],mem[b+28],mem[b+29],mem[b+34]*256+mem[b+35],mem[b+36]*256+mem[b+37]);
                    fputc('\n',io);
                }
                REG(d)&=0x7fffffffU;
            }
        }
        static uint16_t phy[32]={[0]=0x1100,[1]=0x786d,[2]=0x0243,[3]=0x0c54,[4]=0x1e1,[5]=0x41e1,[6]=1,[30]=0x16};
        if(a==0xe0600010 && (v&1)) {
            unsigned reg=v>>6&31,addr=v>>11&31;
            if(v&2) {
                if(!addr)phy[reg]=REG(a+4)&(reg?0xffff:0x7dff);
            } else REG(a+4)=addr?0xffff:phy[reg];
            REG(a)=v&~1U;
            if(netlog++<120)fprintf(io,"MDIO %c phy=%u reg=%u value=%04x\n",v&2?'W':'R',addr,reg,REG(a+4));
        } else if(a!=0xe0600014) {
            if(a==0xe0601000)REG(a)=v&~1U;
            if(a==0xe0601014)REG(a)=0;
            if(netlog++<120)fprintf(io,"GMAC pc=%08x %08x W %08x\n",pc,a,v);
        }
    }

    if(w && a>=0xe2000000 && a<0xe2000100) {
        // DW MMC controller, no SD card inserted.
        static unsigned ctl;
        REG(0xe2000050)=1;
        if(a==0xe2000080)REG(a)=v&~1U;
        if(a==0xe2000000)REG(a)=v&~7U;
        if(a==0xe2000044)REG(a)=0;
        if(a==0xe200002c) {
            REG(a)=v&0x7fffffff;
            if(!(v&0x200000))REG(0xe2000044)=4|((v&0x40)?0x100:0);
        }
        if(ctl++<40)fprintf(io,"MMC pc=%08x W %08x %08x\n",pc,a,v);
    }
    if(w && a==0xf000022c && v==1) {
        static uint64_t t0;
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC,&now);
        uint64_t t=now.tv_sec*1000000ULL+now.tv_nsec/1000;
        if(!t0)t0=t;
        REG(a)=(uint32_t)(t-t0);
        REG(a+4)=(uint32_t)((t-t0)>>32);
    }
    if(w && a>=0xf0000040 && a<=0xf0000048 && __builtin_popcount(v)==31) {
        static int pulses;
        if(pulses++<80)fprintf(io,"reset pulse %08x to %08x at PC=%08x, modeled release to ffffffff\n",v,a,pc);
        REG(a)=0xffffffff;
    }
    if(!w && a==0xe0200030) IRQ&=~8U;
    if(w && a==0xf0700000 && pc==0xa001a5cc) {fputc(v&255,tx);return;}
    if(a>=0xf0500000 && a<0xf0500100) {
        spi(a-SSI,w,v);
        if(limit<120 && (a-SSI!=0x18 && a-SSI!=0x1c) && (w || (a!=0xf0500024 && a!=0xf0500028 && a!=0xf0500060))) {
            fprintf(io,"%08x %c %08x %08x\n",pc,w?'W':'R',a,v); limit++;
        }
    }
}
static void trans(id_tcg id,void *tb) {
    size_t n=qemu_plugin_tb_n_insns(tb);
    for(size_t i=0;i<n;i++) {
        void *insn=qemu_plugin_tb_get_insn(tb,i);
        uintptr_t pc=qemu_plugin_insn_vaddr(insn);
        qemu_plugin_register_vcpu_mem_cb(insn,access_mmio,0,3,(void*)pc);
    }
}
int qemu_plugin_install(id_tcg id,const void *info,int argc,char **argv) {

    FILE *fw=fopen(getenv("FLASH_FILE")?getenv("FLASH_FILE"):"sample.fw","rb");
    if(!fw || fread(flash,1,sizeof(flash),fw)!=sizeof(flash))return 1;
    fclose(fw);
    int fd=open(getenv("QMEM"),O_RDWR);
    if(fd<0)return 1;
    mem=mmap(NULL,1ULL<<32,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    close(fd);
    if(mem==MAP_FAILED)return 1;
    tx=fopen(getenv("QTX"),"wb");
    io=fopen(getenv("QIO"),"w");
    if(!tx||!io)return 1;
    setbuf(tx,NULL);
    setbuf(io,NULL);
    qemu_plugin_register_vcpu_tb_trans_cb(id,trans);
    return 0;
}
