/* Emscripten guest heaps: dlmalloc mspaces backed by the sparse guest VM.
 * This file is copied into the pinned upstream checkout during CI only.
 */
#define VOID_MEM_DIAG_IMPL 1
#include "host.h"
#include "wasm_guest_memory.h"
#include <stdatomic.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define MEM_COMMIT_  0x1000u
#define MEM_RESERVE_ 0x2000u
#define MEM_RELEASE_ 0x8000u
#define PAGE_READWRITE_ 0x04u

#define ONLY_MSPACES 1
#define MSPACES 1
#define HAVE_MORECORE 0
#define HAVE_MMAP 1
#define HAVE_MREMAP 0
#define USE_LOCKS 1
#define DEFAULT_GRANULARITY (256u * 1024u)
#define DEFAULT_MMAP_THRESHOLD (4u * 1024u * 1024u)
#define MALLOC_INSPECT_ALL 0
#define NO_MALLINFO 1
#define NO_MALLOC_STATS 1
#define LACKS_SCHED_H 0
static void *guest_sys_alloc(size_t size);
static int guest_sys_free(void *p, size_t size);
#define MMAP(s) guest_sys_alloc(s)
#define DIRECT_MMAP(s) guest_sys_alloc(s)
#define MUNMAP(a, s) guest_sys_free((a), (s))
#define PROCEED_ON_ERROR 0
#define ABORT void_fatal("dlmalloc detected heap corruption")
#include "../reference/dlmalloc/doc/dlalloc-2.8.6/malloc.c"

#define MAX_HEAPS 256
#define BLOCK_MAGIC 0x48454150u

typedef struct {
    uint32_t handle;
    mspace space;
    _Atomic uint64_t live_bytes;
    _Atomic uint64_t live_blocks;
} wasm_heap;

static wasm_heap heaps[MAX_HEAPS];
static int heap_count;
static uint32_t process_heap;
static pthread_mutex_t heap_lock = PTHREAD_MUTEX_INITIALIZER;
int void_mem_diag_enabled = 0;

static void *guest_sys_alloc(size_t size) {
    if (!size || size > 0x7FFF0000u) return (void *)MFAIL;
    uint32_t va = void_vm_alloc(0, (uint32_t)size,
        MEM_RESERVE_ | MEM_COMMIT_, PAGE_READWRITE_);
    return va ? GPTR(va) : (void *)MFAIL;
}

static int guest_sys_free(void *p, size_t size) {
    uint32_t va = GVA(p);
    if (!va || !size || (va & 0xFFFu)) return -1;
    return void_vm_release_range(va, (uint32_t)size);
}

static wasm_heap *heap_find(uint32_t handle) {
    for (int i=0;i<heap_count;i++)
        if (heaps[i].handle==handle && heaps[i].space) return &heaps[i];
    return NULL;
}

static uint32_t heap_create_locked(void) {
    if (heap_count>=MAX_HEAPS) return 0;
    mspace space=create_mspace(0,1);
    if (!space) return 0;
    void *descriptor=mspace_calloc(space,1,64);
    if (!descriptor) { destroy_mspace(space); return 0; }
    wasm_heap *h=&heaps[heap_count++];
    memset(h,0,sizeof(*h));
    h->space=space;
    h->handle=GVA(descriptor);
    if (!h->handle) { destroy_mspace(space); h->space=NULL; return 0; }
    MEM32(h->handle)=0xEEFFEEFFu;
    return h->handle;
}

uint32_t void_heap_create(uint32_t initial,uint32_t maximum) {
    (void)initial; (void)maximum;
    pthread_mutex_lock(&heap_lock);
    uint32_t result=heap_create_locked();
    pthread_mutex_unlock(&heap_lock);
    return result;
}

int void_heap_destroy(uint32_t handle) {
    pthread_mutex_lock(&heap_lock);
    wasm_heap *h=heap_find(handle);
    if (!h || handle==process_heap) {
        pthread_mutex_unlock(&heap_lock);
        return 0;
    }
    destroy_mspace(h->space);
    h->space=NULL;
    pthread_mutex_unlock(&heap_lock);
    return 1;
}

uint32_t void_process_heap(void) {
    pthread_mutex_lock(&heap_lock);
    if (!process_heap) process_heap=heap_create_locked();
    uint32_t result=process_heap;
    pthread_mutex_unlock(&heap_lock);
    return result;
}

static uint32_t heap_alloc_locked(uint32_t handle,uint32_t size,int zero) {
    wasm_heap *h=heap_find(handle);
    if (!h || size>0x7FF00000u) return 0;
    size_t total=(size_t)size+8u;
    uint8_t *p=(uint8_t *)(zero?mspace_calloc(h->space,1,total):mspace_malloc(h->space,total));
    if (!p) return 0;
    uint32_t va=GVA(p);
    if (!va || va>UINT32_MAX-8u) { mspace_free(h->space,p); return 0; }
    uint32_t block=va+8u;
    MEM32(block-8u)=size;
    MEM32(block-4u)=BLOCK_MAGIC^handle;
    atomic_fetch_add_explicit(&h->live_bytes,size,memory_order_relaxed);
    atomic_fetch_add_explicit(&h->live_blocks,1,memory_order_relaxed);
    return block;
}

static int block_valid(uint32_t handle,uint32_t block) {
    return block>=0x10008u && !(block&7u) &&
        void_vm_readable(block-8u,8u) &&
        MEM32(block-4u)==(BLOCK_MAGIC^handle);
}

uint32_t void_heap_alloc(uint32_t handle,uint32_t size,int zero) {
    pthread_mutex_lock(&heap_lock);
    uint32_t result=heap_alloc_locked(handle,size,zero);
    pthread_mutex_unlock(&heap_lock);
    return result;
}

int void_heap_free(uint32_t handle,uint32_t block) {
    if (!block) return 1;
    pthread_mutex_lock(&heap_lock);
    wasm_heap *h=heap_find(handle);
    if (!h || !block_valid(handle,block)) {
        pthread_mutex_unlock(&heap_lock);
        return 0;
    }
    uint32_t size=MEM32(block-8u);
    MEM32(block-4u)=0;
    mspace_free(h->space,GPTR(block-8u));
    atomic_fetch_sub_explicit(&h->live_bytes,size,memory_order_relaxed);
    atomic_fetch_sub_explicit(&h->live_blocks,1,memory_order_relaxed);
    pthread_mutex_unlock(&heap_lock);
    return 1;
}

uint32_t void_heap_size(uint32_t handle,uint32_t block) {
    pthread_mutex_lock(&heap_lock);
    uint32_t result=(heap_find(handle) && block_valid(handle,block))?MEM32(block-8u):0xFFFFFFFFu;
    pthread_mutex_unlock(&heap_lock);
    return result;
}

uint32_t void_heap_realloc(uint32_t handle,uint32_t block,uint32_t size,int zero,int in_place_only) {
    pthread_mutex_lock(&heap_lock);
    wasm_heap *h=heap_find(handle);
    if (!h || !block_valid(handle,block) || size>0x7FF00000u) {
        pthread_mutex_unlock(&heap_lock);
        return 0;
    }
    uint32_t old=MEM32(block-8u);
    size_t total=(size_t)size+8u;
    uint8_t *p=(uint8_t *)(in_place_only
        ? mspace_realloc_in_place(h->space,GPTR(block-8u),total)
        : mspace_realloc(h->space,GPTR(block-8u),total));
    if (!p) { pthread_mutex_unlock(&heap_lock); return 0; }
    uint32_t va=GVA(p);
    if (!va || va>UINT32_MAX-8u) { pthread_mutex_unlock(&heap_lock); return 0; }
    uint32_t moved=va+8u;
    MEM32(moved-8u)=size;
    MEM32(moved-4u)=BLOCK_MAGIC^handle;
    if (zero && size>old) memset(GPTR(moved+old),0,size-old);
    if (size>=old) atomic_fetch_add_explicit(&h->live_bytes,size-old,memory_order_relaxed);
    else atomic_fetch_sub_explicit(&h->live_bytes,old-size,memory_order_relaxed);
    pthread_mutex_unlock(&heap_lock);
    return moved;
}

void void_heap_stats(uint64_t *footprint,uint64_t *peak,int *count,uint64_t *released) {
    uint64_t now=0,high=0;
    int live=0;
    pthread_mutex_lock(&heap_lock);
    for(int i=0;i<heap_count;i++) if(heaps[i].space) {
        now+=mspace_footprint(heaps[i].space);
        high+=mspace_max_footprint(heaps[i].space);
        live++;
    }
    pthread_mutex_unlock(&heap_lock);
    if(footprint) *footprint=now;
    if(peak) *peak=high;
    if(count) *count=live;
    if(released) *released=0;
}

void void_heap_live_stats(uint64_t *live_bytes,uint64_t *live_blocks) {
    uint64_t bytes=0,blocks=0;
    pthread_mutex_lock(&heap_lock);
    for(int i=0;i<heap_count;i++) if(heaps[i].space) {
        bytes+=atomic_load_explicit(&heaps[i].live_bytes,memory_order_relaxed);
        blocks+=atomic_load_explicit(&heaps[i].live_blocks,memory_order_relaxed);
    }
    pthread_mutex_unlock(&heap_lock);
    if(live_bytes) *live_bytes=bytes;
    if(live_blocks) *live_blocks=blocks;
}

void void_heaptrack_dump(void) { }

uint32_t void_galloc(uint32_t size) {
    uint32_t heap=void_process_heap();
    return heap?void_heap_alloc(heap,size,1):0;
}
void void_gfree(uint32_t va) {
    uint32_t heap=process_heap;
    if(va && heap) (void)void_heap_free(heap,va);
}
uint32_t void_gstrdup(const char *s) {
    if(!s) return 0;
    size_t n=strlen(s)+1u;
    if(n>UINT32_MAX) return 0;
    uint32_t va=void_galloc((uint32_t)n);
    if(va) memcpy(GPTR(va),s,n);
    return va;
}
