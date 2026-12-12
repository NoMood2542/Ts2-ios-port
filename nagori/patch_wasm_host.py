#!/usr/bin/env python3
"""Apply narrow Emscripten host shims to the pinned upstream checkout."""
from pathlib import Path
import argparse

SHIM_OLD = """        if (syscall(SYS_getrandom, chunk, (size_t)n, 0u) != (long)n)   /* the libc wrapper is API 28 */ for (uint32_t i = 0; i < n; ++i) chunk[i] = (uint8_t)rand();"""
SHIM_NEW = """#if defined(__EMSCRIPTEN__)
        if (getrandom(chunk, (size_t)n, 0u) != (ssize_t)n)
#else
        if (syscall(SYS_getrandom, chunk, (size_t)n, 0u) != (long)n)
#endif
            for (uint32_t i = 0; i < n; ++i) chunk[i] = (uint8_t)rand();"""

ZIP_OLD = """    int fd = (int)syscall(__NR_memfd_create, "sims2-zip-view", MFD_CLOEXEC);"""
ZIP_NEW = """#if defined(__EMSCRIPTEN__)
    char temp_path[] = "/tmp/sims2-zip-view-XXXXXX";
    int fd = mkstemp(temp_path);
    if (fd >= 0) unlink(temp_path);
#else
    int fd = (int)syscall(__NR_memfd_create, "sims2-zip-view", MFD_CLOEXEC);
#endif"""

THREAD_START = "#define HOLD_SAMPLE_SIGNAL (SIGRTMIN + 8)"
THREAD_END = "static int park_ticket(uint64_t ticket)"
THREAD_STUB = """#else
/* Browser workers do not expose a POSIX signal context for sampling. */
static _Atomic int holder_host_tid;
static void holder_stack_publish(void) { }
static void hold_sample_request(void) { }
static void hold_sample_text(char *out, size_t size) { if (size) out[0] = 0; }
#endif

"""

def patch_one(path: Path, old: str, new: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source:
        print(f"ALREADY_PATCHED: {label}")
        return
    if source.count(old) != 1:
        raise SystemExit(f"PATCH_REFUSED: {label}: expected one anchor, found {source.count(old)}")
    path.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
    print(f"PATCHED: {label}")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = Path(args.root)
    patch_one(root / "android/host/sims2_shims.c", SHIM_OLD, SHIM_NEW, "Emscripten getrandom")
    zip_file = root / "android/host/zip_files.c"
    ztext = zip_file.read_text(encoding="utf-8")
    if "#include <stdlib.h>" not in ztext:
        ztext = ztext.replace("#include <string.h>", "#include <string.h>\n#include <stdlib.h>", 1)
        zip_file.write_text(ztext, encoding="utf-8", newline="\n")
    patch_one(zip_file, ZIP_OLD, ZIP_NEW, "Emscripten temporary-file ZIP backing")
    # The native signal handler uses sigaltstack/sigaction to recover guest faults.
    # WebAssembly cannot expose the required POSIX guest context; retain the API as a no-op.
    core = root / "android/host/core.c"
    csource = core.read_text(encoding="utf-8")
    core_signature = "void void_install_fault_handlers(void)"
    if "#ifndef __EMSCRIPTEN__\\n" + core_signature in csource:
        print("ALREADY_PATCHED: Emscripten guest-fault handler")
    else:
        if csource.count(core_signature) != 1:
            raise SystemExit("PATCH_REFUSED: core fault-handler signature changed")
        core_start = csource.find(core_signature)
        core_end = csource.find("\\n}\\n\\n/* ---------------------------------------------------------------- CPUID */", core_start)
        if core_end < 0:
            raise SystemExit("PATCH_REFUSED: core fault-handler end anchor changed")
        core_end += 2
        native_function = csource[core_start:core_end]
        wrapped = "#ifndef __EMSCRIPTEN__\\n" + native_function + "\\n#else\\nvoid void_install_fault_handlers(void) { }\\n#endif"
        core.write_text(csource[:core_start] + wrapped + csource[core_end:], encoding="utf-8", newline="\\n")
        print("PATCHED: no-op guest-fault handler for Emscripten")

    threads = root / "android/host/threads.c"
    source = threads.read_text(encoding="utf-8")
    if "Browser workers do not expose a POSIX signal context" in source:
        print("ALREADY_PATCHED: Emscripten thread sampler")
    else:
        start = source.find(THREAD_START)
        end = source.find(THREAD_END, start)
        if start < 0 or end < 0 or source.find(THREAD_START, start + 1) >= 0:
            raise SystemExit("PATCH_REFUSED: thread sampler block anchors changed")
        block = source[start:end]
        replacement = "#ifndef __EMSCRIPTEN__\\n" + block + THREAD_STUB
        threads.write_text(source[:start] + replacement + source[end:], encoding="utf-8", newline="\\n")
        print("PATCHED: disable unsupported signal-context stack sampling in Emscripten workers")

if __name__ == "__main__":
    main()
