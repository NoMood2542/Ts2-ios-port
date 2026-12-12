#!/usr/bin/env python3
"""Apply narrow Emscripten host shims to the pinned upstream checkout."""
from pathlib import Path
import argparse

OLD = """        if (syscall(SYS_getrandom, chunk, (size_t)n, 0u) != (long)n)   /* the libc wrapper is API 28 */ for (uint32_t i = 0; i < n; ++i) chunk[i] = (uint8_t)rand();"""
NEW = """#if defined(__EMSCRIPTEN__)
        if (getrandom(chunk, (size_t)n, 0u) != (ssize_t)n)
#else
        if (syscall(SYS_getrandom, chunk, (size_t)n, 0u) != (long)n)
#endif
            for (uint32_t i = 0; i < n; ++i) chunk[i] = (uint8_t)rand();"""

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    path = Path(args.root) / "android/host/sims2_shims.c"
    source = path.read_text(encoding="utf-8")
    if NEW in source:
        print("ALREADY_PATCHED: sims2_shims.c")
        return
    count = source.count(OLD)
    if count != 1:
        raise SystemExit(f"PATCH_REFUSED: expected one getrandom syscall site, found {count}")
    path.write_text(source.replace(OLD, NEW), encoding="utf-8", newline="\n")
    print("PATCHED: Emscripten uses libc getrandom instead of SYS_getrandom")

if __name__ == "__main__":
    main()
