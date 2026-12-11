#!/usr/bin/env node
"use strict";

// R10 compatibility replay using the host's built-in WebAssembly runtime.
// This is intentionally separate from the original Wasmtime 51.0.0 test.
const fs = require("fs");
const crypto = require("crypto");
const path = require("path");

const wasmPath = process.argv[2] || path.join(__dirname, "guest_memory_r10.wasm");
const wasm = fs.readFileSync(wasmPath);
const wasmSha256 = crypto.createHash("sha256").update(wasm).digest("hex");
const wasmModule = new WebAssembly.Module(wasm);
const instance = new WebAssembly.Instance(wasmModule, {});
const x = instance.exports;
const results = [];

function check(name, ok, detail = "") {
  results.push({ test: name, pass: Boolean(ok), detail });
}

function expectTrap(name, fn) {
  try {
    fn();
    check(name, false, "expected trap, got success");
  } catch (error) {
    if (error instanceof WebAssembly.RuntimeError) {
      check(name, true, "trapped: " + String(error).split("\n")[0].slice(0, 100));
    } else {
      check(name, false, "unexpected exception: " + String(error));
    }
  }
}

// 1. Smoke compatibility (same cases as r10_acceptance.py).
check("smoke.initial_pages_0", x.pages() === 0);
expectTrap("smoke.read_before_growth_traps", () => x.read0());
check("smoke.grow_returns_prev_0", x.grow_one() === 0);
check("smoke.pages_after_grow_1", x.pages() === 1);
x.write0(12345);
check("smoke.write_read_12345", x.read0() === 12345);
check("smoke.memory_bytes_65536", x.memory.buffer.byteLength === 65536);

// 2. Allocation / release.
const r0 = x.alloc_guest_memory(4096);
check("alloc.first_index_0", r0 === 0, "got " + r0);
check("alloc.region_size_4096", x.region_size(0) === 4096);
check("alloc.region_state_1", x.region_state(0) === 1);
check("alloc.page_committed_rw", x.page_flag(0) === 2);
const r1 = x.alloc_guest_memory(1048576);
check("alloc.second_index_1", r1 === 1, "got " + r1);
check("alloc.full_region_256_pages", x.page_flag((1 << 20) + 255 * 4096) === 2);
check("alloc.zero_size_rejected", x.alloc_guest_memory(0) === -1);
check("alloc.oversize_rejected", x.alloc_guest_memory(1048577) === -1);
check("free.ok_0", x.free_guest_memory(0) === 0);
check("free.double_free_rejected", x.free_guest_memory(0) === -1);
check("free.invalid_index_rejected", x.free_guest_memory(4096) === -1);
check("free.decommitted_page", x.page_flag(0) === 0);
const r0b = x.alloc_guest_memory(8192);
check("alloc.reuses_freed_region", r0b === 0, "got " + r0b);

// 3. Valid, unaligned and cross-page scalar read/write.
x.write_guest_memory(0, 0xCAFE);
check("rw.valid_write_read", x.read_guest_memory(0) === 0xCAFE);
x.write_guest_memory(1, 0xBEEF);
check("rw.unaligned_write_read", x.read_guest_memory(1) === 0xBEEF);
x.write_guest_memory(4094, 0x12345678);
check("rw.cross_page_write_read", x.read_guest_memory(4094) === 0x12345678);
x.write_guest_memory(1 << 20, 0x55AA);
check("rw.cross_region_access", x.read_guest_memory(1 << 20) === 0x55AA);

// 4. Out-of-range and overflow.
expectTrap("oob.write_uncommitted_high_va", () => x.write_guest_memory(0x7FFFFFF0, 1));
expectTrap("oob.read_uncommitted_high_va", () => x.read_guest_memory(0x7FFFFFF0));
expectTrap("overflow.write_va_near_4gib", () => x.write_guest_memory(0xFFFFFFFE, 1));
expectTrap("overflow.read_va_near_4gib", () => x.read_guest_memory(0xFFFFFFFE));
const pagesBefore = x.pages();
x.grow_one();
check("reserve.grow_does_not_commit", x.page_flag(pagesBefore * 65536) === 0);
expectTrap("reserve.checked_write_traps_on_grown_uncommitted", () =>
  x.write_guest_memory(pagesBefore * 65536, 7));

// 5. Read-only / writable protection.
check("prot.set_readonly_ok", x.set_readonly(0) === 1);
check(
  "prot.read_still_works",
  x.read_guest_memory(0) === 0xBEEFFE,
  "got 0x" + (x.read_guest_memory(0) >>> 0).toString(16).toUpperCase()
);
expectTrap("prot.write_to_readonly_traps", () => x.write_guest_memory(0, 9));
x.write_guest_memory(4096, 0x77);
check("prot.neighbor_page_unaffected", x.read_guest_memory(4096) === 0x77);
check("prot.set_writable_ok", x.set_writable(0) === 1);
x.write_guest_memory(0, 0x99);
check("prot.write_after_set_writable", x.read_guest_memory(0) === 0x99);
check("prot.set_readonly_uncommitted_0", x.set_readonly(0x7FFFFFF0) === 0);
check("prot.set_writable_uncommitted_0", x.set_writable(0x7FFFFFF0) === 0);

// 6. Address and region helpers.
check("addr.check_address_0", x.check_address(0) === 1);
check("addr.check_address_max", x.check_address(0xFFFFFFFF) === 1);
check("region.check_0", x.check_region(0) === 1);
check("region.check_4095", x.check_region(4095) === 1);
check("region.check_4096", x.check_region(4096) === 0);
check("region.check_neg", x.check_region(-1) === 0);

// 7. Repeated allocation / release.
let stressOk = true;
for (let i = 0; i < 100; i += 1) {
  const region = x.alloc_guest_memory(4096);
  if (region !== 2) {
    stressOk = false;
    break;
  }
  x.write_guest_memory(region << 20, i);
  if (x.read_guest_memory(region << 20) !== i) {
    stressOk = false;
    break;
  }
  if (x.free_guest_memory(region) !== 0) {
    stressOk = false;
    break;
  }
}
check("stress.100_alloc_write_read_free_cycles", stressOk);

// 8. Exported metadata memories.
check("meta.memory_1mib", x.meta.buffer.byteLength === 16 * 65536);
check("regions.memory_64kib", x.regions.buffer.byteLength === 65536);

const pass = results.filter((result) => result.pass).length;
const fail = results.length - pass;
const report = {
  runtime: "Node.js " + process.version,
  wasm_bytes: wasm.length,
  wasm_sha256: wasmSha256,
  imports: WebAssembly.Module.imports(wasmModule),
  exports: WebAssembly.Module.exports(wasmModule),
  results,
  pass,
  fail,
  verdict: fail === 0 && results.length === 46 ? "R10_NODE_REPLAY_PASS" : "R10_NODE_REPLAY_FAIL"
};

process.stdout.write(JSON.stringify(report, null, 2) + "\n");
if (report.verdict !== "R10_NODE_REPLAY_PASS") process.exit(1);
