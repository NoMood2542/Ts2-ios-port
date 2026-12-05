/*
 * Darwin smoke test for the runtime-selected 4 GiB guest window.
 * The iOS engine asks XNU for any contiguous 4 GiB + 64 KiB reservation,
 * aligns a 64 KiB guest base within it, and maps guest subranges with MAP_FIXED.
 * macOS uses mach_vm_allocate here to exercise the same Mach VM semantics;
 * the full iOS engine compile separately checks the iOS vm_allocate API.
 */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <mach/mach.h>
#include <mach/mach_error.h>
#include <mach/mach_vm.h>
#include <sys/mman.h>
#include <unistd.h>

#define TS2_GUEST_SPAN ((mach_vm_size_t)0x100000000ULL)
#define TS2_GUEST_GRANULE ((mach_vm_size_t)0x10000)

static mach_vm_address_t reservation_start;
static mach_vm_size_t reservation_size;

static int fail(const char *what, int code)
{
    fprintf(stderr, "FAIL: %s (errno=%d: %s)\n", what, errno, strerror(errno));
    if (reservation_start) {
        kern_return_t kr = mach_vm_deallocate(
            mach_task_self(), reservation_start, reservation_size);
        if (kr != KERN_SUCCESS)
            fprintf(stderr, "cleanup mach_vm_deallocate: %s\n", mach_error_string(kr));
        reservation_start = 0;
    }
    return code;
}

int main(void)
{
    long host_page_value = sysconf(_SC_PAGESIZE);
    const size_t ios_page_probe_size = 16384;
    if (host_page_value <= 0 ||
        ios_page_probe_size % (size_t)host_page_value != 0) {
        fprintf(stderr, "FAIL: host page size %ld cannot safely exercise a 16 KiB iOS page range\\n",
                host_page_value);
        return 1;
    }
    /*
     * Free macOS Intel runners have 4 KiB host pages. Exercise a full
     * 16 KiB-aligned protection range, but report the host granule separately.
     * This does NOT prove a 16 KiB physical host page.
     */
    size_t page = ios_page_probe_size;
    size_t host_page = (size_t)host_page_value;

    reservation_size = TS2_GUEST_SPAN + TS2_GUEST_GRANULE;
    kern_return_t kr = mach_vm_allocate(
        mach_task_self(), &reservation_start, reservation_size, VM_FLAGS_ANYWHERE);
    if (kr != KERN_SUCCESS) {
        fprintf(stderr, "FAIL: mach_vm_allocate anywhere guest window: %s (0x%x)\n",
                mach_error_string(kr), kr);
        return 2;
    }

    mach_vm_address_t base = (reservation_start + TS2_GUEST_GRANULE - 1) &
        ~(TS2_GUEST_GRANULE - 1);
    if (base < reservation_start ||
        base + TS2_GUEST_SPAN < base ||
        base + TS2_GUEST_SPAN > reservation_start + reservation_size)
        return fail("aligned guest window escaped the Mach reservation", 3);

    kr = mach_vm_protect(
        mach_task_self(), reservation_start, reservation_size, FALSE, VM_PROT_NONE);
    if (kr != KERN_SUCCESS)
        return fail("mach_vm_protect reservation PROT_NONE", 4);

    /* Replace one 64 KiB guest allocation granule inside our own reservation. */
    void *granule = (void *)(uintptr_t)(base + TS2_GUEST_GRANULE);
    void *mapped = mmap(granule, (size_t)TS2_GUEST_GRANULE, PROT_NONE,
                        MAP_PRIVATE | MAP_ANON | MAP_FIXED, -1, 0);
    if (mapped == MAP_FAILED || mapped != granule)
        return fail("MAP_FIXED inside Mach-reserved guest window", 5);

    /* Commit/protect one 16 KiB host page, as memory.c must on iOS. */
    if (mprotect(mapped, page, PROT_READ | PROT_WRITE) != 0)
        return fail("mprotect 16 KiB guest page RW", 6);
    volatile unsigned char *byte = (volatile unsigned char *)mapped;
    *byte = 0x5a;
    if (*byte != 0x5a) return fail("guest page read/write", 7);

    if (mprotect(mapped, page, PROT_READ) != 0)
        return fail("mprotect 16 KiB guest page RO", 8);
    if (*byte != 0x5a) return fail("read-only guest page", 9);

    unsigned char resident[(ios_page_probe_size + host_page - 1) / host_page] = {0};
    if (mincore(mapped, page, (char *)resident) != 0)
        return fail("mincore guest page", 10);
    if (madvise(mapped, page, MADV_DONTNEED) != 0)
        return fail("madvise guest page", 11);
    if (mprotect(mapped, page, PROT_NONE) != 0)
        return fail("mprotect guest page PROT_NONE", 12);

    kr = mach_vm_deallocate(
        mach_task_self(), reservation_start, reservation_size);
    if (kr != KERN_SUCCESS) {
        fprintf(stderr, "FAIL: release guest window: %s (0x%x)\n",
                mach_error_string(kr), kr);
        reservation_start = 0;
        return 13;
    }
    reservation_start = 0;

    printf("GUEST_WINDOW_BASE=0x%llx\n", (unsigned long long)base);
    printf("GUEST_WINDOW_SPAN=%llu\n", (unsigned long long)TS2_GUEST_SPAN);
    printf("RESERVATION_BYTES=%llu\n", (unsigned long long)reservation_size);
    printf("HOST_PAGE_SIZE=%zu\\n", host_page);
    printf("IOS_PAGE_PROBE_SIZE=%zu\\n", page);
    printf("PASS: anywhere Mach reservation, 64 KiB aligned guest window, MAP_FIXED subrange, 16 KiB mprotect, mincore, madvise and deallocation\n");
    return 0;
}
