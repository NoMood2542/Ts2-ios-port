#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdatomic.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>

static uint64_t fake_now_ns;
static char captured_log[8192];
static size_t captured_log_used;

uint32_t g_cur_func;

uint64_t void_stat_now(void)
{
    return fake_now_ns;
}

void void_log(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    int written = vsnprintf(
        captured_log + captured_log_used,
        sizeof captured_log - captured_log_used,
        format,
        args
    );
    va_end(args);
    if (written > 0) {
        size_t remaining = sizeof captured_log - captured_log_used;
        size_t added = (size_t)written < remaining ? (size_t)written : remaining - 1;
        captured_log_used += added;
    }
}

#include "ios_cleanup_runtime_diag.c"

static void reset_log(void)
{
    memset(captured_log, 0, sizeof captured_log);
    captured_log_used = 0;
}

static void require_contains(const char *needle)
{
    if (!strstr(captured_log, needle)) {
        fprintf(stderr, "missing diagnostic output: %s\n%s\n", needle, captured_log);
        assert(0);
    }
}


static _Atomic unsigned concurrent_ready;
static _Atomic int concurrent_release;

typedef struct {
    uint32_t object;
    uint32_t caller;
    uint32_t call_site;
} concurrent_worker_args;

static void *concurrent_cleanup_worker(void *opaque)
{
    const concurrent_worker_args *args = (const concurrent_worker_args *)opaque;
    s2_cleanup_diag_set_caller(args->caller, args->call_site);
    s2_cleanup_diag_enter(args->object);
    s2_cleanup_diag_progress(1024u);
    atomic_fetch_add_explicit(&concurrent_ready, 1u, memory_order_release);
    while (!atomic_load_explicit(&concurrent_release, memory_order_acquire)) {
        sched_yield();
    }
    s2_cleanup_diag_exit(2u, 1024u);
    return NULL;
}

static unsigned count_occurrences(const char *haystack, const char *needle)
{
    unsigned count = 0;
    size_t length = strlen(needle);
    while ((haystack = strstr(haystack, needle)) != NULL) {
        ++count;
        haystack += length;
    }
    return count;
}

int main(void)
{
    fake_now_ns = 1000000000ull;
    g_cur_func = 0xA0933FEAu;

    s2_cleanup_diag_set_caller(0xA095B50Cu, 0xA05EB15Cu);
    s2_cleanup_diag_enter(0x12345678u);
    s2_cleanup_diag_progress(256u);

    s2_cleanup_diag_callback_begin(0xA0102030u);
    fake_now_ns += 4000000ull;
    s2_cleanup_diag_callback_end(0xA0102030u);

    s2_cleanup_diag_helper_begin(0xA01B2CB6u);
    fake_now_ns += 3000000ull;
    s2_cleanup_diag_helper_end(0xA01B2CB6u);

    s2_cleanup_diag_helper_begin(0xA0824624u);
    fake_now_ns += 2000000ull;
    s2_cleanup_diag_helper_end(0xA0824624u);

    fake_now_ns += 1000000ull;
    s2_cleanup_diag_exit(2u, 300u);
    s2_cleanup_diag_report();

    require_contains("[s2-cleanup] 2s calls=1");
    require_contains("loops=300");
    require_contains("callbacks=1");
    require_contains("helpers=2");
    require_contains("exits(ref-retained/self-guard/full-cleanup)=0/0/1");
    require_contains("0xA095B50C=1/");
    require_contains("0xA05EB15C=1/");
    require_contains("0xA0102030=1/");
    require_contains("0xA01B2CB6=1/");
    require_contains("0xA0824624=1/");

    reset_log();
    s2_cleanup_diag_set_caller(0xA062A427u, 0xA062A4D3u);
    s2_cleanup_diag_enter(0x87654321u);
    s2_cleanup_diag_progress(512u);
    s2_cleanup_diag_callback_begin(0xA0ABCDEFu);
    s2_cleanup_diag_helper_begin(0xA0824624u);

    fake_now_ns += 300000000ull;
    s2_cleanup_diag_report();

    require_contains("[s2-cleanup] ACTIVE 300ms");
    require_contains("object=0x87654321");
    require_contains("caller=0xA062A427");
    require_contains("call_site=0xA062A4D3");
    require_contains("loops>=512");
    require_contains("callback=0xA0ABCDEF");
    require_contains("callback_ms=300.0");
    require_contains("helper=0xA0824624");
    require_contains("helper_ms=300.0");

    s2_cleanup_diag_helper_end(0xA0824624u);
    s2_cleanup_diag_callback_end(0xA0ABCDEFu);
    s2_cleanup_diag_exit(2u, 512u);

    /* Two callback VAs remain in the table; 127 new VAs exceed its 128-slot capacity by one. */
    reset_log();
    s2_cleanup_diag_enter(0xBEEF0001u);
    for (uint32_t i = 0; i < 127u; ++i) {
        uint32_t target = 0xB0000000u + i;
        s2_cleanup_diag_callback_begin(target);
        fake_now_ns += 1000ull;
        s2_cleanup_diag_callback_end(target);
    }
    s2_cleanup_diag_exit(2u, 128u);
    s2_cleanup_diag_report();
    require_contains("key-overflow=1");
    require_contains("callbacks=128");


    /* Two simultaneous threads must retain independent active snapshots. */
    reset_log();
    atomic_store_explicit(&concurrent_ready, 0u, memory_order_relaxed);
    atomic_store_explicit(&concurrent_release, 0, memory_order_relaxed);
    concurrent_worker_args worker_args[2] = {
        {0x11111111u, 0xAAAA0001u, 0xBBBB0001u},
        {0x22222222u, 0xAAAA0002u, 0xBBBB0002u},
    };
    pthread_t workers[2];
    assert(pthread_create(&workers[0], NULL, concurrent_cleanup_worker, &worker_args[0]) == 0);
    assert(pthread_create(&workers[1], NULL, concurrent_cleanup_worker, &worker_args[1]) == 0);
    while (atomic_load_explicit(&concurrent_ready, memory_order_acquire) != 2u) {
        sched_yield();
    }
    fake_now_ns += 300000000ull;
    s2_cleanup_diag_report();
    assert(count_occurrences(captured_log, "[s2-cleanup] ACTIVE 300ms") == 2u);
    require_contains("object=0x11111111");
    require_contains("object=0x22222222");
    require_contains("caller=0xAAAA0001");
    require_contains("caller=0xAAAA0002");
    atomic_store_explicit(&concurrent_release, 1, memory_order_release);
    assert(pthread_join(workers[0], NULL) == 0);
    assert(pthread_join(workers[1], NULL) == 0);

    puts("PASS: cleanup diagnostic aggregates, per-thread active snapshots, and attribution overflow reporting");
    return 0;
}
