/*
 * Darwin smoke test for the exact 64-bit guest address window used by
 * android/host/memory.c. Run on the macOS CI host; macos-15 currently has
 * 16 KiB host pages, matching the iPhone 12/iOS memory-page requirement.
 */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define TS2_GUEST_BASE ((uintptr_t)0x2000000000ULL)
#define TS2_GUEST_SPAN ((size_t)0x100000000ULL)
#define TS2_GUEST_GRANULE ((size_t)0x10000)

static int fail(const char *what, int code, void *base)
{
    fprintf(stderr, "FAIL: %s: %s (errno=%d)\n", what, strerror(errno), errno);
    if (base && base != MAP_FAILED) munmap(base, TS2_GUEST_SPAN);
    return code;
}

int main(void)
{
    long page_value = sysconf(_SC_PAGESIZE);
    if (page_value != 16384) {
        fprintf(stderr, "FAIL: expected a 16 KiB host page, got %ld\n", page_value);
        return 1;
    }
    size_t page = (size_t)page_value;

    void *wanted = (void *)TS2_GUEST_BASE;
    void *base = mmap(wanted, TS2_GUEST_SPAN, PROT_NONE,
                      MAP_PRIVATE | MAP_ANON, -1, 0);
    if (base == MAP_FAILED) return fail("reserve 4 GiB guest window", 2, NULL);
    if (base != wanted) {
        fprintf(stderr, "FAIL: guest window hint returned %p, expected %p\n", base, wanted);
        munmap(base, TS2_GUEST_SPAN);
        return 3;
    }

    /* Replace one 64 KiB guest allocation granule inside our own reservation. */
    void *granule = (char *)base + TS2_GUEST_GRANULE;
    void *mapped = mmap(granule, TS2_GUEST_GRANULE, PROT_NONE,
                        MAP_PRIVATE | MAP_ANON | MAP_FIXED, -1, 0);
    if (mapped == MAP_FAILED || mapped != granule)
        return fail("MAP_FIXED inside reserved guest window", 4, base);

    /* Commit/protect one 16 KiB host page, as memory.c must on iOS. */
    if (mprotect(mapped, page, PROT_READ | PROT_WRITE) != 0)
        return fail("mprotect 16 KiB guest page RW", 5, base);
    volatile unsigned char *byte = (volatile unsigned char *)mapped;
    *byte = 0x5a;
    if (*byte != 0x5a) return fail("guest page read/write", 6, base);

    if (mprotect(mapped, page, PROT_READ) != 0)
        return fail("mprotect 16 KiB guest page RO", 7, base);
    if (*byte != 0x5a) return fail("read-only guest page", 8, base);

    char resident[1] = {0};
    if (mincore(mapped, page, resident) != 0)
        return fail("mincore guest page", 9, base);
    if (madvise(mapped, page, MADV_DONTNEED) != 0)
        return fail("madvise guest page", 10, base);
    if (mprotect(mapped, page, PROT_NONE) != 0)
        return fail("mprotect guest page PROT_NONE", 11, base);

    if (munmap(base, TS2_GUEST_SPAN) != 0)
        return fail("release 4 GiB guest window", 12, NULL);

    printf("GUEST_WINDOW_BASE=0x%llx\n", (unsigned long long)TS2_GUEST_BASE);
    printf("GUEST_WINDOW_SPAN=%zu\n", TS2_GUEST_SPAN);
    printf("HOST_PAGE_SIZE=%zu\n", page);
    printf("PASS: 4 GiB guest reservation, MAP_FIXED subrange, mprotect, mincore and madvise\n");
    return 0;
}
