#ifndef GUEST_ACCESSORS_H
#define GUEST_ACCESSORS_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define GUEST_PAGE_SHIFT 12u
#define GUEST_PAGE_SIZE (1u << GUEST_PAGE_SHIFT)
#define GUEST_PAGE_READ 0x1u
#define GUEST_PAGE_WRITE 0x2u
typedef struct guest_memory {
    uint8_t *bytes;
    size_t size;
    const uint8_t *page_permissions;
    size_t page_count;
} guest_memory;
bool guest_check_range(const guest_memory *, uint64_t, size_t, uint8_t);
bool guest_read_bytes(const guest_memory *, uint64_t, void *, size_t);
bool guest_write_bytes(guest_memory *, uint64_t, const void *, size_t);
bool guest_copy_bytes(guest_memory *, uint64_t, uint64_t, size_t);
bool guest_fill_bytes(guest_memory *, uint64_t, uint8_t, size_t);
#endif
