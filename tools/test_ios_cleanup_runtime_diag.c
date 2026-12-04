#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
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

    /* Two callback VAs were retained above; 127 new VAs exceed the 128-slot table by one. */
    reset_log();
    for (uint32_t i = 0; i < 127u; ++i) {
        uint32_t target = 0xB0000000u + i;
        s2_cleanup_diag_callback_begin(target);
        fake_now_ns += 1000ull;
        s2_cleanup_diag_callback_end(target);
    }
    s2_cleanup_diag_report();
    require_contains("key-overflow=1");
    require_contains("callbacks=128");

    puts("PASS: cleanup diagnostic aggregates, active snapshot, and attribution overflow reporting");
    return 0;
}
