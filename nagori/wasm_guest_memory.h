#ifndef NAGORI_WASM_GUEST_MEMORY_H
#define NAGORI_WASM_GUEST_MEMORY_H
#include <stdint.h>
#include <stddef.h>
void *void_guest_translate(uint32_t guest_va);
void *void_guest_addr(uint32_t guest_va);
uint32_t void_guest_reverse(const void *host_ptr);
#ifndef RECOMP_TYPES_H
#define ADDR(va) ((uintptr_t)void_guest_addr((uint32_t)(va)))
#define GPTR(va) ((uint32_t)(va) ? (void *)void_guest_addr((uint32_t)(va)) : (void *)0)
#define GVA(p) void_guest_reverse((const void *)(p))
#define MEM8(va)  (*(uint8_t *)ADDR(va))
#define MEM16(va) (*(uint16_t *)ADDR(va))
#define MEM32(va) (*(uint32_t *)ADDR(va))
#define MEM64(va) (*(uint64_t *)ADDR(va))
#define MEMF(va)  (*(float *)ADDR(va))
#define MEMD(va)  (*(double *)ADDR(va))
#endif
uint32_t void_vm_alloc(uint32_t,uint32_t,uint32_t,uint32_t);
int void_vm_free(uint32_t,uint32_t,uint32_t);
int void_vm_protect(uint32_t,uint32_t,uint32_t,uint32_t *);
int void_vm_readable(uint32_t,uint32_t);
int void_vm_writable(uint32_t,uint32_t);
int void_vm_snapshot_safe(uint32_t);
int void_vm_release_range(uint32_t address, uint32_t size);
int void_guest_reserve(void);
void void_install_fault_handlers(void);
int void_fault_guest(uintptr_t fault, uint32_t *guest_va);
uint32_t void_vm_query(uint32_t address, uint32_t info);
int void_vm_find(const uint8_t *pattern, uint32_t length, uint32_t *hits, int max);
void void_vm_stats(uint64_t *committed, uint64_t *reserved, uint64_t *resident);
int void_vm_claim(uint32_t,uint32_t,uint32_t);
uint32_t void_vm_map_file(int,uint64_t,uint32_t,int,int);
int void_vm_unmap_file(uint32_t);
uint64_t void_vm_committed_bytes(void);
uint64_t void_vm_peak_bytes(void);
#endif
