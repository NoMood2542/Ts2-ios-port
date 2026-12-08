#!/usr/bin/env python3
"""Read-only source audit and fault-injection test for the pinned Sims 2 Save path.

The C harness includes the real upstream android/host/readcache.c. It injects
ENOSPC at pwritev and ftruncate, verifies baseline data loss, then verifies the
iOS overlay retains dirty cache data for retry while sticky failure blocks Clean. No game assets or save files are used.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def c_function(source: str, signature: str) -> str:
    search_from = 0
    start = -1
    brace = -1
    while True:
        candidate = source.find(signature, search_from)
        if candidate < 0:
            raise ValueError(f"C function definition not found: {signature}")
        cursor = candidate + len(signature)
        while cursor < len(source) and source[cursor].isspace():
            cursor += 1
        if cursor < len(source) and source[cursor] == "{":
            start, brace = candidate, cursor
            break
        search_from = candidate + len(signature)
    depth = 0
    state = "code"
    i = brace
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if state == "code":
            if ch == "/" and nxt == "*":
                state = "block_comment"
                i += 2
                continue
            if ch == "/" and nxt == "/":
                state = "line_comment"
                i += 2
                continue
            if ch == '"':
                state = "string"
            elif ch == "'":
                state = "char"
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return source[brace : i + 1]
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "code"
                i += 2
                continue
        elif state == "line_comment":
            if ch == "\n":
                state = "code"
        elif state in ("string", "char"):
            if ch == "\\":
                i += 2
                continue
            if (state == "string" and ch == '"') or (state == "char" and ch == "'"):
                state = "code"
        i += 1
    raise AssertionError(f"unterminated C function: {signature}")


def source_audit(upstream: Path) -> None:
    files = (upstream / "android/host/files.c").read_text(encoding="utf-8")
    cache = (upstream / "android/host/readcache.c").read_text(encoding="utf-8")
    threads = (upstream / "android/host/threads.c").read_text(encoding="utf-8")

    writeback = c_function(cache, "static void writeback(uint64_t key)")
    cache_flush_all = c_function(cache, "void void_readcache_flush_all(void)")
    flush_writes = c_function(files, "static int files_flush_writes(void)")
    save_result = c_function(files, "void void_files_neighborhood_save_result(int success)")
    assert "if (write_run(e->fd, iov, count, at))" in writeback
    assert "if (failed) bump(key);" in writeback
    assert "dirty_bytes -= s->hi - s->lo;" in writeback
    assert "memset(e, 0, sizeof *e);" in writeback
    assert "return;" in writeback and "return -1" not in writeback, "upstream writeback signature/behavior changed"
    assert "writeback_all();" in cache_flush_all
    assert "void_readcache_flush_all(void)" in cache
    assert "void_readcache_flush_all();" in flush_writes
    assert "return ok;" in flush_writes
    assert "cache_ok" not in flush_writes
    assert "int durable = files_flush_writes()" in save_result
    assert "readcache" not in save_result.lower()
    print("CONFIRMED: ReadCache writeback failure is not returned through files_flush_writes() to the Save gate.")

    file_destroy = c_function(files, "static void file_destroy(void_object *o)")
    close_handle = c_function(threads, "int void_handle_close(uint32_t h)")
    assert file_destroy.index("if (*link == f)") < file_destroy.index("file_flush(f);")
    assert "file_flush(f);" in file_destroy
    assert "if (file_flush(f))" not in file_destroy
    assert "void_object_release(o);" in close_handle
    assert "return 1;" in close_handle
    print("CONFIRMED: file_destroy removes the handle from live_files, ignores file_flush() failure, then destroys the object.")

    write_file = c_function(files, "WINAPI_EXPORT(K32, WriteFile, 5)")
    lazy_open = c_function(files, "static int file_open_now(file_t *f, uint32_t h)")
    save_sequence = c_function(files, "void void_files_neighborhood_save_result(int success)")
    set_end = c_function(files, "WINAPI_EXPORT(K32, SetEndOfFile, 1)")
    blocking_begin = c_function(threads, "void void_blocking_begin(void)")
    blocking_end = c_function(threads, "void void_blocking_end(void)")
    assert write_file.index("neighborhood_mutation(f->host_path, f)") < write_file.index("file_open_now(f, h)")
    assert "void_blocking_begin();" in lazy_open and "void_blocking_end();" in lazy_open
    assert "neighborhood_inflight" not in lazy_open
    assert set_end.index("neighborhood_mutation(f->host_path, f)") < set_end.index("file_open_now(f, ARG(0))")
    assert "machine_release();" in blocking_begin and "machine_acquire();" in blocking_end
    assert "neighborhood_save_sequence = neighborhood_sequence;" in save_sequence
    assert "f->neighborhood_pending > neighborhood_save_sequence" not in save_sequence
    print("CONFIRMED: Lazy-open path has an unguarded machine-release window after mutation stamping.")
    print("UNVERIFIED: Whether the game's real Save/write workload reaches this interleaving across two guest threads.")


READCACHE_HARNESS = r"""
#define _GNU_SOURCE
#define RC_SLOTS 8u
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/uio.h>
#include <sys/stat.h>
#include <unistd.h>

static unsigned injected_pwritev_calls;
static unsigned injected_ftruncate_calls;
int __real_ftruncate(int fd, off_t length);
ssize_t __real_pwritev(int fd, const struct iovec *iov, int iovcnt, off_t offset);
int __wrap_ftruncate(int fd, off_t length)
{
    ++injected_ftruncate_calls;
    if (injected_ftruncate_calls == 1) { errno = ENOSPC; return -1; }
    return __real_ftruncate(fd, length);
}
ssize_t __wrap_pwritev(int fd, const struct iovec *iov, int iovcnt, off_t offset)
{
    ++injected_pwritev_calls;
    if (injected_pwritev_calls <= 2) { errno = ENOSPC; return -1; }
    return __real_pwritev(fd, iov, iovcnt, offset);
}

#include "@READCACHE_C@"

const char *void_data_dir(void) { return "/tmp"; }
uint64_t void_stat_now(void) { static uint64_t tick; return ++tick; }
void void_stat_add(int kind, uint64_t ns, uint64_t bytes)
{
    (void)kind; (void)ns; (void)bytes;
}
void dircache_changed(const char *path) { (void)path; }
void void_blocking_begin(void) {}
void void_blocking_end(void) {}
void void_log(const char *format, ...)
{
    (void)format;
}

int main(void)
{
    char path[] = "/tmp/s2-readcache-enospc-XXXXXX";
    int fd = mkstemp(path);
    assert(fd >= 0);
    const uint64_t key = 0x5A2A1234u;
    unsigned char original[RC_BLOCK * 2];
    unsigned char replacement[32];
    unsigned char observed[32];
    memset(original, 'A', sizeof original);
    memset(replacement, 'B', sizeof replacement);
    assert(write(fd, original, sizeof original) == (ssize_t)sizeof original);

    rc_state = 1;
    flusher_started = 1; /* Keep this isolated test deterministic. */
    assert(void_readcache_pwrite(fd, key, path, replacement, sizeof replacement, 123) == (ssize_t)sizeof replacement);
    assert(dirty_bytes == sizeof replacement);
    assert(file_entry(key) != NULL);

    /* Inject ENOSPC into the real production write_run()->pwritev() call. */
#ifdef EXPECT_STICKY_WRITEBACK_ERROR
    assert(void_readcache_flush_all() == 0);
    assert(dirty_bytes == sizeof replacement);
    assert(file_entry(key) != NULL);
    assert(void_readcache_pread(fd, key, observed, sizeof observed, 123) == (ssize_t)sizeof observed);
    assert(memcmp(observed, replacement, sizeof observed) == 0);
    /* Force CLOCK eviction to select the dirty slot; its retry also fails. */
    clock_hand = 0;
    for (uint32_t i = 0; i < RC_SLOTS; ++i) slots[i].referenced = 1;
    slots[0].referenced = 0;
    unsigned char second_write[16];
    memset(second_write, 'D', sizeof second_write);
    errno = 0;
    assert(void_readcache_pwrite(fd, key, path, second_write, sizeof second_write, RC_BLOCK + 10) == -1);
    assert(errno == ENOMEM);
    assert(injected_pwritev_calls == 2);
    assert(dirty_bytes == sizeof replacement && file_entry(key) != NULL);
    /* Third attempt succeeds physically, but the session remains fail-closed. */
    assert(void_readcache_flush_all() == 0);
    assert(injected_pwritev_calls == 3);
    assert(dirty_bytes == 0 && file_entry(key) == NULL);
    assert(pread(fd, observed, sizeof observed, 123) == (ssize_t)sizeof observed);
    assert(memcmp(observed, replacement, sizeof observed) == 0);
    printf("PASS: patched ReadCache retained dirty bytes after ENOSPC, blocked dirty-slot eviction, retried successfully, and kept the session error sticky.\n");
#else
    void_readcache_flush_all();
    assert(injected_pwritev_calls == 1);
    assert(dirty_bytes == 0);
    assert(file_entry(key) == NULL);
    assert(pread(fd, observed, sizeof observed, 123) == (ssize_t)sizeof observed);
    assert(memcmp(observed, original + 123, sizeof observed) == 0);
    assert(memcmp(observed, replacement, sizeof observed) != 0);
    printf("REPRODUCED: baseline ReadCache discarded %zu dirty bytes after ENOSPC; disk retained old bytes; flush API returned no status.\n",
           sizeof replacement);
#endif
    close(fd);
    unlink(path);

#ifdef EXPECT_STICKY_WRITEBACK_ERROR
    writeback_failed = 0; /* isolate the second injected failure type */
#endif
    char size_path[] = "/tmp/s2-readcache-ftruncate-XXXXXX";
    int size_fd = mkstemp(size_path);
    assert(size_fd >= 0);
    unsigned char initial[64];
    memset(initial, 'C', sizeof initial);
    assert(write(size_fd, initial, sizeof initial) == (ssize_t)sizeof initial);
    const uint64_t size_key = 0x5A2A5678u;
    injected_ftruncate_calls = 0;
    assert(void_readcache_set_end(size_fd, size_key, size_path, 128) == 0);
    assert(file_entry(size_key) != NULL);
#ifdef EXPECT_STICKY_WRITEBACK_ERROR
    assert(void_readcache_flush_all() == 0);
    assert(file_entry(size_key) != NULL);
#else
    void_readcache_flush_all();
#endif
    assert(injected_ftruncate_calls == 1);
    struct stat st;
    assert(!fstat(size_fd, &st));
#ifdef EXPECT_STICKY_WRITEBACK_ERROR
    assert(st.st_size == 64 && file_entry(size_key) != NULL);
    assert(void_readcache_flush_all() == 0); /* retry ftruncate; still sticky */
    assert(injected_ftruncate_calls == 2);
    assert(!fstat(size_fd, &st) && st.st_size == 128);
    assert(file_entry(size_key) == NULL && writeback_failed == 1);
    printf("PASS: patched ReadCache retained size-commit state after ENOSPC, retried ftruncate, and kept the session error sticky.\\n");
#else
    assert(st.st_size == 64 && file_entry(size_key) == NULL);
#endif
    close(size_fd);
    unlink(size_path);
    return 0;
}
"""


def run_readcache_fault_injection(upstream: Path, readcache_source: Path | None = None, expect_sticky_error: bool = False) -> None:
    compiler = shutil.which("clang") or shutil.which("cc")
    if not compiler:
        raise SystemExit("clang or cc is required")
    readcache = (readcache_source or (upstream / "android/host/readcache.c")).resolve()
    harness = READCACHE_HARNESS.replace("@READCACHE_C@", readcache.as_posix())
    include_dirs = [
        "android/host",
        "android/runtime",
        "android/render",
        "android/texconv",
        "reference/mojoshader",
        "reference/dlmalloc",
    ]
    with tempfile.TemporaryDirectory(prefix="s2-save-fault-") as temp:
        temp_path = Path(temp)
        source = temp_path / "readcache_enospc.c"
        binary = temp_path / "readcache_enospc"
        source.write_text(harness, encoding="utf-8")
        command = [
            compiler,
            "-DVOID_DESKTOP_TEST",
            *(["-DEXPECT_STICKY_WRITEBACK_ERROR"] if expect_sticky_error else []),
            "-std=gnu11",
            "-O1",
            "-Wall",
            "-Wextra",
            "-ffunction-sections",
            "-fdata-sections",
            "-pthread",
            *[f"-I{upstream / item}" for item in include_dirs],
            str(source),
            "-Wl,--gc-sections",
            "-Wl,--wrap=pwritev",
            "-Wl,--wrap=ftruncate",
            "-o",
            str(binary),
        ]
        subprocess.run(command, check=True)
        subprocess.run([str(binary)], check=True)




def prepare_patched_checkout(upstream: Path, temp_root: Path) -> Path:
    """Create a disposable overlay workspace; the pinned upstream checkout stays untouched."""
    import ios_patch_save_durability

    workspace = temp_root / "patched-upstream"
    shutil.copytree(upstream, workspace, ignore=shutil.ignore_patterns(".git", ".DS_Store"))
    repo_root = Path(__file__).resolve().parents[1]
    ios_upstream_patcher = repo_root / "tools/ios_patch_upstream.py"
    subprocess.run(
        [sys.executable, str(ios_upstream_patcher), str(workspace)],
        cwd=temp_root,
        check=True,
    )

    changed = ios_patch_save_durability.patch(workspace)
    assert changed, "Save durability overlay did not apply"
    assert not ios_patch_save_durability.patch(workspace), "Save durability overlay is not idempotent"
    print("PASS: full iOS upstream overlay + Save durability overlay apply once and are idempotent")
    return workspace


def patched_source_audit(workspace: Path) -> None:
    files = (workspace / "android/host/files.c").read_text(encoding="utf-8")
    cache = (workspace / "android/host/readcache.c").read_text(encoding="utf-8")
    header = (workspace / "android/host/readcache.h").read_text(encoding="utf-8")

    assert "int void_readcache_flush_all(void);" in header
    assert "static int writeback_failed;" in cache
    assert "writeback_failed = 1;" in cache
    writeback = c_function(cache, "static void writeback(uint64_t key)")
    assert "if (failed)" in writeback and "writeback_failed = 1;" in writeback and "return;" in writeback
    assert "if (failed) bump(key);" not in writeback
    take_slot = c_function(cache, "static int take_slot(void)")
    assert "if (slots[s].key && slots[s].lo < slots[s].hi) return -1;" in take_slot
    flush_all = c_function(cache, "int void_readcache_flush_all(void)")
    assert "return !writeback_failed;" in flush_all
    assert "int ok = !writeback_failed;" in flush_all and "return ok;" in flush_all

    flush_writes = c_function(files, "static int files_flush_writes(void)")
    assert "int cache_ok = void_readcache_flush_all();" in flush_writes
    assert "return ok && cache_ok;" in flush_writes

    lazy_open = c_function(files, "static int file_open_now(file_t *f, uint32_t h)")
    assert lazy_open.count("int neighborhood_open = f->host_path &&") == 2
    assert lazy_open.count("if (neighborhood_open) ++neighborhood_inflight;") == 2
    assert lazy_open.count("if (neighborhood_open) --neighborhood_inflight;") == 2
    for begin in [i for i in range(len(lazy_open)) if lazy_open.startswith("if (neighborhood_open) ++neighborhood_inflight;", i)]:
        end = lazy_open.index("if (neighborhood_open) --neighborhood_inflight;", begin)
        assert lazy_open.index("void_blocking_begin();", begin) < lazy_open.index("void_blocking_end();", begin) < end

    flush_file_buffers = c_function(files, "WINAPI_EXPORT(K32, FlushFileBuffers, 1)")
    set_end = c_function(files, "WINAPI_EXPORT(K32, SetEndOfFile, 1)")
    assert "if (saving) ++neighborhood_inflight;" in flush_file_buffers
    assert "if (saving) --neighborhood_inflight;" in flush_file_buffers
    assert "if (error) { void_set_last_error(void_errno_to_win32(error)); return 0; }" in flush_file_buffers
    assert "if (saving) ++neighborhood_inflight;" in set_end
    assert "if (saving) --neighborhood_inflight;" in set_end
    write_file = c_function(files, "WINAPI_EXPORT(K32, WriteFile, 5)")
    assert write_file.count("neighborhood_mutation(f->host_path, f)") == 2
    assert "if (size && !neighborhood_mutation(f->host_path, f)) return 0;" in write_file
    assert set_end.count("neighborhood_mutation(f->host_path, f)") == 2

    pause = c_function(files, "void void_files_flush_for_pause(void)")
    assert "int flush_ok = files_flush_writes();" in pause
    assert "if (!flush_ok)" in pause and "neighborhood_saved = 0;" in pause
    destroy = c_function(files, "static void file_destroy(void_object *o)")
    assert "int close_flush_error = file_flush(f);" in destroy
    assert "file-close buffered write failure" in destroy
    assert "++neighborhood_sequence;" in destroy

    assert "int cache_saving = neighborhood_path(a) || neighborhood_path(b) ||" in files
    assert "if (cache_saving) ++neighborhood_inflight;" in files
    assert "if (cache_saving) --neighborhood_inflight;" in files
    assert "S2_SAVE_DURABILITY_PATCH_V1" in files and "S2_SAVE_DURABILITY_PATCH_V1" in cache
    render_core = (workspace / "android/render/s2r_core.c").read_text(encoding="utf-8")
    assert "int void_readcache_flush_all(void);" in render_core
    assert "void void_readcache_flush_all(void);" not in render_core
    background = c_function(files, "int void_neighborhood_background(void)")
    for counter in ("nhood_live_total", "pend_seq", "pend_wlen", "pend_wlen_bytes", "pend_werr", "first_werr"):
        assert counter in background, f"missing pending breakdown counter: {counter}"
    assert "if (seq_pending || len_pending || err_pending)" in background
    print("PASS: patched Save/Pause gates, lazy-open, flush/truncate, close error, CopyFile barriers, renderer declaration and pending diagnostics")


def run_files_flush_writes_probe(workspace: Path) -> None:
    compiler = shutil.which("clang") or shutil.which("cc")
    if not compiler:
        raise SystemExit("clang or cc is required")
    files = (workspace / "android/host/files.c").read_text(encoding="utf-8")
    body = c_function(files, "static int files_flush_writes(void)")
    fixture = r'''
#include <assert.h>
static int wbuf_result = 1;
static int cache_result = 1;
static int files_flush_all(void) { return wbuf_result; }
static int void_readcache_flush_all(void) { return cache_result; }
static int files_flush_writes(void)
BODY
int main(void) {
    wbuf_result = 1; cache_result = 0; assert(files_flush_writes() == 0);
    wbuf_result = 0; cache_result = 1; assert(files_flush_writes() == 0);
    wbuf_result = 1; cache_result = 1; assert(files_flush_writes() == 1);
    return 0;
}
'''.replace("BODY", body)
    with tempfile.TemporaryDirectory(prefix="s2-flush-gate-") as temp:
        source = Path(temp) / "flush_gate.c"
        binary = Path(temp) / "flush_gate"
        source.write_text(fixture, encoding="utf-8")
        subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(binary)], check=True)
        subprocess.run([str(binary)], check=True)
    print("PASS: production files_flush_writes() fails closed on either WBUF or ReadCache flush failure")



def verify_build_pipeline(repo_root: Path) -> None:
    script = repo_root / "tools/codemagic_full_engine_build.sh"
    content = script.read_text(encoding="utf-8")
    assert "tools/ios_patch_save_durability.py" in content
    assert "python tools/ios_patch_save_durability.py upstream" in content
    subprocess.run(["bash", "-n", str(script)], check=True)
    subprocess.run(
        [sys.executable, "-m", "py_compile",
         str(repo_root / "tools/ios_patch_save_durability.py"),
         str(repo_root / "tools/test_ios_neighborhood_save_audit.py")],
        check=True,
    )
    print("PASS: GitHub Actions iOS build script invokes the durability overlay and passes shell/Python syntax checks")




def run_patched_host_syntax_probe(workspace: Path) -> None:
    compiler = shutil.which("clang") or shutil.which("cc")
    if not compiler:
        raise SystemExit("clang or cc is required")
    include_dirs = [
        "android/host",
        "android/runtime",
        "android/launcher/native",
        "android/render",
        "android/texconv",
        "reference/mojoshader",
        "reference/dlmalloc",
        "reference/etcpak",
        "reference/astcenc/Source",
        "reference/xz-embedded",
    ]
    flags = [
        compiler,
        "-DVOID_DESKTOP_TEST",
        "-DVOID_IOS_APP=1",
        "-std=gnu11",
        "-O1",
        "-Wno-unused-parameter",
        "-Wno-unused-function",
        *[f"-I{workspace / item}" for item in include_dirs],
        "-fsyntax-only",
    ]
    for relative in ("android/host/files.c", "android/host/readcache.c"):
        subprocess.run([*flags, str(workspace / relative)], check=True)
    print("PASS: patched iOS files.c and readcache.c pass native C syntax/type checking")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream-root", required=True, type=Path)
    parser.add_argument("--expected-sha", default="7721ffd150492ee2b8126e9c7ff0e85763afaf42")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.upstream_root.resolve()
    import subprocess as sp

    actual_sha = sp.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if actual_sha != args.expected_sha:
        raise SystemExit(f"wrong upstream revision: expected {args.expected_sha}, got {actual_sha}")
    verify_build_pipeline(args.repo_root.resolve())
    source_audit(root)
    run_readcache_fault_injection(root)
    with tempfile.TemporaryDirectory(prefix="s2-save-overlay-") as temp:
        workspace = prepare_patched_checkout(root, Path(temp))
        patched_source_audit(workspace)
        run_readcache_fault_injection(workspace, workspace / "android/host/readcache.c", expect_sticky_error=True)
        run_files_flush_writes_probe(workspace)
        run_patched_host_syntax_probe(workspace)
    print(f"PASS: pinned baseline, patched regression suite, ENOSPC fault injection and host syntax checks at upstream {actual_sha}")


if __name__ == "__main__":
    main()
