#include "host.h"
#include "s2texconv.h"
#include "s2tc.h"

#include <stdint.h>
#include <string.h>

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

int s2r_ios_prepare_texture_cache(const char *game_dir, int threads)
{
    if (!game_dir || !*game_dir) return -1;

    s2texconv_status status;
    memset(&status, 0, sizeof status);
    if (s2texconv_scan(game_dir, &status) != 0) {
        s2texconv_progress progress;
        memset(&progress, 0, sizeof progress);
        s2texconv_get_progress(&progress);
        void_log("[texcache] iOS scan unavailable; using RGBA8 fallback: %s",
            progress.message[0] ? progress.message : "unknown scan error");
        return -1;
    }

    if (status.converted_format == S2TC_FORMAT_ETC2 && !status.stale &&
        s2tc_covered(status.converted_sources) == S2TC_SOURCES_ALL) {
        void_log("[texcache] iOS ETC2 cache valid: %lld textures, %.1f MB",
            (long long)status.converted_textures, (double)status.converted_bytes / 1048576.0);
        return 0;
    }

    if (threads < 1) threads = 1;
    if (threads > 2) threads = 2;
    void_log("[texcache] building ETC2 cache for imported game data (threads=%d)", threads);
    int result = s2texconv_convert_sources(game_dir, game_dir, S2TC_FORMAT_ETC2,
        threads, NULL, -1, S2TC_SOURCES_ALL);
    if (result != 0) {
        s2texconv_progress progress;
        memset(&progress, 0, sizeof progress);
        s2texconv_get_progress(&progress);
        void_log("[texcache] iOS conversion failed; using RGBA8 fallback: %s",
            progress.message[0] ? progress.message : "unknown conversion error");
        return -1;
    }

    memset(&status, 0, sizeof status);
    if (s2texconv_scan(game_dir, &status) != 0 || status.converted_format != S2TC_FORMAT_ETC2 ||
        status.stale || s2tc_covered(status.converted_sources) != S2TC_SOURCES_ALL) {
        void_log("[texcache] converted cache failed post-write verification; using RGBA8 fallback");
        return -1;
    }
    void_log("[texcache] iOS ETC2 cache ready: %lld textures, %.1f MB",
        (long long)status.converted_textures, (double)status.converted_bytes / 1048576.0);
    return 1;
}
