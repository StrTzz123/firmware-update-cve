/* Partial TWSI bus 0. Volatile 256-byte EEPROM only; other slaves NACK. */
static _Alignas(max_align_t) unsigned char twio[8192];
static uint8_t ee[256], pos, tw_ctl, tw_data, status=0xf8;
static unsigned tw_events; static int pending_start;
static uint64_t tw_read(void *o,uint64_t a,unsigned len) {
  if (a==4) return tw_data;
  if (a==8) return tw_ctl;
  if (a==12)return status;
  return 0;
}
static void tw_write(void *o,uint64_t a,uint64_t val,unsigned len){
  if(a==4){tw_data=val;return;}
  if(a==28){tw_ctl=pending_start=0;status=0xf8;return;}
  if(a!=8)return;
  tw_ctl=val & 0xcf;
  if(val&16){status=0xf8;tw_ctl &= ~8;pending_start=0;return;}
  if(val&32){pending_start=1;tw_ctl|=8;return;}
  if(val&8)return;
  if(pending_start){
    status=(status==0xf8?0x08:0x10);pending_start=0;
  }else switch(status){
    case 8:case 16:
      if ((tw_data&0xfe)==0xa4)status=tw_data&1?0x40:0x18;
      else status=tw_data&1?0x48:0x20;
      break;
    case 0x18:pos=tw_data;status=0x28;break;
    case 0x28:ee[pos++]=tw_data;break;
    case 0x40:case 0x50:
      tw_data=ee[pos++];status=val&4?0x50:0x58;break;
    default:return;
  }
  tw_ctl |= 8;
  if(tw_events++<48)fprintf(stderr,"lab TWSI status=%02x data=%02x\n",status,tw_data);
}
static const __typeof__(tickops) twops={.read=tw_read,.write=tw_write,.endian=2};
static void tw_init(void *sys){
  memory_region_init_io(twio,NULL,&twops,NULL,"lab.twsi",0x100);
  memory_region_add_subregion_overlap(sys,0xf1011000,twio,25);
}
