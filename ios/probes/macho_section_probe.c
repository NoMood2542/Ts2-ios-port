#include <stdint.h>

typedef struct {
    uintptr_t value;
} probe_entry;

__attribute__((used, section("__DATA,__void_shims,regular,no_dead_strip"), aligned(8)))
static const probe_entry probe_record = { 0x545332u };

/* ld64 synthesizes these bounds for a Mach-O segment/section pair. */
extern const probe_entry probe_start[]
    __asm("section$start$__DATA$__void_shims");
extern const probe_entry probe_end[]
    __asm("section$end$__DATA$__void_shims");

int main(void)
{
    const uintptr_t start = (uintptr_t)probe_start;
    const uintptr_t end = (uintptr_t)probe_end;
    if (end < start) return 1;
    if (end - start != sizeof(probe_entry)) return 2;
    return probe_start[0].value == 0x545332u ? 0 : 3;
}
