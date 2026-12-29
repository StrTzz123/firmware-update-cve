/* RISC-V QEMU virt has no CVI video input. These leaf functions are
 * used only for a separate, explicitly marked no-video test process.
 * No frames are produced and no other firmware library is replaced. */
#define NO_DEVICE (-19)
int kvmv_init(void) { return NO_DEVICE; }
int kvmv_deinit(void) { return 0; }
int kvmv_hdmi_control(void) { return NO_DEVICE; }
int kvmv_hdmi_signal_active(void) { return 0; }
int kvmv_read_img(void) { return NO_DEVICE; }
int kvmv_release_frame(void) { return 0; }
int kvmv_stop_stream(void) { return 0; }
int set_frame_detact(void) { return NO_DEVICE; }
int set_h264_gop(void) { return NO_DEVICE; }
