#include "host.h"
#include "s2texconv.h"
#include "s2tc.h"

#include <stdint.h>
#include <string.h>
#include <time.h>
#if defined(__APPLE__)
#include <sys/sysctl.h>
#endif

/*
 * Prepare the same persistent ETC2 texture cache used by the Android port.
 * This runs before the game starts, on the app's background queue. The cache
 * lives beside the imported game files and is validated against package
 * signatures by the upstream converter on every launch.
 *
 * Return: 0 = valid cache already present, 1 = converted now, -1 = unavailable.
 * A failure is non-fatal: the renderer retains its original RGBA8 fallback.
 */
typedef struct {
    int state;
    int64_t done;
    int64_t total;
    int64_t bytes_done;
    int64_t bytes_total;
    int64_t levels;
} s2r_ios_texture_progress;

void s2r_ios_texture_cache_progress(s2r_ios_texture_progress *out)
{
    if (!out) return;
    s2texconv_progress progress;
    memset(&progress, 0, sizeof progress);
    s2texconv_get_progress(&progress);
    out->state = progress.state;
    out->done = progress.done;
    out->total = progress.total;
    out->bytes_done = progress.bytes_done;
    out->bytes_total = progress.bytes_total;
    out->levels = progress.levels;
}

static uint64_t s2r_ios_monotonic_ns(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) return 0;
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static double s2r_ios_elapsed_ms(uint64_t start, uint64_t end)
{
    return end >= start ? (double)(end - start) / 1000000.0 : 0.0;
}

/* Four-GiB devices use one worker: concurrent RGBA staging buffers for large
   textures can otherwise create a substantial first-run memory spike. */
static int s2r_ios_texture_worker_count(int requested, uint64_t *physical_bytes, int *memory_known)
{
    int workers = requested < 1 ? 1 : requested > 2 ? 2 : requested;
    if (physical_bytes) *physical_bytes = 0;
    if (memory_known) *memory_known = 0;
#if defined(__APPLE__)
    uint64_t memory = 0;
    size_t size = sizeof memory;
    if (sysctlbyname("hw.memsize", &memory, &size, NULL, 0) == 0 && size == sizeof memory) {
        if (physical_bytes) *physical_bytes = memory;
        if (memory_known) *memory_known = 1;
        if (memory < (6ull << 30)) workers = 1;
    } else {
        workers = 1;
    }
#endif
    return workers;
}

int s2r_ios_prepare_texture_cache(const char *game_dir, int threads)
{
    if (!game_dir || !*game_dir) return -1;

    uint64_t scan_start = s2r_ios_monotonic_ns();
    s2texconv_status status;
    memset(&status, 0, sizeof status);
    int scan_result = s2texconv_scan(game_dir, &status);
    uint64_t scan_end = s2r_ios_monotonic_ns();
    double scan_ms = s2r_ios_elapsed_ms(scan_start, scan_end);
    if (scan_result != 0) {
        s2texconv_progress progress;
        memset(&progress, 0, sizeof progress);
        s2texconv_get_progress(&progress);
        void_log("[texcache] iOS scan failed after %.1f ms; using RGBA8 fallback: %s",
            scan_ms, progress.message[0] ? progress.message : "unknown scan error");
        return -1;
    }

    if (status.converted_format == S2TC_FORMAT_ETC2 && !status.stale &&
        s2tc_covered(status.converted_sources) == S2TC_SOURCES_ALL) {
        void_log("[texcache] iOS ETC2 cache valid: %lld textures, %.1f MB (warm scan %.1f ms)",
            (long long)status.converted_textures, (double)status.converted_bytes / 1048576.0, scan_ms);
        return 0;
    }

    uint64_t physical_bytes = 0;
    int memory_known = 0;
    int workers = s2r_ios_texture_worker_count(threads, &physical_bytes, &memory_known);
    void_log("[texcache] building ETC2 cache (workers=%d, physical memory %.1f GiB%s)",
        workers, (double)physical_bytes / 1073741824.0, memory_known ? "" : ", unknown");
    uint64_t convert_start = s2r_ios_monotonic_ns();
    int result = s2texconv_convert_sources(game_dir, game_dir, S2TC_FORMAT_ETC2,
        workers, NULL, -1, S2TC_SOURCES_ALL);
    uint64_t convert_end = s2r_ios_monotonic_ns();
    double convert_ms = s2r_ios_elapsed_ms(convert_start, convert_end);
    if (result != 0) {
        s2texconv_progress progress;
        memset(&progress, 0, sizeof progress);
        s2texconv_get_progress(&progress);
        void_log("[texcache] iOS conversion failed after %.1f ms; using RGBA8 fallback: %s",
            convert_ms, progress.message[0] ? progress.message : "unknown conversion error");
        return -1;
    }

    /* A zero return means the converter has fsynced the complete cache header
       and atomically committed the cache file. Re-scanning every package here
       would repeat the full package inventory/signature work just completed. */
    s2texconv_progress final_progress;
    memset(&final_progress, 0, sizeof final_progress);
    s2texconv_get_progress(&final_progress);
    if (final_progress.state != S2TEXCONV_DONE) {
        void_log("[texcache] converter returned success without DONE state; keeping RGBA8 fallback");
        return -1;
    }
    void_log("[texcache] iOS ETC2 cache committed: %lld/%lld package stages, %lld mip levels, %.1f MB",
        (long long)final_progress.done, (long long)final_progress.total,
        (long long)final_progress.levels, (double)final_progress.bytes_done / 1048576.0);
    void_log("[texcache] timing: cache scan %.1f ms, conversion+commit %.1f ms; workers=%d",
        scan_ms, convert_ms, workers);
    return 1;
}
