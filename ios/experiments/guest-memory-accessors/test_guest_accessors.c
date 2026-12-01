#include "guest_accessors.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define PAGES 8u
#define SIZE (PAGES * GUEST_PAGE_SIZE)
int main(void) {
    uint8_t bytes[SIZE] = {0}, perms[PAGES];
    memset(perms, GUEST_PAGE_READ | GUEST_PAGE_WRITE, sizeof perms);
    guest_memory m = {bytes, sizeof bytes, perms, PAGES};
    const uint8_t scalar[] = {0x11,0x22,0x33,0x44,0x55,0x66,0x77,0x88};
    uint8_t out[16] = {0};
    assert(guest_write_bytes(&m, GUEST_PAGE_SIZE-3, scalar, 8));
    assert(guest_read_bytes(&m, GUEST_PAGE_SIZE-3, out, 8));
    assert(memcmp(scalar, out, 8) == 0);
    uint8_t simd[16], simd_out[16], x87[10], x87_out[10];
    for (size_t i=0;i<16;i++) simd[i]=(uint8_t)(i*7u);
    for (size_t i=0;i<10;i++) x87[i]=(uint8_t)(0xA0u+i);
    assert(guest_write_bytes(&m, 2*GUEST_PAGE_SIZE-8, simd, 16));
    assert(guest_read_bytes(&m, 2*GUEST_PAGE_SIZE-8, simd_out, 16));
    assert(memcmp(simd,simd_out,16)==0);
    assert(guest_write_bytes(&m, 3*GUEST_PAGE_SIZE-4, x87, 10));
    assert(guest_read_bytes(&m, 3*GUEST_PAGE_SIZE-4, x87_out, 10));
    assert(memcmp(x87,x87_out,10)==0);
    perms[4]=GUEST_PAGE_READ;
    uint8_t denied[12]; memset(denied,0x5A,sizeof denied);
    assert(!guest_write_bytes(&m,4*GUEST_PAGE_SIZE-6,denied,sizeof denied));
    memset(out,0xFF,12);
    assert(guest_read_bytes(&m,4*GUEST_PAGE_SIZE-6,out,12));
    for(size_t i=0;i<12;i++) assert(out[i]==0);
    perms[4]=GUEST_PAGE_READ|GUEST_PAGE_WRITE;
    assert(guest_write_bytes(&m,5*GUEST_PAGE_SIZE,scalar,8));
    assert(guest_copy_bytes(&m,5*GUEST_PAGE_SIZE+2,5*GUEST_PAGE_SIZE,6));
    const uint8_t overlap[]={0x11,0x22,0x11,0x22,0x33,0x44,0x55,0x66};
    assert(memcmp(bytes+5*GUEST_PAGE_SIZE,overlap,8)==0);
    assert(guest_fill_bytes(&m,6*GUEST_PAGE_SIZE-2,0xC3,8));
    for(size_t i=6*GUEST_PAGE_SIZE-2;i<6*GUEST_PAGE_SIZE+6;i++) assert(bytes[i]==0xC3);
    perms[6]=GUEST_PAGE_READ;
    assert(!guest_copy_bytes(&m,6*GUEST_PAGE_SIZE,7*GUEST_PAGE_SIZE,8));
    assert(!guest_fill_bytes(&m,6*GUEST_PAGE_SIZE,0xEE,8));
    assert(!guest_check_range(&m,UINT64_MAX-2,8,GUEST_PAGE_READ));
    assert(!guest_check_range(&m,SIZE-2,8,GUEST_PAGE_READ));
    assert(guest_check_range(&m,SIZE,0,GUEST_PAGE_READ));
    puts("PASS: guest accessor semantic prototype");
    return 0;
}
