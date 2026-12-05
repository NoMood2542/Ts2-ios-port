#!/usr/bin/env python3
"""Static regression gate for the iOS guest-memory fast path after patching."""
from pathlib import Path

memory = (Path("upstream") / "android/host/memory.c").read_text(encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit("FAIL: " + message)


require("static int vm_access_enter(void)" in memory, "reader gate is missing")
require("static void vm_access_leave(void)" in memory, "reader leave is missing")
require("static void vm_write_lock(void)" in memory, "VM writer gate is missing")
require("static void vm_write_unlock(void)" in memory, "VM writer release is missing")
require("atomic_store_explicit(&vm_access_open, 0, memory_order_seq_cst)" in memory,
        "VM writers do not close the fast-access gate")
require("while (atomic_load_explicit(&vm_access_readers, memory_order_seq_cst))" in memory,
        "VM writers do not drain in-flight guest accesses")
require("atomic_fetch_add_explicit(&vm_access_epoch, 1, memory_order_seq_cst)" in memory,
        "VM mutations do not invalidate per-thread page caches")
require("static int vm_cached_range_access(uint32_t address, uint32_t size, int write)" in memory,
        "cached page-permission validator is missing")
require("vm_access_cache[page & 63u]" in memory, "per-thread direct-mapped page cache is missing")
require("if (((end - 1) >> 12) != page) return range_access(address, size, write);" in memory,
        "cross-page accesses do not retain the exact range validator")

for function in ("void_vm_read_checked", "void_vm_write_checked",
                 "void_vm_move_checked", "void_vm_fill_checked"):
    start = memory.find("int " + function + "(")
    require(start >= 0, function + " is missing")
    end = memory.find("\n}", start)
    body = memory[start:end]
    require("vm_access_enter()" in body, function + " bypasses the reader gate")
    require("vm_access_leave()" in body, function + " does not release the reader gate")
    require("vm_cached_range_access(" in body, function + " does not use cached page validation")

writer_lock = memory[memory.index("static void vm_write_lock(void)"):memory.index("static void vm_write_unlock(void)")]
writer_unlock = memory[memory.index("static void vm_write_unlock(void)"):memory.index("static uint32_t host_page")]
require(writer_lock.index("pthread_mutex_lock(&vm_lock)") < writer_lock.index("vm_access_open, 0"),
        "VM writer mutex must serialize writers before closing the reader gate")
require(writer_unlock.index("vm_access_epoch") < writer_unlock.index("vm_access_open, 1"),
        "VM writer must invalidate caches before reopening fast accesses")

print("PASS: iOS checked guest accesses use an epoch-invalidated thread-local page cache")
print("PASS: VM writers drain fast readers before changing page state or mappings")
print("PASS: cross-page and fallback transfers retain exact range validation")
