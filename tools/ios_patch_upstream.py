#!/usr/bin/env python3
"""Apply narrowly-scoped Darwin compatibility edits to the pinned upstream checkout.

This modifies only the ephemeral Actions checkout, never the upstream repository.
Every edit is guarded by an exact-match assertion so upstream drift fails closed.
"""
from pathlib import Path
import json
import shutil
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "upstream")
path = root / "android/host/memory.c"
source = path.read_text(encoding="utf-8")
changes = []

old = "#include <sys/prctl.h>\n"
new = "#if defined(__linux__)\n#include <sys/prctl.h>\n#endif\n"
if source.count(old) != 1:
    raise SystemExit("memory.c: expected exactly one unconditional sys/prctl.h include")
source = source.replace(old, new, 1)
changes.append("Guard Linux-only sys/prctl.h include")

anchor = "#include <sys/mman.h>\n"
addition = """#include <sys/mman.h>
/* Darwin has no MAP_NORESERVE; its VM policy already decides backing lazily. */
#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif
"""
if source.count(anchor) != 1:
    raise SystemExit("memory.c: expected exactly one sys/mman.h include")
source = source.replace(anchor, addition, 1)
changes.append("Define MAP_NORESERVE as a no-op when the platform does not provide it")

old_call = "if (!mincore(GPTR(first << 12), bytes, vec))"
new_call = "if (!mincore(GPTR(first << 12), bytes, (char *)vec))"
if source.count(old_call) != 1:
    raise SystemExit("memory.c: expected exactly one mincore call using vec")
source = source.replace(old_call, new_call, 1)
changes.append("Cast mincore residency vector to Darwin's required char pointer type")


# Mach-O shim registry: preserve ELF section semantics on Linux and use
# ld64's synthesized section bounds on Apple platforms.
host_path = root / "android/host/host.h"
host = host_path.read_text(encoding="utf-8")
old_macro = '#define VOID_SHIM_SECTION __attribute__((used, section("void_shims"), aligned(8)))'
new_macro = """#if defined(__APPLE__)
#define VOID_SHIM_SECTION __attribute__((used, section("__DATA,__void_shims,regular,no_dead_strip"), aligned(8)))
#else
#define VOID_SHIM_SECTION __attribute__((used, section("void_shims"), aligned(8)))
#endif"""
if host.count(old_macro) != 1:
    raise SystemExit("host.h: expected exactly one upstream VOID_SHIM_SECTION definition")
host = host.replace(old_macro, new_macro, 1)
host_path.write_text(host, encoding="utf-8", newline="\n")
changes.append("Use a retained Mach-O __DATA,__void_shims section on Apple; preserve ELF section on other platforms")

pe_path = root / "android/host/pe.c"
pe = pe_path.read_text(encoding="utf-8")
old_bounds = "extern const void_shim __start_void_shims[], __stop_void_shims[];"
new_bounds = """#if defined(__APPLE__)
extern const void_shim __start_void_shims[]
    __asm("section$start$__DATA$__void_shims");
extern const void_shim __stop_void_shims[]
    __asm("section$end$__DATA$__void_shims");
#else
extern const void_shim __start_void_shims[], __stop_void_shims[];
#endif"""
if pe.count(old_bounds) != 1:
    raise SystemExit("pe.c: expected exactly one ELF shim boundary declaration")
pe = pe.replace(old_bounds, new_bounds, 1)
pe_path.write_text(pe, encoding="utf-8", newline="\n")
changes.append("Use ld64 synthesized Mach-O section boundary symbols in pe.c; preserve ELF bounds elsewhere")

# The urgent-holder stack sampler is diagnostic only. On iOS it must not
# import Linux signal/TID/ucontext assumptions; machine lock and wait logic
# remain compiled unchanged.
thread_path = root / "android/host/threads.c"
threads = thread_path.read_text(encoding="utf-8")
old_tid_decl = "static _Atomic int holder_host_tid, hold_sample_state, hold_sampler;   /* hold_sampler: 1 ready, -1 unavailable */"
new_tid_decl = """#if !defined(__APPLE__)
static _Atomic int holder_host_tid, hold_sample_state, hold_sampler;   /* hold_sampler: 1 ready, -1 unavailable */
#endif"""
if threads.count(old_tid_decl) != 1:
    raise SystemExit("threads.c: expected exactly one holder_host_tid declaration")
threads = threads.replace(old_tid_decl, new_tid_decl, 1)
old_sampler_start = "/* Where the holder is when an urgent wait reaches URGENT_REPORT_NS:"
old_sampler_end = "static int park_ticket(uint64_t ticket)"
if threads.count(old_sampler_start) != 1 or threads.count(old_sampler_end) != 1:
    raise SystemExit("threads.c: expected exactly one diagnostic sampler block boundary")
start = threads.index(old_sampler_start)
end = threads.index(old_sampler_end)
sampler = threads[start:end]
if "static void hold_sample_request(void)" not in sampler or "static void hold_sample_text(char *out, size_t size)" not in sampler or "static void holder_stack_publish(void)" not in sampler:
    raise SystemExit("threads.c: diagnostic sampler block does not contain expected functions")
replacement = """#if !defined(__APPLE__)
""" + sampler + """#else
/* Diagnostic host-PC sampling is unavailable on iOS. This is deliberately
 * a no-op: it does not participate in the guest machine lock or scheduling. */
static void hold_sample_request(void) {}
static void hold_sample_text(char *out, size_t size) { if (size) out[0] = 0; }
static void holder_stack_publish(void) {}
#endif

"""
threads = threads[:start] + replacement + threads[end:]
# Guard the Linux-only includes that exist solely for the diagnostic sampler.
for old_inc, new_inc in [
    ("#include <sys/syscall.h>\n", "#if !defined(__APPLE__)\n#include <sys/syscall.h>\n#endif\n"),
    ("#include <ucontext.h>\n", "#if !defined(__APPLE__)\n#include <ucontext.h>\n#endif\n"),
]:
    if threads.count(old_inc) != 1:
        raise SystemExit(f"threads.c: expected exactly one {old_inc.strip()} include")
    threads = threads.replace(old_inc, new_inc, 1)
# gettid is only used to address the Linux diagnostic sampler; retain stores
# on Linux and omit them on Apple.
old_tid_store = "    atomic_store_explicit(&holder_host_tid, gettid(), memory_order_relaxed);"
if threads.count(old_tid_store) != 2:
    raise SystemExit("threads.c: expected exactly two holder_host_tid gettid stores")
threads = threads.replace(old_tid_store, "#if !defined(__APPLE__)\n" + old_tid_store + "\n#endif", 2)
# Keep the Linux affinity policy intact; iOS uses the OS scheduler and keeps
# the guest main-thread identity API, while optional affinity APIs no-op.
affinity_start = "/* Every guest thread waits while another holds the machine"
affinity_end = "static void *thread_main(void *arg)"
if threads.count(affinity_start) != 1 or threads.count(affinity_end) != 1:
    raise SystemExit("threads.c: expected exactly one affinity block")
a0, a1 = threads.index(affinity_start), threads.index(affinity_end)
affinity = threads[a0:a1]
if "int void_is_main_guest_thread(void)" not in affinity or "int void_guest_affinity(int mode)" not in affinity or "int void_helper_cores(void *cpu_set_out)" not in affinity:
    raise SystemExit("threads.c: affinity block is missing expected exported APIs")
affinity_replacement = """#if !defined(__APPLE__)
""" + affinity + """#else
/* iOS does not expose per-thread CPU affinity. Preserve main guest-thread
 * identification; leave scheduling to the Darwin kernel. */
static atomic_int main_pinned;
int void_is_main_guest_thread(void) { return t_main_thread; }
static void pin_guest_thread(void)
{
    t_main_thread = atomic_exchange(&main_pinned, 1) == 0;
    if (t_main_thread) void_stat_main_thread();
}
int void_guest_affinity(int mode) { (void)mode; return 0; }
int void_helper_cores(void *cpu_set_out) { (void)cpu_set_out; return 0; }
#endif

"""
threads = threads[:a0] + affinity_replacement + threads[a1:]
thread_path.write_text(threads, encoding="utf-8", newline="\n")
changes.extend([
    "Compile out Linux diagnostic signal sampling on Apple while preserving no-op diagnostic call sites and unchanged machine-lock logic",
    "Disable optional Linux CPU-affinity tuning on Apple while preserving main guest-thread identification and no-op affinity APIs",
])

# Checked guest-memory experiment: patch only the ephemeral upstream SSE
# lifter source. The guarded transformer is kept on this experiment branch;
# the upstream repository itself is never modified.
experiment_dir = Path(__file__).resolve().parents[1] / "ios/experiments/guest-memory-accessors"
sys.path.insert(0, str(experiment_dir))
from patch_sse_ext import patch_sse_source
from patch_lifter_memory import patch_lifter_source, patch_liftlib_source

# Never dirty the pinned pcrecomp submodule: prepare("pcrecomp") validates
# its working tree on every liftlib import. Copy only the two lifter modules
# into the upstream tools tree and patch/use that isolated copy.
pcrecomp_lift_dir = root / "reference/pcrecomp/tools/lift"
ios_lifter_dir = root / "tools/ios_guest_pcrecomp"
ios_lifter_dir.mkdir(parents=True, exist_ok=True)
for filename in ("lift32.py", "lift32_sse.py"):
    shutil.copyfile(pcrecomp_lift_dir / filename, ios_lifter_dir / filename)
(ios_lifter_dir / "__init__.py").write_text("", encoding="utf-8")
lifter_path = ios_lifter_dir / "lift32.py"
lifter_source = lifter_path.read_text(encoding="utf-8")
lifter_patched = patch_lifter_source(lifter_source)
lifter_path.write_text(lifter_patched, encoding="utf-8", newline="\n")
liftlib_path = root / "tools/liftlib.py"
liftlib_source = liftlib_path.read_text(encoding="utf-8")
liftlib_patched = patch_liftlib_source(liftlib_source)
liftlib_path.write_text(liftlib_patched, encoding="utf-8", newline="\n")
changes.append("Use isolated patched Lifter copy; preserve pinned pcrecomp submodule clean for prepare_dependencies")

sse_path = root / "tools/sse_ext.py"
sse_source = sse_path.read_text(encoding="utf-8")
sse_patched = patch_sse_source(sse_source)
sse_path.write_text(sse_patched, encoding="utf-8", newline="\n")
changes.append("Route pinned SSE/XMM/PMOV and scalar special memory paths through checked formatter hooks")

# Install the checked formatter adapter in the actual upstream lifting module,
# before CheckedLifter subclasses the vendor Lifter.
adapter_source = experiment_dir / "lifter_adapter.py"
adapter_target = root / "tools/ios_guest_memory_adapter.py"
if not adapter_source.is_file():
    raise SystemExit("missing experiment lifter_adapter.py")
shutil.copyfile(adapter_source, adapter_target)

liftlib_path = root / "tools/liftlib.py"
liftlib = liftlib_path.read_text(encoding="utf-8")
liftlib_sys_path_anchor = 'sys.path.insert(0, str(ROOT / "reference/pcrecomp"))\n'
if liftlib.count(liftlib_sys_path_anchor) != 1:
    raise SystemExit("liftlib.py: expected exactly one pcrecomp sys.path insertion")
liftlib = liftlib.replace(
    liftlib_sys_path_anchor,
    liftlib_sys_path_anchor + 'sys.path.insert(0, str(ROOT / "tools"))\n',
    1,
)
liftlib_anchor = "from tools.lift.lift32 import Lifter\n"
liftlib_replacement = "from ios_guest_pcrecomp.lift32 import Lifter\n"
if liftlib.count(liftlib_anchor) != 1:
    raise SystemExit("liftlib.py: expected exactly one pinned Lifter import")
liftlib = liftlib.replace(liftlib_anchor, liftlib_replacement, 1)
liftlib_anchor = liftlib_replacement
liftlib_install = (
    liftlib_anchor
    + "from ios_guest_memory_adapter import install_checked_memory_adapter\n"
    + "install_checked_memory_adapter(Lifter)\n"
)
if "install_checked_memory_adapter(Lifter)" in liftlib:
    raise SystemExit("liftlib.py: checked Lifter adapter already installed")
liftlib = liftlib.replace(liftlib_anchor, liftlib_install, 1)
liftlib_path.write_text(liftlib, encoding="utf-8", newline="\n")
changes.append("Install checked formatter adapter in the actual liftlib import path before CheckedLifter definition")

# Add a scalar checked-access ABI to the ephemeral runtime. The helpers validate
# the full guest range before touching GPTR; failures trap and never dereference.
runtime_types = root / "android/runtime/recomp_types.h"
types = runtime_types.read_text(encoding="utf-8")
types_anchor = "#if defined(__arm__) && !defined(__aarch64__)\ntypedef uint16_t"
if types.count(types_anchor) != 1:
    raise SystemExit("recomp_types.h: expected exactly one ARM unaligned-access branch")
checked_macros = """/* iOS experiment: checked accesses validate 4 KiB guest metadata before
 * dereferencing. These are function calls, not lvalue-compatible macros. */
uint8_t recomp_guest_read8(uint32_t);
uint16_t recomp_guest_read16(uint32_t);
uint32_t recomp_guest_read32(uint32_t);
uint64_t recomp_guest_read64(uint32_t);
uint8_t recomp_guest_write8(uint32_t, uint8_t);
uint16_t recomp_guest_write16(uint32_t, uint16_t);
uint32_t recomp_guest_write32(uint32_t, uint32_t);
uint64_t recomp_guest_write64(uint32_t, uint64_t);
void recomp_guest_read_bytes(uint32_t, void *, uint32_t);
void recomp_guest_write_bytes(uint32_t, const void *, uint32_t);
void recomp_guest_fill_bytes(uint32_t, uint8_t, uint32_t);
void recomp_guest_copy_bytes(uint32_t, uint32_t, uint32_t);
void recomp_guest_fill_repeat(uint32_t, uint32_t, uint32_t, uint32_t);
uint32_t recomp_guest_bitop32(uint32_t, uint32_t, uint32_t);
#define RECOMP_GUEST_READ8(a)  recomp_guest_read8((uint32_t)(a))
#define RECOMP_GUEST_READ16(a) recomp_guest_read16((uint32_t)(a))
#define RECOMP_GUEST_READ32(a) recomp_guest_read32((uint32_t)(a))
#define RECOMP_GUEST_READ64(a) recomp_guest_read64((uint32_t)(a))
#define RECOMP_GUEST_WRITE8(a,v)  recomp_guest_write8((uint32_t)(a),(uint8_t)(v))
#define RECOMP_GUEST_WRITE16(a,v) recomp_guest_write16((uint32_t)(a),(uint16_t)(v))
#define RECOMP_GUEST_WRITE32(a,v) recomp_guest_write32((uint32_t)(a),(uint32_t)(v))
#define RECOMP_GUEST_WRITE64(a,v) recomp_guest_write64((uint32_t)(a),(uint64_t)(v))

"""
types = types.replace(types_anchor, checked_macros + types_anchor, 1)
stack_replacements = (
    ("MEM32(sp) = _pv;", "(void)RECOMP_GUEST_WRITE32(sp, _pv);"),
    ("uint32_t _v = MEM32(sp);", "uint32_t _v = RECOMP_GUEST_READ32(sp);"),
    ("uint32_t v = MEM32(*sp);", "uint32_t v = RECOMP_GUEST_READ32(*sp);"),
    ("MEM16(sp) = _pv;", "(void)RECOMP_GUEST_WRITE16(sp, _pv);"),
    ("uint16_t v = MEM16(*sp);", "uint16_t v = RECOMP_GUEST_READ16(*sp);"),
)
for old_stack, new_stack in stack_replacements:
    if types.count(old_stack) != 1:
        raise SystemExit(f"recomp_types.h: expected exactly one stack memory anchor: {old_stack}")
    types = types.replace(old_stack, new_stack, 1)
changes.append("Route PUSH/POP/PUSHAD/POPAD stack memory through checked scalar accessors")
runtime_types.write_text(types, encoding="utf-8", newline="\n")

runtime_impl = """
/* Experimental checked guest-memory accessors. Hold vm_lock across metadata
 * validation and the actual copy so VM protect/free operations cannot race.
 * Release the lock before trapping: fatal diagnostics may inspect VM state. */
void recomp_guest_read_bytes(uint32_t a, void *out, uint32_t width) {
    pthread_mutex_lock(&vm_lock);
    int ok = range_access(a, width, 0);
    if (ok) memcpy(out, GPTR(a), width);
    pthread_mutex_unlock(&vm_lock);
    if (!ok) {
        if (out && width) memset(out, 0, width);
        void_lift_trap(a, "guest read protection");
    }
}
void recomp_guest_write_bytes(uint32_t a, const void *in, uint32_t width) {
    pthread_mutex_lock(&vm_lock);
    int ok = range_access(a, width, 1);
    if (ok) memcpy(GPTR(a), in, width);
    pthread_mutex_unlock(&vm_lock);
    if (!ok) void_lift_trap(a, "guest write protection");
}
void recomp_guest_fill_bytes(uint32_t a, uint8_t value, uint32_t width) {
    pthread_mutex_lock(&vm_lock);
    int ok = range_access(a, width, 1);
    if (ok) memset(GPTR(a), value, width);
    pthread_mutex_unlock(&vm_lock);
    if (!ok) void_lift_trap(a, "guest fill protection");
}
void recomp_guest_copy_bytes(uint32_t dst, uint32_t src, uint32_t width) {
    pthread_mutex_lock(&vm_lock);
    int ok = range_access(src, width, 0) && range_access(dst, width, 1);
    if (ok) memmove(GPTR(dst), GPTR(src), width);
    pthread_mutex_unlock(&vm_lock);
    if (!ok) void_lift_trap(dst, "guest copy protection");
}
void recomp_guest_fill_repeat(uint32_t a, uint32_t value, uint32_t elem_size, uint32_t count) {
    if (elem_size != 1u && elem_size != 2u && elem_size != 4u) {
        void_lift_trap(a, "guest repeated fill width");
        return;
    }
    uint64_t total = (uint64_t)elem_size * count;
    if (total > UINT32_MAX) {
        void_lift_trap(a, "guest repeated fill overflow");
        return;
    }
    uint8_t pattern[4];
    memcpy(pattern, &value, elem_size);
    pthread_mutex_lock(&vm_lock);
    int ok = range_access(a, (uint32_t)total, 1);
    if (ok) {
        uint8_t *dst = GPTR(a);
        for (uint32_t i = 0; i < count; ++i)
            memcpy(dst + (size_t)i * elem_size, pattern, elem_size);
    }
    pthread_mutex_unlock(&vm_lock);
    if (!ok) void_lift_trap(a, "guest repeated fill protection");
}
uint32_t recomp_guest_bitop32(uint32_t a, uint32_t bit, uint32_t operation) {
    if (operation < 1u || operation > 3u) {
        void_lift_trap(a, "guest bit operation");
        return 0;
    }
    pthread_mutex_lock(&vm_lock);
    int ok = range_access(a, sizeof(uint32_t), 1);
    uint32_t old = 0;
    if (ok) {
        uint32_t *p = GPTR(a);
        memcpy(&old, p, sizeof old);
        uint32_t mask = 1u << (bit & 31u);
        uint32_t value = operation == 1u ? (old | mask)
                       : operation == 2u ? (old & ~mask)
                                         : (old ^ mask);
        memcpy(p, &value, sizeof value);
    }
    pthread_mutex_unlock(&vm_lock);
    if (!ok) void_lift_trap(a, "guest bit operation protection");
    return old;
}
uint32_t recomp_guest_bitop32(uint32_t a, uint32_t bit, uint32_t op) {
    if (bit >= 32u || op > 3u) {
        void_lift_trap(a, "guest bit operation arguments");
        return 0;
    }
    pthread_mutex_lock(&vm_lock);
    int write = op != 0u;
    int ok = range_access(a, sizeof(uint32_t), write);
    uint32_t old = 0;
    if (ok) {
        memcpy(&old, GPTR(a), sizeof old);
        if (write) {
            uint32_t mask = 1u << bit;
            uint32_t value = op == 1u ? (old | mask)
                           : op == 2u ? (old & ~mask)
                                      : (old ^ mask);
            memcpy(GPTR(a), &value, sizeof value);
        }
    }
    pthread_mutex_unlock(&vm_lock);
    if (!ok) void_lift_trap(a, "guest bit operation protection");
    return old;
}
uint8_t recomp_guest_read8(uint32_t a) {
    uint8_t v = 0; recomp_guest_read_bytes(a, &v, sizeof v); return v;
}
uint16_t recomp_guest_read16(uint32_t a) {
    uint16_t v = 0; recomp_guest_read_bytes(a, &v, sizeof v); return v;
}
uint32_t recomp_guest_read32(uint32_t a) {
    uint32_t v = 0; recomp_guest_read_bytes(a, &v, sizeof v); return v;
}
uint64_t recomp_guest_read64(uint32_t a) {
    uint64_t v = 0; recomp_guest_read_bytes(a, &v, sizeof v); return v;
}
uint8_t recomp_guest_write8(uint32_t a, uint8_t v) {
    recomp_guest_write_bytes(a, &v, sizeof v); return v;
}
uint16_t recomp_guest_write16(uint32_t a, uint16_t v) {
    recomp_guest_write_bytes(a, &v, sizeof v); return v;
}
uint32_t recomp_guest_write32(uint32_t a, uint32_t v) {
    recomp_guest_write_bytes(a, &v, sizeof v); return v;
}
uint64_t recomp_guest_write64(uint32_t a, uint64_t v) {
    recomp_guest_write_bytes(a, &v, sizeof v); return v;
}
"""
if "uint8_t recomp_guest_read8(uint32_t a)" in source:
    raise SystemExit("memory.c: checked accessor implementation already present")
source += "\n" + runtime_impl
changes.append("Add synchronized checked scalar, blob, fill, copy, and repeated-fill guest-memory accessors to ephemeral runtime")

path.write_text(source, encoding="utf-8", newline="\n")
report = {
    "scope": "ephemeral patch to pinned upstream checkout; not yet a complete Darwin memory port",
    "upstream_files": ["android/host/memory.c", "android/host/host.h", "android/host/pe.c", "android/host/threads.c", "tools/sse_ext.py", "tools/liftlib.py", "reference/pcrecomp/tools/lift/lift32.py", "tools/ios_guest_memory_adapter.py"],
    "changes": changes,
    "host_page_size_policy": "preserve upstream host_page grouping; 16 KiB subpage protection semantics remain a separate correctness gate",
}
Path("ios-memory-patch-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
