/* Guest-only UMI compatibility. No UMI driver is loaded on Malta.
 * Return a real error for the unavailable device. Do not acknowledge any
 * operation, fill in output buffers or change the firmware's DB content. */
extern int *__errno_location(void);
int umiIoctl(void) {
    *__errno_location() = 19;  /* ENODEV */
    return -1;
}
