#!/usr/bin/env python3
"""Patch the pinned upstream recomp_types.h for sparse WASM guest pointers."""
from pathlib import Path
import argparse

OLD_ERROR = """#if defined(_MSC_VER) || (!defined(__aarch64__) && !defined(__arm__) && \\
    !(defined(VOID_DESKTOP_TEST) && defined(__linux__) && defined(__x86_64__)))"""
NEW_ERROR = """#if defined(_MSC_VER) || (!defined(__EMSCRIPTEN__) && !defined(__aarch64__) && !defined(__arm__) && \\
    !(defined(VOID_DESKTOP_TEST) && defined(__linux__) && defined(__x86_64__)))"""
OLD_BASE = """#if defined(__aarch64__) || (defined(VOID_DESKTOP_TEST) && defined(__x86_64__))"""
NEW_BASE = """#if defined(__EMSCRIPTEN__)
#ifndef VOID_GUEST_BASE
#define VOID_GUEST_BASE 0ull
#endif
#define VOID_GUEST_SPAN 0ull
#define VOID_GUEST_SEGMENTED 0
#elif defined(__aarch64__) || (defined(VOID_DESKTOP_TEST) && defined(__x86_64__))"""
OLD_ADDR = """#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE)"""
NEW_ADDR = """#if defined(__EMSCRIPTEN__)
#include "wasm_guest_memory.h"
#define ADDR(va)     ((uintptr_t)void_guest_addr((uint32_t)(va)))
#else
#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE)
#endif"""
OLD_GPTR = """#define GPTR(va)     ((void *)ADDR(va))"""
NEW_GPTR = """#if defined(__EMSCRIPTEN__)
#define GPTR(va)     ((uint32_t)(va) ? (void *)void_guest_addr((uint32_t)(va)) : (void *)0)
#else
#define GPTR(va)     ((void *)ADDR(va))
#endif"""
OLD_GVA = """#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)VOID_GUEST_BASE))"""
NEW_GVA = """#if defined(__EMSCRIPTEN__)
#define GVA(p)       void_guest_reverse((const void *)(p))
#else
#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)VOID_GUEST_BASE))
#endif"""

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    path = Path(args.root) / "android/runtime/recomp_types.h"
    source = path.read_text(encoding="utf-8")
    anchors = (
        ("compiler guard", OLD_ERROR, NEW_ERROR),
        ("guest-window model", OLD_BASE, NEW_BASE),
        ("ADDR macro", OLD_ADDR, NEW_ADDR),
        ("GPTR macro", OLD_GPTR, NEW_GPTR),
        ("GVA macro", OLD_GVA, NEW_GVA),
    )
    if all(new in source for _, _, new in anchors):
        print("ALREADY_PATCHED: recomp_types.h")
        return
    for label, old, new in anchors:
        count = source.count(old)
        if count != 1:
            raise SystemExit(f"PATCH_REFUSED: {label}: expected one anchor, found {count}")
        source = source.replace(old, new)
    path.write_text(source, encoding="utf-8", newline="\n")
    verify = path.read_text(encoding="utf-8")
    if not all(new in verify for _, _, new in anchors):
        raise SystemExit("PATCH_VERIFY_FAILED")
    print("PATCHED: Emscripten compiler guard, guest-window model and sparse ADDR/GVA")

if __name__ == "__main__":
    main()
