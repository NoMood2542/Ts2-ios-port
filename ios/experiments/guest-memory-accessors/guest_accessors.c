#include "guest_accessors.h"
#include <string.h>
bool guest_check_range(const guest_memory *m, uint64_t a, size_t n, uint8_t p) {
    if (!m || (!m->bytes && m->size) || (!m->page_permissions && m->page_count) ||
        (p != GUEST_PAGE_READ && p != GUEST_PAGE_WRITE)) return false;
    if (a > (uint64_t)m->size || n > m->size - (size_t)a) return false;
    if (!n) return true;
    uint64_t first = a >> GUEST_PAGE_SHIFT;
    uint64_t last = (a + (uint64_t)n - 1u) >> GUEST_PAGE_SHIFT;
    if (last >= m->page_count) return false;
    for (uint64_t page = first; page <= last; ++page)
        if (!(m->page_permissions[page] & p)) return false;
    return true;
}
bool guest_read_bytes(const guest_memory *m, uint64_t a, void *d, size_t n) {
    if (n && !d) return false;
    if (!guest_check_range(m, a, n, GUEST_PAGE_READ)) return false;
    if (n) memcpy(d, m->bytes + (size_t)a, n);
    return true;
}
bool guest_write_bytes(guest_memory *m, uint64_t a, const void *s, size_t n) {
    if (n && !s) return false;
    if (!guest_check_range(m, a, n, GUEST_PAGE_WRITE)) return false;
    if (n) memcpy(m->bytes + (size_t)a, s, n);
    return true;
}
bool guest_copy_bytes(guest_memory *m, uint64_t d, uint64_t s, size_t n) {
    if (!guest_check_range(m, s, n, GUEST_PAGE_READ) ||
        !guest_check_range(m, d, n, GUEST_PAGE_WRITE)) return false;
    if (n) memmove(m->bytes + (size_t)d, m->bytes + (size_t)s, n);
    return true;
}
bool guest_fill_bytes(guest_memory *m, uint64_t d, uint8_t v, size_t n) {
    if (!guest_check_range(m, d, n, GUEST_PAGE_WRITE)) return false;
    if (n) memset(m->bytes + (size_t)d, v, n);
    return true;
}
