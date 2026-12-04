#!/usr/bin/env python3
"""Regression tests for iOS CopyFile guest-lock release."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from ios_copyfile_blocking import (
    COPY_WRAPPER_DIAG,
    COPY_WRAPPER_OLD,
    NORMAL_CACHE_FLUSH_BLOCK,
    NORMAL_CACHE_FLUSH_OLD,
    NORMAL_COPY_BLOCK,
    NORMAL_COPY_OLD,
    patch_copyfile_source,
)


HARNESS = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int guest_owned = 1;
static int in_copy_io;
static int blocking_begins, blocking_ends;
static int cache_flush_calls;
static int neighborhood_inflight;
static int neighborhood_saved = 1;
static int cache_created, cache_changed;
static unsigned last_error;
static const char data_root[] = "/tmp";

static void void_blocking_begin(void) {
    assert(guest_owned);
    guest_owned = 0;
    in_copy_io = 1;
    ++blocking_begins;
}
static void void_blocking_end(void) {
    assert(!guest_owned && in_copy_io);
    in_copy_io = 0;
    guest_owned = 1;
    ++blocking_ends;
}
static int checked_open(const char *path, int flags, ...) {
    assert(!guest_owned && in_copy_io);
    if (flags & O_CREAT) {
        va_list ap;
        va_start(ap, flags);
        int mode = va_arg(ap, int);
        va_end(ap);
        return open(path, flags, mode);
    }
    return open(path, flags);
}
static ssize_t checked_read(int fd, void *buffer, size_t size) {
    assert(!guest_owned && in_copy_io);
    return read(fd, buffer, size);
}
static ssize_t checked_write(int fd, const void *buffer, size_t size) {
    assert(!guest_owned && in_copy_io);
    return write(fd, buffer, size);
}
static int checked_close(int fd) {
    assert(!guest_owned && in_copy_io);
    return close(fd);
}
#define open checked_open
#define read checked_read
#define write checked_write
#define close checked_close

static void void_readcache_flush_path(const char *path) {
    assert(!guest_owned && in_copy_io);
    (void)path;
    ++cache_flush_calls;
}
static int neighborhood_path(const char *path) {
    return strstr(path, "Neighborhood") != NULL;
}
static int path_below(const char *path, const char *root) {
    (void)path; (void)root;
    return 0;
}
static int neighborhood_scratch(const char *path) {
    (void)path;
    return 0;
}
static void void_set_last_error(unsigned error) {
    assert(guest_owned);
    last_error = error;
}
static unsigned void_errno_to_win32(int error) { return (unsigned)error; }
static void dircache_created(const char *path, int directory) {
    assert(guest_owned && !in_copy_io);
    (void)path; (void)directory;
    ++cache_created;
}
static void void_readcache_changed(const char *path) {
    assert(guest_owned && !in_copy_io);
    (void)path;
    ++cache_changed;
}
#define VLOG(...) do { (void)from; (void)to; } while (0)

static uint32_t copy_normal_file(const char *a, const char *b) {
    uint32_t r = 0;
    const char *from = a, *to = b;
""" + NORMAL_CACHE_FLUSH_BLOCK + NORMAL_COPY_BLOCK + r"""
done:
    assert(guest_owned && !in_copy_io);
    return r;
}

int main(void) {
    char root[] = "/tmp/sims2-copyfile-XXXXXX";
    assert(mkdtemp(root));
    char input[512], output[512], missing[512];
    snprintf(input, sizeof input, "%s/source.bin", root);
    snprintf(output, sizeof output, "%s/Neighborhood.package", root);
    snprintf(missing, sizeof missing, "%s/missing.bin", root);

    FILE *file = fopen(input, "wb");
    assert(file);
    assert(fwrite("copyfile-unlocked", 1, 17, file) == 17);
    assert(!fclose(file));

    assert(copy_normal_file(input, output) == 1);
    assert(guest_owned && blocking_begins == 2 && blocking_ends == 2);
    assert(cache_flush_calls == 2);
    assert(neighborhood_inflight == 0 && neighborhood_saved == 0);
    assert(cache_created == 1 && cache_changed == 1);

    FILE *copied = fopen(output, "rb");
    assert(copied);
    char bytes[32] = {0};
    assert(fread(bytes, 1, sizeof bytes, copied) == 17);
    assert(!fclose(copied));
    assert(!memcmp(bytes, "copyfile-unlocked", 17));

    last_error = 0;
    int created_before = cache_created, changed_before = cache_changed;
    assert(copy_normal_file(missing, output) == 0);
    assert(guest_owned && blocking_begins == 4 && blocking_ends == 4);
    assert(cache_flush_calls == 4);
    assert(neighborhood_inflight == 0);
    assert(last_error == ENOENT);
    assert(cache_created == created_before && cache_changed == changed_before);

    assert(!unlink(input));
    assert(!unlink(output));
    assert(!rmdir(root));
    puts("PASS: CopyFile cache flush and normal host I/O run outside guest lock; guest state updates after reacquire");
    return 0;
}
"""


def check_transform() -> None:
    fixture = (
        "static uint32_t copy_file_uncounted(const char *from, const char *to, int fail_if_exists) {\n"
        + NORMAL_CACHE_FLUSH_OLD
        + NORMAL_COPY_OLD
        + "done:;\n}\n"
        + COPY_WRAPPER_OLD
        + "\n"
    )
    patched, changed = patch_copyfile_source(fixture)
    assert changed, "fixture was not patched"
    # The cache-flush calls must remain, but only inside their unlocked region.
    assert patched.count(NORMAL_CACHE_FLUSH_OLD) == 1, "cache flush calls should appear exactly once"
    cache_marker = patched.index("/* Read-cache writeback touches host files")
    cache_begin = patched.index("void_blocking_begin();", cache_marker)
    cache_calls = patched.index(NORMAL_CACHE_FLUSH_OLD, cache_begin)
    cache_end = patched.index("void_blocking_end();", cache_calls)
    assert cache_marker < cache_begin < cache_calls < cache_end
    assert NORMAL_COPY_OLD not in patched, "old lock-holding copy block remains"
    assert COPY_WRAPPER_OLD not in patched, "untimed CopyFile wrapper remains"
    assert COPY_WRAPPER_DIAG in patched, "slow CopyFile stage diagnostic is missing"
    assert patched.count("[copyfile-diag] stage=wrapper") == 1
    assert patched.count("void_blocking_begin();") == 2
    assert patched.count("void_blocking_end();") == 2
    assert patched.index("void_readcache_flush_path(a);") < patched.index("in = open(a, O_RDONLY);")
    assert patched.rindex("void_blocking_end();") < patched.index("dircache_created(b, 0);")
    assert "if (saving) ++neighborhood_inflight;" in patched
    again, changed_again = patch_copyfile_source(patched)
    assert not changed_again and again == patched, "patch is not idempotent"


def check_pinned_upstream(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    patched, changed = patch_copyfile_source(source)
    assert changed, "pinned upstream source did not receive the CopyFile patch"
    assert patched.count("void_blocking_begin();") == source.count("void_blocking_begin();") + 2
    assert "normal host-file I/O" in patched
    assert "Read-cache writeback touches host files" in patched
    assert COPY_WRAPPER_DIAG in patched
    assert COPY_WRAPPER_OLD not in patched
    print(f"PASS: pinned upstream files.c patch anchors ({path})")


def check_c_harness() -> None:
    compiler = shutil.which("clang") or shutil.which("cc")
    if not compiler:
        raise SystemExit("clang or cc is required for the CopyFile concurrency regression")
    with tempfile.TemporaryDirectory(prefix="s2-copyfile-test-") as temp:
        source = Path(temp) / "test_copyfile.c"
        binary = Path(temp) / "test_copyfile"
        source.write_text(HARNESS, encoding="utf-8")
        subprocess.run(
            [compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(binary)],
            check=True,
        )
        subprocess.run([str(binary)], check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream-files-c", type=Path)
    args = parser.parse_args()
    check_transform()
    if args.upstream_files_c:
        check_pinned_upstream(args.upstream_files_c)
    check_c_harness()


if __name__ == "__main__":
    main()
