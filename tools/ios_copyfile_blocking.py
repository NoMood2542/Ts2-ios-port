"""Guarded iOS patches for CopyFile host I/O.

The pinned upstream ZIP-copy path already releases the guest machine while
copying. The ordinary file path did not, and it also flushed the read cache
to disk while still owning the guest machine.
"""

COPY_WRAPPER_OLD = """static uint32_t copy_file_uncounted(const char *from, const char *to, int fail_if_exists);
static uint32_t copy_file(const char *from, const char *to, int fail_if_exists)
{
    files_flush_all();
    VSTAT_BEGIN(start);
    uint32_t r = copy_file_uncounted(from, to, fail_if_exists);
    VSTAT_END(start, VS_COPY, 0);
    return r;
}"""

COPY_WRAPPER_DIAG = """static uint32_t copy_file_uncounted(const char *from, const char *to, int fail_if_exists);
static uint32_t copy_file(const char *from, const char *to, int fail_if_exists)
{
    VSTAT_BEGIN(start);
    uint64_t flush_started = void_stat_now();
    files_flush_all();
    uint64_t flush_ns = void_stat_now() - flush_started;
    uint64_t body_started = void_stat_now();
    uint32_t r = copy_file_uncounted(from, to, fail_if_exists);
    uint64_t body_ns = void_stat_now() - body_started;
    VSTAT_END(start, VS_COPY, 0);
    /* Slow CopyFile calls need to identify whether the pre-copy dirty-handle
     * flush or the subsequent CopyFile path dominates. This is observational
     * only; file_t state and file offsets remain protected by the machine. */
    if (flush_ns >= 5000000ull || body_ns >= 20000000ull)
        void_log("[copyfile-diag] stage=wrapper flush_all=%.2fms copy_body=%.2fms result=%u",
            (double)flush_ns / 1e6, (double)body_ns / 1e6, r);
    return r;
}"""

NORMAL_CACHE_FLUSH_OLD = """    void_readcache_flush_path(a);
    void_readcache_flush_path(b);
"""

NORMAL_CACHE_FLUSH_BLOCK = """    /* Read-cache writeback touches host files and its own rc_lock only; it
     * does not access guest state, so do not stall the audio producer here. */
    void_blocking_begin();
    void_readcache_flush_path(a);
    void_readcache_flush_path(b);
    void_blocking_end();
"""

NORMAL_COPY_OLD = """    int in = open(a, O_RDONLY);
    if (in < 0) { void_set_last_error(void_errno_to_win32(errno)); goto done; }
    int out = open(b, O_WRONLY | O_CREAT | O_TRUNC, 0664);
    if (out < 0) { close(in); void_set_last_error(void_errno_to_win32(errno)); goto done; }
    char buf[1 << 16];
    ssize_t n;
    r = 1;
    while ((n = read(in, buf, sizeof buf)) > 0) if (write(out, buf, (size_t)n) != n) { r = 0; break; }
    close(in);
    close(out);
    dircache_created(b, 0);
    void_readcache_changed(b);
    VLOG("[void] CopyFile(%s -> %s) = %u", from, to, r);
"""

NORMAL_COPY_BLOCK = """    /* iOS: release the guest machine for normal host-file I/O, just as the
     * archive-copy path does. Keep all guest/cache state changes on-machine. */
    int saving = neighborhood_path(b) || (path_below(b, data_root) && neighborhood_scratch(b));
    if (saving) ++neighborhood_inflight;
    int copy_error = 0;
    int copy_started = 0;
    int in = -1, out = -1;
    void_blocking_begin();
    in = open(a, O_RDONLY);
    if (in < 0) {
        copy_error = errno;
        r = 0;
    } else {
        out = open(b, O_WRONLY | O_CREAT | O_TRUNC, 0664);
        if (out < 0) {
            copy_error = errno;
            r = 0;
        } else {
            copy_started = 1;
            char buf[1 << 16];
            ssize_t n;
            r = 1;
            while ((n = read(in, buf, sizeof buf)) > 0) {
                ssize_t written = write(out, buf, (size_t)n);
                if (written != n) {
                    copy_error = written < 0 ? errno : EIO;
                    r = 0;
                    break;
                }
            }
            if (n < 0) {
                copy_error = errno;
                r = 0;
            }
        }
    }
    if (in >= 0 && close(in) && r) {
        copy_error = errno;
        r = 0;
    }
    if (out >= 0 && close(out) && r) {
        copy_error = errno;
        r = 0;
    }
    void_blocking_end();
    if (saving) {
        --neighborhood_inflight;
        neighborhood_saved = 0;
    }
    if (!copy_started) {
        void_set_last_error(void_errno_to_win32(copy_error ? copy_error : EIO));
        goto done;
    }
    dircache_created(b, 0);
    void_readcache_changed(b);
    VLOG("[void] CopyFile(%s -> %s) = %u", from, to, r);
    if (!r) void_set_last_error(void_errno_to_win32(copy_error ? copy_error : EIO));
"""

def patch_copyfile_source(source: str) -> tuple[str, bool]:
    """Patch exactly one pinned normal-copy path; reject partial application."""
    cache_marker = "/* Read-cache writeback touches host files"
    copy_marker = "/* iOS: release the guest machine for normal host-file I/O"
    diag_marker = "[copyfile-diag] stage=wrapper"
    has_cache_patch = cache_marker in source
    has_copy_patch = copy_marker in source
    has_diag_patch = diag_marker in source
    if has_cache_patch and has_copy_patch and has_diag_patch:
        return source, False
    if has_cache_patch or has_copy_patch or has_diag_patch:
        raise ValueError("files.c: partial CopyFile patch detected")

    cache_count = source.count(NORMAL_CACHE_FLUSH_OLD)
    copy_count = source.count(NORMAL_COPY_OLD)
    wrapper_count = source.count(COPY_WRAPPER_OLD)
    if cache_count != 1 or copy_count != 1 or wrapper_count != 1:
        raise ValueError(
            "files.c: expected one pinned normal CopyFile cache-flush block, "
            f"one file-copy block, and one wrapper; found cache={cache_count}, "
            f"copy={copy_count}, wrapper={wrapper_count}"
        )

    source = source.replace(NORMAL_CACHE_FLUSH_OLD, NORMAL_CACHE_FLUSH_BLOCK, 1)
    source = source.replace(NORMAL_COPY_OLD, NORMAL_COPY_BLOCK, 1)
    source = source.replace(COPY_WRAPPER_OLD, COPY_WRAPPER_DIAG, 1)
    return source, True
