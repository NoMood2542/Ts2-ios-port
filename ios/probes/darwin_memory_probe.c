#include <stdint.h>
#include <stddef.h>
#include <sys/mman.h>
#include <sys/ucontext.h>
#include <unistd.h>

/* Compile-only probe for APIs the guest-memory/fault layer depends on. */
_Static_assert(sizeof(void *) == 8, "iOS target must be 64-bit");
_Static_assert(sizeof(uintptr_t) == 8, "uintptr_t must be 64-bit");

uintptr_t read_fault_pc(const ucontext_t *ctx) {
    return (uintptr_t)ctx->uc_mcontext->__ss.__pc;
}

int ios_darwin_memory_api_probe(void) {
    long page = sysconf(_SC_PAGESIZE);
    void *p = mmap(0, (size_t)page, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANON, -1, 0);
    if (p == MAP_FAILED) return -1;
    if (mprotect(p, (size_t)page, PROT_READ) != 0) return -2;
    munmap(p, (size_t)page);
    return (int)page + (int)read_fault_pc((const ucontext_t *)0);
}
