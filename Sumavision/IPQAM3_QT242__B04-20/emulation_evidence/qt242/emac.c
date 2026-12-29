/* Minimal MACB DMA for QT242/ARM926 and the QEMU 10.2.1 amd64 lab build.
 * Only emulated SDRAM and the on-chip SRAM window is accessible to DMA. All other transactions
 * are ignored. There is no tap, bridge or pass-through interface.
 * Interfaces: https://github.com/qemu/qemu/blob/v10.2.1/include/net/net.h
 * Register map: https://github.com/torvalds/linux/blob/master/drivers/net/ethernet/cadence/macb.h
 */
#include <sys/types.h>
#define MAC 0xfffc4000U
#define EM(x) REG(MAC+(x))
extern void *qemu_find_netdev(const char *);
extern void *qemu_new_net_client(void *,void *,const char *,const char *);
extern ssize_t qemu_send_packet(void *,const uint8_t *,int);
extern void cpu_physical_memory_read(u64,void *,u64);
extern void cpu_physical_memory_write(u64,const void *,u64);
static void update(void);
static void *nc;
static u32 em_isr,em_ie,rxq,txq,emrx,emtx,emdrop,emirq;
static int sdram(u32 addr,u32 n){
    return (addr>=0x20000000 && addr<=0x28000000-n)||(addr>=0x300000 && addr<=0x304000-n);
}
static void frame(const char *dir,const unsigned char *b,size_t len){
    if(emrx+emtx>60)return;
    fprintf(events,"%u %s len=%zu",ticks,dir,len);
    if(len>=14)fprintf(events," eth=%02x%02x",b[12],b[13]);
    if(len>=48 && b[12]==8 && b[13]==0 && b[23]==6)
        fprintf(events," tcp %d -> %d flags=0x%02x",b[34]*256+b[35],b[36]*256+b[37],b[47]);
    fputc('\n',events);
}
static ssize_t em_receive(void *client,const uint8_t *packet,size_t len){
    if(!(EM(0)&4)||!rxq||len<14||len>1518){emdrop++;return len;}
    uint8_t buffer[1536]={0};
    size_t pos=0,total=len<60?60:len;
    memcpy(buffer,packet,len);
    frame("RX",packet,len);
    while(pos<total){
        u32 d[2];
        if(!sdram(rxq,8)){emdrop++;return len;}
        cpu_physical_memory_read(rxq,d,8);
        if((d[0]&1)||!sdram(d[0]&~3u,128)){emdrop++;return len;}
        size_t count=total-pos>128?128:total-pos;
        cpu_physical_memory_write(d[0]&~3u,buffer+pos,count);
        d[1]=pos?0:BIT(14);
        pos+=count;
        if(pos>=total)d[1]|=BIT(15)|total;
        d[0]|=1;cpu_physical_memory_write(rxq,d,8);
        rxq=d[0]&2?EM(0x18):rxq+8;
    }
    emrx++;EM(0x20)|=2;em_isr|=2;update();return len;
}
static struct {int type;size_t size;ssize_t(*recv)(void *,const uint8_t *,size_t);void *spare[48];}
    em_client={.type=0,.size=2048,.recv=em_receive};
static void em_start(void){
    if(!getenv("LAB_EMAC"))return;
    void *peer=qemu_find_netdev("local");
    if(!peer){fprintf(stderr,"user network missing\n");abort();}
    nc=qemu_new_net_client(&em_client,peer,"qt242-macb","emac0");
    fprintf(events,"MACB -> QEMU user netdev local\n");
}
static void em_send(void){
    unsigned char buf[2048];u32 n=0;
    for(unsigned i=0; i<128 && sdram(txq,8); i++){
        u32 d[2];
        cpu_physical_memory_read(txq,d,8);
        if(emtx+emdrop<12)fprintf(events,"%u descriptor %x buf=%x status=%x\n",ticks,txq,d[0],d[1]);
        if(d[1]&BIT(31))break;
        u32 count=d[1]&0x7ff;
        if(!count||!sdram(d[0],count)||n+count>sizeof buf){emdrop++;break;}
        cpu_physical_memory_read(d[0],buf+n,count);
        n+=count;
        d[1]|=BIT(31);
        cpu_physical_memory_write(txq,d,8);
        txq=d[1]&BIT(30)?EM(0x1c):txq+8;
        if(d[1]&BIT(15)){
            frame("TX",buf,n);emtx++;
            qemu_send_packet(nc,buf,n);
            n=0;EM(0x14)|=BIT(5);em_isr|=BIT(7);
        }
    }
}
static u32 em_read(u32 off){
    switch(off){
      case 0x24:{u32 v=em_isr;em_isr=0;update();return v;}
      case 0x30:return em_ie;
      default:return EM(off);
    }
}
static void em_write(u32 off,u32 val){
    switch(off){
      case 0:EM(0)=val&~BIT(9);if(val&BIT(9))em_send();break;
      case 0x18:rxq=EM(off)=val;break;
      case 0x1c:txq=EM(off)=val;break;
      case 0x14:case 0x20:EM(off)&=~val;break;
      case 0x28:em_ie|=val;break;
      case 0x2c:em_ie&=~val;break;
      default:EM(off)=val;break;
    }
    update();
}
