/* B16-18 lab stand-in for the NAND partition table (linked into ota_check_flash next to ota_check.c).
 *
 * QEMU has no NAND, so the vendor libota cannot learn the device partition geometry and every update -
 * the genuine package included - stops in ota_burning_file_append with "partition info is error !" because
 * ota_flash_partition_size_get(name) and ota_flash_partition_index_get(name) both return 0xffffffff
 * ("unknown", see libota Thumb 0x282e..0x2858).  The two functions below are the only code replaced:
 * they answer the two hardware-geometry questions ("how large is partition X", "which /dev/mtdN is X")
 * from a fixed table.  No check, CRC, header or staging logic of the vendor library is touched: libota.so
 * is loaded unmodified and its internal PLT calls resolve here because the executable comes first in the
 * global symbol scope.
 */
typedef unsigned int u32;

static long sys3(long nr, long a, long b, long c)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}
static void note(const char *a, const char *b, long v)
{
    char t[96]; int n = 0, i = 0;
    const char *h = "0123456789abcdef";
    i = 0; (void)b;
    while (*a) t[i++] = *a++;
    while (*b) t[i++] = *b++;
    t[i++] = ')'; t[i++] = ' '; t[i++] = '='; t[i++] = '0'; t[i++] = 'x';
    for (n = 28; n >= 0; n -= 4) t[i++] = h[(v >> n) & 15];
    t[i++] = '\n';
    sys3(4, 1, (long)t, i);
}

struct geo { const char *name; u32 size; long index; };
/* stand-in geometry: each partition is large enough for its image; the mtd indices are arbitrary */
static const struct geo GEO[] = {
    {"kernel", 0x600000, 1}, {"customer", 0x400000, 6}, {"app", 0x600000, 5}, {"LOGO", 0x40000, 9},
    {"ENV", 0x20000, 8}, {"BOOT0", 0x60000, 0}, {"userdata", 0x800000, 7}, {0, 0, 0}};

static const struct geo *find(const char *name)
{
    const struct geo *g;
    for (g = GEO; g->name; g++) {
        const char *a = g->name, *b = name;
        for (; *a && *a == *b; a++, b++) {}
        if (!*a && !*b) return g;
    }
    return 0;
}

u32 ota_flash_partition_size_get(const char *name)
{
    const struct geo *g = find(name);
    note("[stand-in] ota_flash_partition_size_get(", name, g ? (long)g->size : -1L);
    return g ? g->size : 0xffffffffu;
}

u32 ota_flash_partition_index_get(const char *name)
{
    const struct geo *g = find(name);
    note("[stand-in] ota_flash_partition_index_get(", name, g ? g->index : -1L);
    return g ? (u32)g->index : 0xffffffffu;
}
