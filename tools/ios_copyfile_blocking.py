"""Guarded iOS patch for normal-file CopyFile host I/O.

The pinned upstream ZIP-copy path already releases the guest machine while
copying. The ordinary file-to-file path did not, so a slow app-container I/O
could block the guest audio producer and every other guest thread.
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
    """Patch exactly one pinned normal-copy block; return (source, changed)."""
    marker = "/* iOS: release the guest machine for normal host-file I/O"
    if marker in source:
        return source, False
    count = source.count(NORMAL_COPY_OLD)
    if count != 1:
        raise ValueError(
            "files.c: expected exactly one pinned normal CopyFile I/O block; "
            f"found {count}"
        )
    return source.replace(NORMAL_COPY_OLD, NORMAL_COPY_BLOCK, 1), True
