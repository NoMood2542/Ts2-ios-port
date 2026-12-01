#include "host.h"

#include <pthread.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>

extern uint8_t recomp_guest_read8(uint32_t);
extern uint16_t recomp_guest_read16(uint32_t);
extern uint32_t recomp_guest_read32(uint32_t);
extern uint64_t recomp_guest_read64(uint32_t);
extern uint8_t recomp_guest_write8(uint32_t, uint8_t);
extern uint16_t recomp_guest_write16(uint32_t, uint16_t);
extern uint32_t recomp_guest_write32(uint32_t, uint32_t);
extern uint64_t recomp_guest_write64(uint32_t, uint64_t);
extern uint32_t recomp_guest_bitop32(uint32_t, uint32_t, uint32_t);

static _Thread_local jmp_buf *active_trap;

void void_log(const char *fmt, ...) { va_list ap; va_start(ap, fmt); vfprintf(stderr, fmt, ap); fputc(10, stderr); va_end(ap); }
void void_set_last_error(uint32_t error) { (void)error; }
void void_lift_trap(uint32_t address, const char *instruction)
{
    (void)address;
    (void)instruction;
    if (active_trap) longjmp(*active_trap, 1);
    _Exit(91);
}

#define EXPECT_TRAP(statement) do { \
    jmp_buf env; active_trap = &env; \
    if (setjmp(env) == 0) { statement; active_trap = NULL; \
        fprintf(stderr, "expected guest protection trap: %s\\n", #statement); return 1; } \
    active_trap = NULL; \
} while (0)

static uint32_t guest_base;

static void *toggle_protection(void *unused)
{
    (void)unused;
    for (int i = 0; i < 20000; ++i) {
        uint32_t protection = (i & 1) ? 0x02u : 0x01u; /* READONLY / NOACCESS */
        if (!void_vm_protect(guest_base + 4096u, 4096u, protection, NULL)) return (void *)1;
    }
    return NULL;
}

static void *concurrent_reader(void *unused)
{
    (void)unused;
    for (int i = 0; i < 20000; ++i) {
        jmp_buf env;
        active_trap = &env;
        if (setjmp(env) == 0) (void)recomp_guest_read64(guest_base + 4092u);
        active_trap = NULL;
    }
    return NULL;
}

int main(void)
{
    if (!void_guest_reserve()) {
        fputs("void_guest_reserve failed\\n", stderr);
        return 2;
    }
    guest_base = void_vm_alloc(0, 65536u, 0x3000u, 0x04u);
    if (!guest_base) {
        fputs("void_vm_alloc failed\\n", stderr);
        return 3;
    }

    /* Exercise real bulk, SIMD-sized, and x87-sized checked operations. */
    uint8_t simd_in[16], simd_out[16], x87_in[10], x87_out[10];
    for (unsigned i = 0; i < sizeof simd_in; ++i) simd_in[i] = (uint8_t)(i * 7u + 3u);
    for (unsigned i = 0; i < sizeof x87_in; ++i) x87_in[i] = (uint8_t)(0xA0u + i);
    recomp_guest_write_bytes(guest_base + 4088u, simd_in, sizeof simd_in);
    recomp_guest_read_bytes(guest_base + 4088u, simd_out, sizeof simd_out);
    if (memcmp(simd_in, simd_out, sizeof simd_in)) {
        fputs("16-byte SIMD-sized checked read/write mismatch\\n", stderr);
        return 11;
    }
    recomp_guest_write_bytes(guest_base + 5000u, x87_in, sizeof x87_in);
    recomp_guest_read_bytes(guest_base + 5000u, x87_out, sizeof x87_out);
    if (memcmp(x87_in, x87_out, sizeof x87_in)) {
        fputs("10-byte x87-sized checked read/write mismatch\\n", stderr);
        return 12;
    }
    uint8_t overlap_in[16], overlap_out[16];
    for (unsigned i = 0; i < sizeof overlap_in; ++i) overlap_in[i] = (uint8_t)(0x30u + i);
    recomp_guest_write_bytes(guest_base + 7000u, overlap_in, sizeof overlap_in);
    recomp_guest_copy_bytes(guest_base + 7004u, guest_base + 7000u, 12u);
    recomp_guest_read_bytes(guest_base + 7000u, overlap_out, sizeof overlap_out);
    if (memcmp(overlap_out, overlap_in, 4u) ||
        memcmp(overlap_out + 4u, overlap_in, 12u)) {
        fputs("checked overlapping copy did not preserve memmove semantics\\n", stderr);
        return 14;
    }
    /* Atomic checked BT/BTS/BTR/BTC semantics and read-only permission. */
    if (recomp_guest_write32(guest_base + 8000u, 0x10u) != 0x10u) return 16;
    if (recomp_guest_bitop32(guest_base + 8000u, 4u, 0u) != 0x10u) return 17; /* BT */
    if (recomp_guest_bitop32(guest_base + 8000u, 4u, 1u) != 0x10u) return 18; /* BTS */
    if (recomp_guest_read32(guest_base + 8000u) != 0x10u) return 19;
    if (recomp_guest_bitop32(guest_base + 8000u, 4u, 2u) != 0x10u) return 20; /* BTR */
    if (recomp_guest_read32(guest_base + 8000u) != 0u) return 21;
    if (recomp_guest_bitop32(guest_base + 8000u, 4u, 3u) != 0u) return 22; /* BTC */
    if (recomp_guest_read32(guest_base + 8000u) != 0x10u) return 23;
    if (!void_vm_protect(guest_base + 8192u, 4096u, 0x02u, NULL)) return 24;
    if (recomp_guest_bitop32(guest_base + 8192u, 0u, 0u) != 0u) return 25;
    EXPECT_TRAP((void)recomp_guest_bitop32(guest_base + 8192u, 0u, 1u));
    if (recomp_guest_read32(guest_base + 8192u) != 0u) return 26;
    if (!void_vm_protect(guest_base + 8192u, 4096u, 0x04u, NULL)) return 27;

    recomp_guest_fill_repeat(guest_base + 6100u, 0xA1B2u, 2u, 4u);
    uint16_t repeated_words[4];
    recomp_guest_read_bytes(guest_base + 6100u, repeated_words, sizeof repeated_words);
    for (unsigned i = 0; i < 4; ++i) if (repeated_words[i] != 0xA1B2u) return 15;
    recomp_guest_fill_bytes(guest_base + 6000u, 0x5Au, 28u);
    uint8_t env[28];
    recomp_guest_read_bytes(guest_base + 6000u, env, sizeof env);
    for (unsigned i = 0; i < sizeof env; ++i) if (env[i] != 0x5Au) return 13;

    recomp_guest_write32(guest_base + 8000u, 1u);
    if (recomp_guest_bitop32(guest_base + 8000u, 3u, 1u) != 1u) return 16;
    if (recomp_guest_read32(guest_base + 8000u) != 9u) return 17;
    if (recomp_guest_bitop32(guest_base + 8000u, 0u, 2u) != 9u) return 18;
    if (recomp_guest_read32(guest_base + 8000u) != 8u) return 19;
    if (recomp_guest_bitop32(guest_base + 8000u, 3u, 3u) != 8u) return 20;
    if (recomp_guest_read32(guest_base + 8000u) != 0u) return 21;
    recomp_guest_write32(guest_base + 4096u, 0x13579BDFu);

    /* A mixed 4 KiB permission boundary inside a 16 KiB host page. */
    if (recomp_guest_write32(guest_base + 4092u, 0xA1B2C3D4u) != 0xA1B2C3D4u) return 4;
    if (!void_vm_protect(guest_base + 4096u, 4096u, 0x02u, NULL)) return 5;
    EXPECT_TRAP((void)recomp_guest_write64(guest_base + 4092u, UINT64_C(0x1122334455667788)));
    EXPECT_TRAP((void)recomp_guest_bitop32(guest_base + 4096u, 0u, 1u));
    if (recomp_guest_read32(guest_base + 4096u) != 0x13579BDFu) return 22;
    if (recomp_guest_read32(guest_base + 4092u) != 0xA1B2C3D4u) {
        fputs("cross-page denied write partially modified the writable page\\n", stderr);
        return 6;
    }

    if (!void_vm_protect(guest_base + 4096u, 4096u, 0x01u, NULL)) return 7;
    EXPECT_TRAP((void)recomp_guest_read64(guest_base + 4092u));

    /* The permission metadata and actual copy must serialize with protect. */
    pthread_t writer, reader;
    if (pthread_create(&writer, NULL, toggle_protection, NULL)) return 8;
    if (pthread_create(&reader, NULL, concurrent_reader, NULL)) return 9;
    void *writer_result = NULL;
    pthread_join(writer, &writer_result);
    pthread_join(reader, NULL);
    if (writer_result) {
        fputs("concurrent protection changes failed\\n", stderr);
        return 10;
    }

    puts("PASS: upstream runtime checked accesses enforce cross-page permissions, prevent partial writes, and serialize with concurrent protection changes");
    return 0;
}
