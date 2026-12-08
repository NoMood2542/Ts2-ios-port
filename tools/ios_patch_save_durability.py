#!/usr/bin/env python3
"""Fail-closed iOS overlay for neighborhood save durability and I/O barriers."""
from __future__ import annotations

import argparse
from pathlib import Path

MARKER = "S2_SAVE_DURABILITY_PATCH_V1"


def c_function(source: str, signature: str) -> str:
    search_from = 0
    while True:
        candidate = source.find(signature, search_from)
        if candidate < 0:
            raise ValueError(f"C function definition not found: {signature}")
        cursor = candidate + len(signature)
        while cursor < len(source) and source[cursor].isspace():
            cursor += 1
        if cursor < len(source) and source[cursor] == "{":
            brace = cursor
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
    raise ValueError(f"unterminated C function: {signature}")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)


def replace_in_function(source: str, signature: str, old: str, new: str, label: str) -> str:
    body = c_function(source, signature)
    if new in body:
        return source
    count = body.count(old)
    if count != 1:
        raise ValueError(f"{label}: expected one anchor in function, found {count}")
    updated = body.replace(old, new, 1)
    return source.replace(body, updated, 1)


def patch_readcache(root: Path) -> bool:
    header_path = root / "android/host/readcache.h"
    source_path = root / "android/host/readcache.c"
    header = header_path.read_text(encoding="utf-8")
    source = source_path.read_text(encoding="utf-8")
    if MARKER in source and MARKER in header:
        return False
    if MARKER in source or MARKER in header:
        raise ValueError("readcache patch is partially applied")

    header = replace_once(
        header,
        "void void_readcache_flush_all(void);",
        f"/* {MARKER}: report sticky write-back failures to callers. */\n"
        "int void_readcache_flush_all(void);",
        "readcache.h flush-all declaration",
    )
    source = replace_once(
        source,
        "static uint64_t rc_hits, rc_misses, rc_writes, rc_runs;",
        "static uint64_t rc_hits, rc_misses, rc_writes, rc_runs;\n"
        f"/* {MARKER}: keep write-back failure visible to every Save/Pause gate. */\n"
        "static int writeback_failed;             /* protected by rc_lock */",
        "readcache.c writeback status state",
    )
    source = replace_once(
        source,
        "    if (failed) bump(key);                       /* the loaded blocks no longer match the file */",
        "    if (failed) {\n"
        "        writeback_failed = 1;\n"
        "        bump(key);                       /* the loaded blocks no longer match the file */\n"
        "    }",
        "readcache.c sticky writeback error",
    )
    source = replace_once(
        source,
        "    VSTAT_END(start, VS_WRITE, bytes);\n    for (uint32_t i = 0; i < n; ++i) {",
        "    VSTAT_END(start, VS_WRITE, bytes);\n"
        "    if (failed) {\n"
        "        /* Keep dirty blocks and the duplicated descriptor for a later retry. */\n"
        "        writeback_failed = 1;\n"
        "        return;\n"
        "    }\n"
        "    for (uint32_t i = 0; i < n; ++i) {",
        "readcache.c retain dirty data after failed writeback",
    )
    source = replace_once(
        source,
        "    if (failed) bump(key);                       /* the loaded blocks no longer match the file */",
        "    /* A failed write-back returns above without discarding dirty slots. */",
        "readcache.c remove dirty-data-dropping failure path",
    )
    source = replace_once(
        source,
        "/* Write the dirty blocks of the file to its file, adjacent blocks in one call,\n"
        " * and make the file as long as SetEndOfFile left it. rc_lock held; the\n"
        " * machine need not be (it touches no guest state). A failed write is logged\n"
        " * and its blocks are dropped, like a failed lazy write on Windows. */",
        "/* Write dirty blocks to the file, adjacent blocks in one call, and make\n"
        " * the file as long as SetEndOfFile left it. rc_lock held; the machine\n"
        " * need not be (it touches no guest state). On failure, retain dirty blocks\n"
        " * and the duplicated descriptor so a later flush can retry. */",
        "readcache.c writeback failure contract comment",
    )
    source = replace_once(
        source,
        "        if (slots[s].key && slots[s].lo < slots[s].hi) writeback(slots[s].key);\n"
        "        if (slots[s].key) unindex(s);",
        "        if (slots[s].key && slots[s].lo < slots[s].hi) {\n"
        "            writeback(slots[s].key);\n"
        "            /* Do not evict dirty bytes if host write-back failed. */\n"
        "            if (slots[s].key && slots[s].lo < slots[s].hi) return -1;\n"
        "        }\n"
        "        if (slots[s].key) unindex(s);",
        "readcache.c prevent eviction after failed writeback",
    )

    source = replace_once(
        source,
        "void void_readcache_flush_all(void)\n"
        "{\n"
        "    if (rc_state != 1) return;\n"
        "    pthread_mutex_lock(&rc_lock);\n"
        "    writeback_all();\n"
        "    pthread_mutex_unlock(&rc_lock);\n"
        "}",
        "int void_readcache_flush_all(void)\n"
        "{\n"
        "    if (rc_state != 1) return !writeback_failed;\n"
        "    pthread_mutex_lock(&rc_lock);\n"
        "    writeback_all();\n"
        "    int ok = !writeback_failed;\n"
        "    pthread_mutex_unlock(&rc_lock);\n"
        "    return ok;\n"
        "}",
        "readcache.c flush-all status return",
    )
    header_path.write_text(header, encoding="utf-8", newline="\n")
    source_path.write_text(source, encoding="utf-8", newline="\n")
    return True


def patch_files(root: Path) -> bool:
    path = root / "android/host/files.c"
    source = path.read_text(encoding="utf-8")
    if MARKER in source:
        return False

    source = replace_once(
        source,
        "static int files_flush_writes(void)\n"
        "{\n"
        "    int ok = files_flush_all();\n"
        "    void_readcache_flush_all();\n"
        "    return ok;\n"
        "}",
        "static int files_flush_writes(void)\n"
        "{\n"
        "    int ok = files_flush_all();\n"
        "    int cache_ok = void_readcache_flush_all();\n"
        "    return ok && cache_ok;\n"
        "}",
        "files.c WBUF + ReadCache status aggregation",
    )

    source = replace_in_function(
        source,
        "static int file_open_now(file_t *f, uint32_t h)",
        "{\n    while (f->zip_entry) {",
        "{\n"
        "    /* Re-evaluate the handle path for each blocking attempt: another\n"
        "     * guest thread may rename the handle while the machine is released. */\n"
        "    while (f->zip_entry) {",
        "file_open_now neighborhood path classification",
    )
    lazy_body = c_function(source, "static int file_open_now(file_t *f, uint32_t h)")
    if "Re-evaluate the handle path" not in lazy_body:
        raise ValueError("file_open_now guard marker missing")
    if lazy_body.count("        void_blocking_begin();") != 2 or lazy_body.count("        void_blocking_end();") != 2:
        raise ValueError("file_open_now: expected exactly two blocking I/O regions")
    lazy_updated = lazy_body.replace(
        "        void_blocking_begin();",
        "        int neighborhood_open = f->host_path && (neighborhood_path(f->host_path) ||\n"
        "            (path_below(f->host_path, data_root) && neighborhood_scratch(f->host_path)));\n"
        "        if (neighborhood_open) ++neighborhood_inflight;\n"
        "        void_blocking_begin();",
    ).replace(
        "        void_blocking_end();",
        "        void_blocking_end();\n        if (neighborhood_open) --neighborhood_inflight;",
    )
    # Idempotency is governed by the function-level marker; the two balanced guards are inserted once.
    if lazy_body.count("if (neighborhood_open) ++neighborhood_inflight;") == 0:
        source = source.replace(lazy_body, lazy_updated, 1)


    source = replace_in_function(
        source,
        "WINAPI_EXPORT(K32, WriteFile, 5)",
        "    if (file_open_now(f, h)) { void_set_last_error(void_errno_to_win32(errno)); return 0; }",
        "    if (file_open_now(f, h)) { void_set_last_error(void_errno_to_win32(errno)); return 0; }\n"
        "    /* The handle may have been renamed while its lazy open yielded. Stamp\n"
        "     * the final path again before any payload reaches the host file/cache. */\n"
        "    if (size && !neighborhood_mutation(f->host_path, f)) return 0;",
        "WriteFile final-path mutation restamp",
    )
    source = replace_in_function(
        source,
        "WINAPI_EXPORT(K32, SetEndOfFile, 1)",
        "    if (file_open_now(f, ARG(0))) { void_set_last_error(void_errno_to_win32(errno)); return 0; }",
        "    if (file_open_now(f, ARG(0))) { void_set_last_error(void_errno_to_win32(errno)); return 0; }\n"
        "    /* Re-stamp the post-open path before changing the cached or host size. */\n"
        "    if (!neighborhood_mutation(f->host_path, f)) return 0;",
        "SetEndOfFile final-path mutation restamp",
    )

    source = replace_in_function(
        source,
        "WINAPI_EXPORT(K32, FlushFileBuffers, 1)",
        "    if (f->path_key) write_back_released(f->fd, f->path_key, -1);",
        "    if (f->path_key) {\n"
        "        int saving = f->host_path && (neighborhood_path(f->host_path) ||\n"
        "            (path_below(f->host_path, data_root) && neighborhood_scratch(f->host_path)));\n"
        "        if (saving) ++neighborhood_inflight;\n"
        "        int error = write_back_released(f->fd, f->path_key, -1);\n"
        "        if (saving) --neighborhood_inflight;\n"
        "        if (error) { void_set_last_error(void_errno_to_win32(error)); return 0; }\n"
        "    }",
        "FlushFileBuffers writeback guard and error result",
    )
    source = replace_in_function(
        source,
        "WINAPI_EXPORT(K32, SetEndOfFile, 1)",
        "    int error = write_back_released(f->fd, f->path_key, pos);",
        "    int saving = f->host_path && (neighborhood_path(f->host_path) ||\n"
        "        (path_below(f->host_path, data_root) && neighborhood_scratch(f->host_path)));\n"
        "    if (saving) ++neighborhood_inflight;\n"
        "    int error = write_back_released(f->fd, f->path_key, pos);\n"
        "    if (saving) --neighborhood_inflight;",
        "SetEndOfFile truncate guard",
    )
    source = replace_in_function(
        source,
        "void void_files_flush_for_pause(void)",
        "        files_flush_writes();\n        size_t capacity = 0;",
        "        int flush_ok = files_flush_writes();\n"
        "        if (!flush_ok) {\n"
        "            neighborhood_clean = 0;\n"
        "            neighborhood_saved = 0;\n"
        "            neighborhood_last_mutation = neighborhood_millis();\n"
        "            snprintf(neighborhood_mutation_path, sizeof neighborhood_mutation_path,\n"
        "                \"%s\", \"(pause flush I/O error; backup withheld)\");\n"
        "            void_log(\"[files] pause flush failed; neighborhood backup withheld\");\n"
        "        }\n"
        "        size_t capacity = 0;",
        "pause flush failure invalidates saved state",
    )


    source = replace_in_function(
        source,
        "int void_neighborhood_background(void)",
        "    int pending = 0, historical = 0, mapped = neighborhood_mapping_count();\n"
        "    const char *pending_path = \"\";\n"
        "    for (file_t *f = live_files; f; f = f->file_next) {\n"
        "        if (!neighborhood_path(f->host_path) || neighborhood_scratch(f->host_path)) continue;\n"
        "        if (f->neighborhood_pending > neighborhood_save_sequence || f->wlen || f->werr) {\n"
        "            ++pending;\n"
        "            pending_path = f->host_path;\n"
        "        } else if (f->neighborhood_pending) ++historical;\n"
        "    }",
        "    int pending = 0, historical = 0, mapped = neighborhood_mapping_count();\n"
        "    int nhood_live_total = 0, pend_seq = 0, pend_wlen = 0, pend_werr = 0, first_werr = 0;\n"
        "    uint64_t pend_wlen_bytes = 0;\n"
        "    const char *pending_path = \"\";\n"
        "    for (file_t *f = live_files; f; f = f->file_next) {\n"
        "        if (!neighborhood_path(f->host_path) || neighborhood_scratch(f->host_path)) continue;\n"
        "        ++nhood_live_total;\n"
        "        int seq_pending = f->neighborhood_pending > neighborhood_save_sequence;\n"
        "        int len_pending = f->wlen != 0;\n"
        "        int err_pending = f->werr != 0;\n"
        "        if (seq_pending) ++pend_seq;\n"
        "        if (len_pending) { ++pend_wlen; pend_wlen_bytes += f->wlen; }\n"
        "        if (err_pending) { ++pend_werr; if (!first_werr) first_werr = f->werr; }\n"
        "        if (seq_pending || len_pending || err_pending) {\n"
        "            ++pending;\n"
        "            pending_path = f->host_path;\n"
        "        } else if (f->neighborhood_pending) ++historical;\n"
        "    }",
        "background pending predicate diagnostic counters",
    )
    source = replace_in_function(
        source,
        "int void_neighborhood_background(void)",
        '    void_log("[files] neighborhood background: clean=%d saved=%d last_save_ms=%llu last_mutation_ms=%llu mutation=%s pending=%d pending_path=%s mappings=%d inflight=%d historical=%d save_sequence=%llu sequence=%llu",\n'
        "        complete, neighborhood_saved, (unsigned long long)neighborhood_last_save,\n"
        "        (unsigned long long)neighborhood_last_mutation, neighborhood_mutation_path,\n"
        "        pending, pending_path, mapped, neighborhood_inflight, historical,\n"
        "        (unsigned long long)neighborhood_save_sequence, (unsigned long long)neighborhood_sequence);",
        '    void_log("[files] neighborhood background: clean=%d saved=%d last_save_ms=%llu last_mutation_ms=%llu mutation=%s nhood_live_total=%d pending=%d pend_seq=%d pend_wlen=%d pend_wlen_bytes=%llu pend_werr=%d first_werr=%d pending_path=%s mappings=%d inflight=%d historical=%d save_sequence=%llu sequence=%llu",\n'
        "        complete, neighborhood_saved, (unsigned long long)neighborhood_last_save,\n"
        "        (unsigned long long)neighborhood_last_mutation, neighborhood_mutation_path,\n"
        "        nhood_live_total, pending, pend_seq, pend_wlen, (unsigned long long)pend_wlen_bytes,\n"
        "        pend_werr, first_werr, pending_path, mapped, neighborhood_inflight, historical,\n"
        "        (unsigned long long)neighborhood_save_sequence, (unsigned long long)neighborhood_sequence);",
        "background pending diagnostic log fields",
    )

    source = replace_in_function(
        source,
        "static void file_destroy(void_object *o)",
        "    file_flush(f);",
        "    int close_flush_error = file_flush(f);\n"
        "    if ((close_flush_error || f->werr) && neighborhood_path(f->host_path)) {\n"
        "        neighborhood_clean = 0;\n"
        "        neighborhood_saved = 0;\n"
        "        neighborhood_last_mutation = neighborhood_millis();\n"
        "        ++neighborhood_sequence;\n"
        "        snprintf(neighborhood_mutation_path, sizeof neighborhood_mutation_path,\n"
        "            \"%s\", \"(file-close buffered write failure)\");\n"
        "        void_log(\"[files] neighborhood close-time buffered write failed; backup withheld\");\n"
        "    }",
        "CloseHandle destructor write failure taint",
    )

    source = replace_once(
        source,
        "/* Write the buffered data at the descriptor's position: every operation",
        f"/* {MARKER}: all iOS save durability overlays are applied after upstream lifecycle hooks. */\n"
        "/* Write the buffered data at the descriptor's position: every operation",
        "files.c durability patch marker",
    )
    path.write_text(source, encoding="utf-8", newline="\n")
    return True


def patch_copyfile_cache_flush(root: Path) -> bool:
    path = root / "android/host/files.c"
    source = path.read_text(encoding="utf-8")
    old = (
        "    /* Read-cache writeback touches host files and its own rc_lock only; it\n"
        "     * does not access guest state, so do not stall the audio producer here. */\n"
        "    void_blocking_begin();\n"
        "    void_readcache_flush_path(a);\n"
        "    void_readcache_flush_path(b);\n"
        "    void_blocking_end();"
    )
    new = (
        "    /* Read-cache writeback touches host files and its own rc_lock only;\n"
        "     * protect the stamped destination while this host I/O releases the machine. */\n"
        "    int cache_saving = neighborhood_path(a) || neighborhood_path(b) ||\n"
        "        (path_below(a, data_root) && neighborhood_scratch(a)) ||\n"
        "        (path_below(b, data_root) && neighborhood_scratch(b));\n"
        "    if (cache_saving) ++neighborhood_inflight;\n"
        "    void_blocking_begin();\n"
        "    void_readcache_flush_path(a);\n"
        "    void_readcache_flush_path(b);\n"
        "    void_blocking_end();\n"
        "    if (cache_saving) --neighborhood_inflight;"
    )
    if new in source:
        return False
    count = source.count(old)
    if count != 1:
        raise ValueError(f"CopyFile cache flush: expected one generated iOS block, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8", newline="\n")
    return True



def patch_render_declaration(root: Path) -> bool:
    path = root / "android/render/s2r_core.c"
    source = path.read_text(encoding="utf-8")
    marker = f"/* {MARKER}: match the ReadCache flush status API. */"
    if marker in source:
        return False
    old = "void void_readcache_flush_all(void);"
    new = marker + "\nint void_readcache_flush_all(void);"
    count = source.count(old)
    if count != 1:
        raise ValueError(f"s2r_core.c: expected one ReadCache flush declaration, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8", newline="\n")
    return True


def patch(root: Path) -> bool:
    root = root.resolve()
    readcache_changed = patch_readcache(root)
    files_changed = patch_files(root)
    copyfile_changed = patch_copyfile_cache_flush(root)
    render_decl_changed = patch_render_declaration(root)
    return readcache_changed or files_changed or copyfile_changed or render_decl_changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("upstream_root", nargs="?", default="upstream", type=Path)
    args = parser.parse_args()
    changed = patch(args.upstream_root)
    print(("PATCHED" if changed else "ALREADY PATCHED") + ": sticky ReadCache errors, matching renderer declaration, save-gate propagation and I/O barriers")


if __name__ == "__main__":
    main()
