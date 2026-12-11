# -*- coding: utf-8 -*-
"""Gate 3A R10 acceptance — real execution of guest_memory_r10.wat via wasmtime.

Covers all 10 test categories listed in execute_full.py (R6), which were
NOT IMPLEMENTED there. Read-only against all pre-existing gate3a files;
writes only r10 artifacts.
"""
import hashlib
import io
import json
import os
import sys

import wasmtime


HERE = r"C:\ts2-nagori-wasm-probe\gate3a"
WAT = os.path.join(HERE, "guest_memory_r10.wat")
WASM = os.path.join(HERE, "guest_memory_r10.wasm")

results = []


def check(name, ok, detail=""):
    results.append({"test": name, "pass": bool(ok), "detail": detail})
    print(("PASS" if ok else "FAIL"), name, ("— " + detail if detail else ""))


def expect_trap(name, fn):
    try:
        fn()
        check(name, False, "expected trap, got success")
    except wasmtime.Trap as trap:
        check(name, True, "trapped: " + str(trap).split("\n")[0][:100])


wat = io.open(WAT, encoding="utf-8").read()
wasm = wasmtime.wat2wasm(wat)
with open(WASM, "wb") as stream:
    stream.write(wasm)
print("wasm bytes:", len(wasm), "sha256:", hashlib.sha256(wasm).hexdigest())

engine = wasmtime.Engine()
module = wasmtime.Module(engine, wasm)
store = wasmtime.Store(engine)
instance = wasmtime.Instance(store, module, [])
x = instance.exports(store)
print("exports:", sorted(key for key in x))

# ---- 1. smoke compatibility (r7_1_smoke.py contract) ----
check("smoke.initial_pages_0", x["pages"](store) == 0)
expect_trap("smoke.read_before_growth_traps", lambda: x["read0"](store))
check("smoke.grow_returns_prev_0", x["grow_one"](store) == 0)
check("smoke.pages_after_grow_1", x["pages"](store) == 1)
x["write0"](store, 12345)
check("smoke.write_read_12345", x["read0"](store) == 12345)
mem = x["memory"]
check("smoke.memory_bytes_65536", mem.data_len(store) == 65536)

# ---- 2. allocation / release ----
r0 = x["alloc_guest_memory"](store, 4096)
check("alloc.first_index_0", r0 == 0, "got %s" % r0)
check("alloc.region_size_4096", x["region_size"](store, 0) == 4096)
check("alloc.region_state_1", x["region_state"](store, 0) == 1)
check("alloc.page_committed_rw", x["page_flag"](store, 0) == 2)
r1 = x["alloc_guest_memory"](store, 1048576)
check("alloc.second_index_1", r1 == 1, "got %s" % r1)
check(
    "alloc.full_region_256_pages",
    x["page_flag"](store, (1 << 20) + 255 * 4096) == 2,
)
check("alloc.zero_size_rejected", x["alloc_guest_memory"](store, 0) == -1)
check("alloc.oversize_rejected", x["alloc_guest_memory"](store, 1048577) == -1)
check("free.ok_0", x["free_guest_memory"](store, 0) == 0)
check("free.double_free_rejected", x["free_guest_memory"](store, 0) == -1)
check("free.invalid_index_rejected", x["free_guest_memory"](store, 4096) == -1)
check("free.decommitted_page", x["page_flag"](store, 0) == 0)
r0b = x["alloc_guest_memory"](store, 8192)
check("alloc.reuses_freed_region", r0b == 0, "got %s" % r0b)

# ---- 3. valid + unaligned + cross-page read/write ----
x["write_guest_memory"](store, 0, 0xCAFE)
check("rw.valid_write_read", x["read_guest_memory"](store, 0) == 0xCAFE)
x["write_guest_memory"](store, 1, 0xBEEF)
check("rw.unaligned_write_read", x["read_guest_memory"](store, 1) == 0xBEEF)

# 4-byte access at 4094 spans pages 0 and 1 (both committed: 8192 B alloc).
x["write_guest_memory"](store, 4094, 0x12345678)
check(
    "rw.cross_page_write_read",
    x["read_guest_memory"](store, 4094) == 0x12345678,
)

# Cross-region: region 1 base = 1 MiB.
x["write_guest_memory"](store, 1 << 20, 0x55AA)
check(
    "rw.cross_region_access",
    x["read_guest_memory"](store, 1 << 20) == 0x55AA,
)

# ---- 4. out-of-range / overflow ----
expect_trap(
    "oob.write_uncommitted_high_va",
    lambda: x["write_guest_memory"](store, 0x7FFFFFF0, 1),
)
expect_trap(
    "oob.read_uncommitted_high_va",
    lambda: x["read_guest_memory"](store, 0x7FFFFFF0),
)
expect_trap(
    "overflow.write_va_near_4gib",
    lambda: x["write_guest_memory"](store, 0xFFFFFFFE, 1),
)
expect_trap(
    "overflow.read_va_near_4gib",
    lambda: x["read_guest_memory"](store, 0xFFFFFFFE),
)

# Grown-but-uncommitted: grow_one adds memory but metadata stays NOACCESS.
pages_before = x["pages"](store)
x["grow_one"](store)
check(
    "reserve.grow_does_not_commit",
    x["page_flag"](store, pages_before * 65536) == 0,
)
expect_trap(
    "reserve.checked_write_traps_on_grown_uncommitted",
    lambda: x["write_guest_memory"](store, pages_before * 65536, 7),
)

# ---- 5. read-only / writable protection ----
check("prot.set_readonly_ok", x["set_readonly"](store, 0) == 1)

# VA0 bytes: FE CA 00 00 (write 0xCAFE@0) then EF BE 00 00 at 1..4
# -> memory FE EF BE 00 -> little-endian i32 at 0 = 0x00BEEFFE.
check(
    "prot.read_still_works",
    x["read_guest_memory"](store, 0) == 0xBEEFFE,
    "got 0x%X" % (x["read_guest_memory"](store, 0) & 0xFFFFFFFF),
)
expect_trap(
    "prot.write_to_readonly_traps",
    lambda: x["write_guest_memory"](store, 0, 9),
)

# Neighbor page stays writable (subpage isolation — the 16 KiB host-page blocker).
x["write_guest_memory"](store, 4096, 0x77)
check(
    "prot.neighbor_page_unaffected",
    x["read_guest_memory"](store, 4096) == 0x77,
)
check("prot.set_writable_ok", x["set_writable"](store, 0) == 1)
x["write_guest_memory"](store, 0, 0x99)
check(
    "prot.write_after_set_writable",
    x["read_guest_memory"](store, 0) == 0x99,
)
check(
    "prot.set_readonly_uncommitted_0",
    x["set_readonly"](store, 0x7FFFFFF0) == 0,
)
check(
    "prot.set_writable_uncommitted_0",
    x["set_writable"](store, 0x7FFFFFF0) == 0,
)

# ---- 6. invalid address helpers ----
check("addr.check_address_0", x["check_address"](store, 0) == 1)
check("addr.check_address_max", x["check_address"](store, 0xFFFFFFFF) == 1)
check("region.check_0", x["check_region"](store, 0) == 1)
check("region.check_4095", x["check_region"](store, 4095) == 1)
check("region.check_4096", x["check_region"](store, 4096) == 0)
check("region.check_neg", x["check_region"](store, -1) == 0)

# ---- 7. repeated alloc/release (100 cycles) ----
ok = True
for i in range(100):
    r = x["alloc_guest_memory"](store, 4096)
    if r != 2:  # regions 0, 1 held; next free is 2
        ok = False
        break
    x["write_guest_memory"](store, r << 20, i)
    if x["read_guest_memory"](store, r << 20) != i:
        ok = False
        break
    if x["free_guest_memory"](store, r) != 0:
        ok = False
        break
check("stress.100_alloc_write_read_free_cycles", ok)

# ---- 8. metadata memories exported ----
check("meta.memory_1mib", x["meta"].data_len(store) == 16 * 65536)
check("regions.memory_64kib", x["regions"].data_len(store) == 65536)

npass = sum(1 for result in results if result["pass"])
print()
print("TOTAL: %d  PASS: %d  FAIL: %d" % (len(results), npass, len(results) - npass))
verdict = "GATE3A_R10_PASS" if npass == len(results) else "GATE3A_R10_FAIL"
print(verdict)

report = {
    "schema": "gate3a-r10-acceptance-v1",
    "wat_sha256": hashlib.sha256(wat.encode("utf-8")).hexdigest(),
    "wasm_sha256": hashlib.sha256(wasm).hexdigest(),
    "wasm_bytes": len(wasm),
    "wasmtime": "51.0.0",
    "results": results,
    "pass": npass,
    "fail": len(results) - npass,
    "verdict": verdict,
}
with io.open(os.path.join(HERE, "r10_acceptance.json"), "w", encoding="utf-8") as stream:
    json.dump(report, stream, ensure_ascii=False, indent=1)
sys.exit(0 if npass == len(results) else 1)
