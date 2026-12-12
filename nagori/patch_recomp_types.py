#!/usr/bin/env python3
"""Patch the pinned upstream recomp_types.h for sparse WASM guest pointers.

This is applied only inside CI's ephemeral upstream checkout. It does not
modify or redistribute upstream game code in this public repository.
"""
from pathlib import Path
import argparse

OLD = '''#if defined(__arm__) && !defined(__aarch64__)
#include "arm32_image.h"
#define ADDR(va)     s2_arm32_addr((uint32_t)(va))
#define GVA(p)       s2_arm32_gva((uintptr_t)(p))
#else
#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE)
#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)VOID_GUEST_BASE))
#endif'''
NEW = '''#if defined(__EMSCRIPTEN__)
#include "wasm_guest_memory.h"
#define ADDR(va)     ((uintptr_t)void_guest_translate((uint32_t)(va)))
#define GVA(p)       void_guest_reverse((const void *)(p))
#elif defined(__arm__) && !defined(__aarch64__)
#include "arm32_image.h"
#define ADDR(va)     s2_arm32_addr((uint32_t)(va))
#define GVA(p)       s2_arm32_gva((uintptr_t)(p))
#else
#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE)
#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)VOID_GUEST_BASE))
#endif'''

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    path = Path(args.root) / "android/runtime/recomp_types.h"
    source = path.read_text(encoding="utf-8")
    if NEW in source:
        print("ALREADY_PATCHED: recomp_types.h")
        return
    count = source.count(OLD)
    if count != 1:
        raise SystemExit(f"PATCH_REFUSED: expected one ADDR/GVA block, found {count}")
    path.write_text(source.replace(OLD, NEW), encoding="utf-8", newline="\n")
    verify = path.read_text(encoding="utf-8")
    if verify.count(NEW) != 1 or OLD in verify:
        raise SystemExit("PATCH_VERIFY_FAILED")
    print("PATCHED: Emscripten ADDR/GVA now use sparse guest translation")

if __name__ == "__main__":
    main()
