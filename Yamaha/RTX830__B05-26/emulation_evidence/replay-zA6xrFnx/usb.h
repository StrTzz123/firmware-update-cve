/* ARMADA's USB register block is close to the ChipIdea layout.
 * No passthrough and no physical devices attached. */
static _Alignas(max_align_t) unsigned char usb_alias[8192];
extern void *qdev_intercept_gpio_out(void*,void*,const char*,int);
static void add_usb(void *sys, void *mp) {
  void *dev=object_resolve_path("/machine/unattached/device[21]",NULL);
  if(!dev || strcmp(object_get_typename(dev),"usb-chipidea"))exit(1);
  memory_region_init_alias(usb_alias,NULL,"lab.usb",sysbus_mmio_get_region(dev,0),0,4096);
  memory_region_add_subregion_overlap(sys,0xf1058000,usb_alias,20);
  qdev_intercept_gpio_out(dev,qdev_get_gpio_in(mp,50-32),"sysbus-irq",0);
  fprintf(stderr,"lab: ChipIdea mapped at 0xf1058000 irq 50\n");
}
