/*
 * Darwin smoke test for the exact 4 GiB guest window used by upstream.
 * macOS 15 ARM64 reports 16 KiB host pages. The iOS guest window is based at
 * 32 GiB to remain inside the iOS arm64 user VM range. Darwin mmap() treats its
 * address as a hint; iOS uses vm_allocate and macOS uses mach_vm_allocate with
 * VM_FLAGS_FIXED before the engine maps guest subranges.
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

#define TS2_GUEST_BASE ((mach_vm_address_t)0x0000000800000000ULL)
#define TS2_GUEST_SPAN ((mach_vm_size_t)0x100000000ULL)
#define TS2_GUEST_GRANULE ((size_t)0x10000)

static int fail(const char *what, int code, mach_vm_address_t base)
{
    fprintf(stderr, "FAIL: %s (errno=%d: %s)\n", what, errno, strerror(errno));
    if (base) {
        kern_return_t kr = mach_vm_deallocate(mach_task_self(), base, TS2_GUEST_SPAN);
        if (kr != KERN_SUCCESS)
            fprintf(stderr, "cleanup mach_vm_deallocate: %s\n", mach_error_string(kr));
    }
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

    /* Demonstrate why the old mmap(hint) reserve is not valid on Darwin. */
    void *hint = mmap((void *)(uintptr_t)TS2_GUEST_BASE, (size_t)TS2_GUEST_SPAN,
                      PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (hint != MAP_FAILED) {
        printf("MMAP_HINT_RESULT=%p EXPECTED=%p\n", hint, (void *)(uintptr_t)TS2_GUEST_BASE);
        munmap(hint, (size_t)TS2_GUEST_SPAN);
    } else {
        printf("MMAP_HINT_RESULT=MAP_FAILED errno=%d\n", errno);
    }

    /* VM_FLAGS_FIXED reserves exactly this address and fails if it is occupied. */
    mach_vm_address_t base = TS2_GUEST_BASE;
    kern_return_t kr = mach_vm_allocate(mach_task_self(), &base, TS2_GUEST_SPAN, VM_FLAGS_FIXED);
    if (kr != KERN_SUCCESS) {
        fprintf(stderr, "FAIL: mach_vm_allocate fixed guest window: %s (0x%x)\n",
                mach_error_string(kr), kr);
        return 2;
    }
    if (base != TS2_GUEST_BASE)
        return fail("mach_vm_allocate returned a different address", 3, base);

    kr = mach_vm_protect(mach_task_self(), base, TS2_GUEST_SPAN, FALSE, VM_PROT_NONE);
    if (kr != KERN_SUCCESS)
        return fail("mach_vm_protect whole guest window PROT_NONE", 4, base);

    /* Replace one 64 KiB guest allocation granule inside our own reservation. */
    void *granule = (void *)(uintptr_t)(base + TS2_GUEST_GRANULE);
    void *mapped = mmap(granule, TS2_GUEST_GRANULE, PROT_NONE,
                        MAP_PRIVATE | MAP_ANON | MAP_FIXED, -1, 0);
    if (mapped == MAP_FAILED || mapped != granule)
        return fail("MAP_FIXED inside Mach-reserved guest window", 5, base);

    /* Commit/protect one 16 KiB host page, as memory.c must on iOS. */
    if (mprotect(mapped, page, PROT_READ | PROT_WRITE) != 0)
        return fail("mprotect 16 KiB guest page RW", 6, base);
    volatile unsigned char *byte = (volatile unsigned char *)mapped;
    *byte = 0x5a;
    if (*byte != 0x5a) return fail("guest page read/write", 7, base);

    if (mprotect(mapped, page, PROT_READ) != 0)
        return fail("mprotect 16 KiB guest page RO", 8, base);
    if (*byte != 0x5a) return fail("read-only guest page", 9, base);

    char resident[1] = {0};
    if (mincore(mapped, page, resident) != 0)
        return fail("mincore guest page", 10, base);
    if (madvise(mapped, page, MADV_DONTNEED) != 0)
        return fail("madvise guest page", 11, base);
    if (mprotect(mapped, page, PROT_NONE) != 0)
        return fail("mprotect guest page PROT_NONE", 12, base);

    kr = mach_vm_deallocate(mach_task_self(), base, TS2_GUEST_SPAN);
    if (kr != KERN_SUCCESS) {
        fprintf(stderr, "FAIL: release 4 GiB guest window: %s (0x%x)\n",
                mach_error_string(kr), kr);
        return 13;
    }

    printf("GUEST_WINDOW_BASE=0x%llx\n", (unsigned long long)TS2_GUEST_BASE);
    printf("GUEST_WINDOW_SPAN=%llu\n", (unsigned long long)TS2_GUEST_SPAN);
    printf("HOST_PAGE_SIZE=%zu\n", page);
    printf("PASS: fixed Mach reservation, 64 KiB MAP_FIXED subrange, 16 KiB mprotect, mincore, madvise and deallocation\n");
    return 0;
}
