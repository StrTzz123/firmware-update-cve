/* External audio HAL for ARM virt without SigmaStar AI/AO devices.
   No data is delivered, no call can report successful capture/playback. */
extern int write(int,const void*,unsigned int);
extern int usleep(unsigned int);
#define UNAVAILABLE(fn) int fn(void) { \
    static int once; \
    const char msg[]="[B15] " #fn ": audio hardware unavailable\n"; \
    if(!once) { once=1; write(2,msg,sizeof(msg)-1); } \
    return -1; }
UNAVAILABLE(MI_AI_SetVqeVolume)
UNAVAILABLE(MI_AI_DisableChn)
UNAVAILABLE(MI_AI_EnableChn)
UNAVAILABLE(MI_AI_SetPubAttr)
UNAVAILABLE(MI_AI_Enable)
UNAVAILABLE(MI_AI_Disable)
UNAVAILABLE(MI_AI_ReleaseFrame)
UNAVAILABLE(MI_AO_SetVolume)
UNAVAILABLE(MI_AO_DisableChn)
UNAVAILABLE(MI_AO_EnableChn)
UNAVAILABLE(MI_AO_SetPubAttr)
UNAVAILABLE(MI_AO_Enable)
UNAVAILABLE(MI_AO_Disable)
UNAVAILABLE(MI_AO_SetMute)
int MI_AI_GetFrame(void) { usleep(20000); return -1; }
int MI_AO_SendFrame(void) { usleep(20000); return -1; }
