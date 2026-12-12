/* Nagori/WebAssembly guest memory adapter — experimental integration layer.
 * 32-bit Win32 guest VAs are translated through a sparse page table.
 * One contiguous host backing allocation per reservation preserves GPTR spans.
 * Protection is tracked for checked VM APIs; raw MEM lvalue protection is NOT
 * hardware-enforced in this WASM implementation yet.
 */
#include "wasm_guest_memory.h"
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <unistd.h>

#define PAGES (1u << 20)
#define MAX_REGIONS 256u
#define PAGE_SHIFT 12u
#define GUEST_USER_TOP 0xFFFE0000u
#define PAGE_SIZE 4096u
#define GRANULE 65536u
#define ST_FREE 0u
#define ST_RESERVE 1u
#define ST_COMMIT 2u
#define MEM_COMMIT_ 0x1000u
#define MEM_RESERVE_ 0x2000u
#define MEM_DECOMMIT_ 0x4000u
#define MEM_RELEASE_ 0x8000u
#define PAGE_NOACCESS_ 0x01u
#define PAGE_READONLY_ 0x02u
#define PAGE_READWRITE_ 0x04u
#define PAGE_WRITECOPY_ 0x08u
#define PAGE_EXECUTE_ 0x10u
#define PAGE_EXECUTE_READ_ 0x20u
#define PAGE_EXECUTE_READWRITE_ 0x40u
#define PAGE_EXECUTE_WRITECOPY_ 0x80u

typedef struct {
    uint32_t base, size, first_page, page_count;
    uint8_t *backing;
    uint8_t used;
} guest_region;

static uint8_t *page_table[PAGES];
static uint16_t page_owner[PAGES];
static uint8_t page_state[PAGES];
static uint16_t page_protection[PAGES];
static guest_region regions[MAX_REGIONS];
static uint64_t committed_bytes, peak_committed_bytes;

static int valid_protection(uint32_t p) {
    switch (p & 0xffu) {
    case PAGE_NOACCESS_: case PAGE_READONLY_: case PAGE_READWRITE_:
    case PAGE_WRITECOPY_: case PAGE_EXECUTE_: case PAGE_EXECUTE_READ_:
    case PAGE_EXECUTE_READWRITE_: case PAGE_EXECUTE_WRITECOPY_: return 1;
    default: return 0;
    }
}
static guest_region *find_region(uint32_t va, uint32_t size) {
    if (!size || (uint64_t)va + size > 0x100000000ull) return NULL;
    uint32_t first=va>>PAGE_SHIFT, last=(uint32_t)(((uint64_t)va+size-1)>>PAGE_SHIFT);
    uint16_t owner=page_owner[first];
    if (!owner) return NULL;
    guest_region *r=&regions[owner-1];
    if (!r->used || first<r->first_page || last>=r->first_page+r->page_count) return NULL;
    for (uint32_t p=first;p<=last;p++) if(page_owner[p]!=owner) return NULL;
    return r;
}
static uint32_t find_free_base(uint32_t size) {
    uint32_t need=(size+GRANULE-1)/GRANULE, run=0;
    for(uint32_t g=1;g<(GUEST_USER_TOP/GRANULE);g++) {
        uint32_t p=g*(GRANULE/PAGE_SIZE);
        int free=1;
        for(uint32_t j=0;j<GRANULE/PAGE_SIZE;j++) if(page_owner[p+j]) {free=0;break;}
        run=free?run+1:0;
        if(run==need) return (g+1-need)*GRANULE;
    }
    return 0;
}
static uint32_t reserve_exact(uint32_t base,uint32_t size) {
    if(!size || (base&(GRANULE-1)) || (size&(GRANULE-1)) ||
       (uint64_t)base+size>GUEST_USER_TOP) return 0;
    uint32_t first=base>>PAGE_SHIFT, count=size>>PAGE_SHIFT;
    for(uint32_t i=0;i<count;i++) if(page_owner[first+i]) return 0;
    uint32_t slot;
    for(slot=0;slot<MAX_REGIONS && regions[slot].used;slot++) {}
    if(slot==MAX_REGIONS) return 0;
    regions[slot]=(guest_region){base,size,first,count,NULL,1};
    for(uint32_t i=0;i<count;i++) {
        page_owner[first+i]=(uint16_t)(slot+1);
        page_state[first+i]=ST_RESERVE;
    }
    return base;
}
static int ensure_backing(guest_region *r) {
    if(r->backing) return 1;
    r->backing=(uint8_t*)calloc(1,r->size);
    if(!r->backing) return 0;
    return 1;
}
static int commit_range(uint32_t va,uint32_t size,uint32_t protection) {
    guest_region *r=find_region(va,size);
    if(!r || !ensure_backing(r)) return 0;
    uint32_t first=va>>PAGE_SHIFT, count=size>>PAGE_SHIFT;
    for(uint32_t i=0;i<count;i++) {
        uint32_t p=first+i;
        page_table[p]=r->backing+(size_t)(p-r->first_page)*PAGE_SIZE;
        if(page_state[p]!=ST_COMMIT) committed_bytes+=PAGE_SIZE;
        page_state[p]=ST_COMMIT;
        page_protection[p]=(uint16_t)protection;
    }
    if(committed_bytes>peak_committed_bytes) peak_committed_bytes=committed_bytes;
    return 1;
}
void *void_guest_translate(uint32_t va) {
    uint32_t p=va>>PAGE_SHIFT;
    if(p>=PAGES || page_state[p]!=ST_COMMIT || !page_table[p]) return NULL;
    return page_table[p]+(va&(PAGE_SIZE-1));
}
uint32_t void_guest_reverse(const void *ptr) {
    uintptr_t q=(uintptr_t)ptr;
    for(uint32_t i=0;i<MAX_REGIONS;i++) {
        guest_region *r=&regions[i];
        if(!r->used || !r->backing) continue;
        uintptr_t b=(uintptr_t)r->backing;
        if(q>=b && q<b+r->size) return r->base+(uint32_t)(q-b);
    }
    return 0;
}
uint32_t void_vm_alloc(uint32_t address,uint32_t size,uint32_t type,uint32_t protect) {
    if(!size || !valid_protection(protect)) return 0;
    /* Upstream compatibility: MEM_COMMIT with NULL address implies reserve+commit. */
    if(!address && (type&MEM_COMMIT_)) type|=MEM_RESERVE_;
    uint32_t base=address&~(GRANULE-1);
    uint32_t end=(uint32_t)(((uint64_t)address+size+PAGE_SIZE-1)&~(uint64_t)(PAGE_SIZE-1));
    uint32_t span=end-base;
    if(type&MEM_RESERVE_) {
        if(!address) { span=(size+PAGE_SIZE-1)&~(PAGE_SIZE-1); span=(span+GRANULE-1)&~(GRANULE-1); base=find_free_base(span); }
        else span=(span+GRANULE-1)&~(GRANULE-1);
        if(!base || !reserve_exact(base,span)) return 0;
        if(type&MEM_COMMIT_) {
            uint32_t cbase=address?address&~(PAGE_SIZE-1):base;
            uint32_t cend=(uint32_t)(((uint64_t)address+size+PAGE_SIZE-1)&~(uint64_t)(PAGE_SIZE-1));
            if(!commit_range(cbase,cend-cbase,protect)) return 0;
        }
        return base;
    }
    uint32_t cbase=address&~(PAGE_SIZE-1);
    uint32_t cend=(uint32_t)(((uint64_t)address+size+PAGE_SIZE-1)&~(uint64_t)(PAGE_SIZE-1));
    for(uint32_t p=cbase>>PAGE_SHIFT;p<cend>>PAGE_SHIFT;p++) if(!page_owner[p]) return 0;
    return commit_range(cbase,cend-cbase,protect)?cbase:0;
}
int void_vm_free(uint32_t address,uint32_t size,uint32_t type) {
    if(type&MEM_RELEASE_) {
        if(size || (address&(GRANULE-1))) return 0;
        uint32_t p=address>>PAGE_SHIFT; uint16_t owner=page_owner[p];
        if(!owner) return 0;
        guest_region *r=&regions[owner-1];
        if(!r->used || r->base!=address) return 0;
        for(uint32_t i=0;i<r->page_count;i++) {
            uint32_t q=r->first_page+i;
            if(page_state[q]==ST_COMMIT) committed_bytes-=PAGE_SIZE;
            page_table[q]=NULL; page_owner[q]=0; page_state[q]=ST_FREE; page_protection[q]=0;
        }
        free(r->backing); memset(r,0,sizeof(*r)); return 1;
    }
    if(type&MEM_DECOMMIT_) {
        if(!size || (address&(PAGE_SIZE-1)) || (size&(PAGE_SIZE-1)) || !find_region(address,size)) return 0;
        uint32_t first=address>>PAGE_SHIFT,count=size>>PAGE_SHIFT;
        for(uint32_t i=0;i<count;i++) {
            uint32_t p=first+i;
            if(page_state[p]==ST_COMMIT) committed_bytes-=PAGE_SIZE;
            if(page_table[p]) memset(page_table[p],0,PAGE_SIZE);
            page_table[p]=NULL; page_state[p]=ST_RESERVE; page_protection[p]=0;
        }
        return 1;
    }
    return 0;
}
int void_vm_protect(uint32_t address,uint32_t size,uint32_t protection,uint32_t *old) {
    if(!size || !valid_protection(protection) || (address&(PAGE_SIZE-1)) || (size&(PAGE_SIZE-1))) return 0;
    if(!find_region(address,size)) return 0;
    uint32_t first=address>>PAGE_SHIFT,count=size>>PAGE_SHIFT;
    for(uint32_t i=0;i<count;i++) if(page_state[first+i]!=ST_COMMIT) return 0;
    if(old) *old=page_protection[first];
    for(uint32_t i=0;i<count;i++) page_protection[first+i]=(uint16_t)protection;
    return 1;
}
static int access_ok(uint32_t address,uint32_t size,int write) {
    if(!size) return 1;
    uint64_t end=(uint64_t)address+size;
    if(end>0x100000000ull) return 0;
    for(uint32_t p=address>>PAGE_SHIFT;p<=(uint32_t)((end-1)>>PAGE_SHIFT);p++) {
        uint32_t prot=page_protection[p]&0xffu;
        if(page_state[p]!=ST_COMMIT || prot==PAGE_NOACCESS_ ||
           (write && (prot==PAGE_READONLY_ || prot==PAGE_EXECUTE_ || prot==PAGE_EXECUTE_READ_))) return 0;
    }
    return 1;
}
int void_vm_readable(uint32_t a,uint32_t n){return access_ok(a,n,0);}
int void_vm_writable(uint32_t a,uint32_t n){return access_ok(a,n,1);}
int void_guest_reserve(void) { return 1; }
int void_vm_claim(uint32_t address,uint32_t size,uint32_t protection) {
    return void_vm_alloc(address,size,MEM_RESERVE_|MEM_COMMIT_,protection)==address;
}
/* WASMFS-backed file mapping is copy-in, not OS mmap/MAP_SHARED. This matches
 * read-only game asset use; writable shared mappings remain unsupported. */
uint32_t void_vm_map_file(int fd,uint64_t offset,uint32_t size,int writable,int shared) {
    (void)shared;
    uint32_t base=void_vm_alloc(0,size,MEM_RESERVE_|MEM_COMMIT_,
        writable?PAGE_READWRITE_:PAGE_READONLY_);
    if(!base) return 0;
    uint8_t *dst=(uint8_t*)void_guest_translate(base);
    uint32_t done=0;
    while(done<size) {
        ssize_t n=pread(fd,dst+done,size-done,(off_t)(offset+done));
        if(n<=0) { void_vm_free(base,0,MEM_RELEASE_); return 0; }
        done+=(uint32_t)n;
    }
    return base;
}
int void_vm_unmap_file(uint32_t address) {
    return void_vm_free(address&~(GRANULE-1),0,MEM_RELEASE_);
}
uint64_t void_vm_committed_bytes(void){return committed_bytes;}
uint64_t void_vm_peak_bytes(void){return peak_committed_bytes;}
