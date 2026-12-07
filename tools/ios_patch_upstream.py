#!/usr/bin/env python3
"""Apply narrowly-scoped Darwin compatibility edits to the pinned upstream checkout.

This modifies only the ephemeral Actions checkout, never the upstream repository.
Every edit is guarded by an exact-match assertion so upstream drift fails closed.
"""
from pathlib import Path
import json
import sys

from ios_copyfile_blocking import patch_copyfile_source

root = Path(sys.argv[1] if len(sys.argv) > 1 else "upstream")
path = root / "android/host/memory.c"
source = path.read_text(encoding="utf-8")
changes = []
resource_path = root / "android/host/sims2_resource.c"
resource = resource_path.read_text(encoding="utf-8")
resource_anchor = """void sub_A01F3D30(void);
void sub_A09AC040(void), sub_A09AC040_native(void);
void sims2_resource_enumerate(void);"""
resource_replacement = resource_anchor + """

#if defined(VOID_IOS_APP)
/*
 * The upstream Android build emits a separate optimized clone of
 * sub_A09AC040 as native-generated/sims2_resource_enum.c. The iOS source
 * bundle intentionally contains only checked lifted sources, not that
 * post-lifter clone. Keep the host wrapper link-complete with the exact
 * lifted implementation; this loses only the optional row-skip fast path.
 */
void sub_A09AC040_native(void) { sub_A09AC040(); }
#endif"""
if resource.count(resource_anchor) != 1:
    raise SystemExit("sims2_resource.c: DBPF native enumeration declaration anchor changed")
resource = resource.replace(resource_anchor, resource_replacement, 1)
resource_path.write_text(resource, encoding="utf-8")
changes.append("Provide an iOS link-complete DBPF enumeration fallback to the checked lifted body when the optional Android post-lifter native clone is absent")

# The script command's profile action is useful only in upstream PGO builds.
# This iOS engine is deliberately compiled without --pgo-generate and does not
# ship compiler-rt's profile runtime. Keep Android behavior intact while making
# the optional QA action a no-op for the iOS app.
script_path = root / "android/host/script.c"
script = script_path.read_text(encoding="utf-8")
profile_anchor = """/* Present in a build instrumented for PGO (tools/build_android.py --pgo-generate). */
extern int __llvm_profile_write_file(void) __attribute__((weak));

static void write_profile(void)
{
    if (__llvm_profile_write_file) void_log("[script] profile written (%d)", __llvm_profile_write_file());
}"""
profile_replacement = """#if !defined(VOID_IOS_APP)
/* Present in a build instrumented for PGO (tools/build_android.py --pgo-generate). */
extern int __llvm_profile_write_file(void) __attribute__((weak));

static void write_profile(void)
{
    if (__llvm_profile_write_file) void_log("[script] profile written (%d)", __llvm_profile_write_file());
}
#else
/* The iOS target is not PGO-instrumented; do not import the LLVM profile runtime. */
static void write_profile(void) {}
#endif"""
if script.count(profile_anchor) != 1:
    raise SystemExit("script.c: optional PGO writer anchor changed")
script = script.replace(profile_anchor, profile_replacement, 1)
script_path.write_text(script, encoding="utf-8")
changes.append("Keep the optional script profile action as a no-op on non-PGO iOS builds, avoiding an unnecessary LLVM profile runtime import")


old = "#include <sys/prctl.h>\n"
new = "#if defined(__linux__)\n#include <sys/prctl.h>\n#endif\n"
if source.count(old) != 1:
    raise SystemExit("memory.c: expected exactly one unconditional sys/prctl.h include")
source = source.replace(old, new, 1)
changes.append("Guard Linux-only sys/prctl.h include")

anchor = "#include <sys/mman.h>\n"
addition = """#include <sys/mman.h>
#include <sched.h>
#include <stdatomic.h>
#if defined(__APPLE__)
#include <TargetConditionals.h>
#include <mach/mach.h>
#if TARGET_OS_IPHONE
/* mach/mach_vm.h is intentionally unavailable in the iOS SDK. */
#include <mach/vm_map.h>
#else
#include <mach/mach_vm.h>
#endif
#endif
/* Darwin has no MAP_NORESERVE; its VM policy already decides backing lazily. */
#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif
"""
if source.count(anchor) != 1:
    raise SystemExit("memory.c: expected exactly one sys/mman.h include")
source = source.replace(anchor, addition, 1)
changes.append("Define MAP_NORESERVE as a no-op when the platform does not provide it")

# Replace the exclusive VM mutex on guest-memory transfers with a reader gate.
# VM writers close the gate and drain in-flight readers before changing page
# metadata or mappings. Fast readers use a per-thread page cache keyed by epoch.
vm_lock_anchor = "static pthread_mutex_t vm_lock = PTHREAD_MUTEX_INITIALIZER;"
vm_lock_count = source.count("pthread_mutex_lock(&vm_lock);")
vm_unlock_count = source.count("pthread_mutex_unlock(&vm_lock);")
if vm_lock_count != 10 or vm_unlock_count != 26:
    raise SystemExit(f"memory.c: unexpected VM lock sites {vm_lock_count}/{vm_unlock_count}")
source = source.replace("pthread_mutex_lock(&vm_lock);", "vm_write_lock();")
source = source.replace("pthread_mutex_unlock(&vm_lock);", "vm_write_unlock();")
vm_lock_replacement = """static pthread_mutex_t vm_lock = PTHREAD_MUTEX_INITIALIZER;

/* Gate checked guest accesses against VM mapping/protection mutations. */
typedef struct {
    uint32_t page;
    uint64_t epoch;
    uint16_t protect;
    uint8_t state;
} vm_access_cache_entry;
static __thread vm_access_cache_entry vm_access_cache[64];
static _Atomic int vm_access_open = 1;
static _Atomic unsigned vm_access_readers;
static _Atomic uint64_t vm_access_epoch = 1;

static int vm_access_enter(void)
{
    if (!atomic_load_explicit(&vm_access_open, memory_order_seq_cst)) return 0;
    atomic_fetch_add_explicit(&vm_access_readers, 1, memory_order_seq_cst);
    if (!atomic_load_explicit(&vm_access_open, memory_order_seq_cst)) {
        atomic_fetch_sub_explicit(&vm_access_readers, 1, memory_order_seq_cst);
        return 0;
    }
    return 1;
}
static void vm_access_leave(void)
{
    atomic_fetch_sub_explicit(&vm_access_readers, 1, memory_order_seq_cst);
}
static void vm_write_lock(void)
{
    pthread_mutex_lock(&vm_lock);
    atomic_store_explicit(&vm_access_open, 0, memory_order_seq_cst);
    while (atomic_load_explicit(&vm_access_readers, memory_order_seq_cst)) sched_yield();
}
static void vm_write_unlock(void)
{
    atomic_fetch_add_explicit(&vm_access_epoch, 1, memory_order_seq_cst);
    atomic_store_explicit(&vm_access_open, 1, memory_order_seq_cst);
    pthread_mutex_unlock(&vm_lock);
}"""
if source.count(vm_lock_anchor) != 1:
    raise SystemExit("memory.c: VM lock declaration anchor changed")
source = source.replace(vm_lock_anchor, vm_lock_replacement, 1)
changes.append("Gate VM mutations against fast guest accesses and invalidate thread-local page caches by epoch")

old_reserve = """    void *want = (void *)(uintptr_t)VOID_GUEST_BASE;
    void *got = mmap(want, VOID_GUEST_SPAN, PROT_NONE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (got == MAP_FAILED) {
        void_log("[void] guest window reservation failed: %s", strerror(errno));
        return 0;
    }
    if (got != want) {
        void_log("[void] guest window landed at %p instead of %p", got, want);
        munmap(got, VOID_GUEST_SPAN);
        return 0;
    }"""
new_reserve = """    void *want = (void *)(uintptr_t)VOID_GUEST_BASE;
#if defined(__APPLE__)
#if TARGET_OS_IPHONE
    /*
     * Do not assume a fixed 32 GiB slot is free in an iOS process: ASLR and
     * system mappings vary by device and launch. Ask XNU for any contiguous
     * 4 GiB + one allocation-granule region, then align the guest base to the
     * Win32 64 KiB allocation granularity inside that owned reservation.
     */
    vm_address_t allocation = 0;
    vm_size_t allocation_size = (vm_size_t)VOID_GUEST_SPAN + (vm_size_t)GUEST_GRANULARITY;
    kern_return_t kr = vm_allocate(mach_task_self(), &allocation,
        allocation_size, VM_FLAGS_ANYWHERE);
    if (kr != KERN_SUCCESS) {
        void_log("[void] any-address guest window reservation failed: mach=%d", (int)kr);
        return 0;
    }
    vm_address_t guest_base = (allocation + (vm_address_t)GUEST_GRANULARITY - 1) &
        ~((vm_address_t)GUEST_GRANULARITY - 1);
    if (guest_base < allocation ||
        guest_base + (vm_address_t)VOID_GUEST_SPAN < guest_base ||
        guest_base + (vm_address_t)VOID_GUEST_SPAN > allocation + allocation_size) {
        void_log("[void] aligned guest window escaped its Mach reservation");
        vm_deallocate(mach_task_self(), allocation, allocation_size);
        return 0;
    }
    kr = vm_protect(mach_task_self(), allocation, allocation_size, FALSE, VM_PROT_NONE);
    if (kr != KERN_SUCCESS) {
        void_log("[void] guest window protection failed: mach=%d", (int)kr);
        vm_deallocate(mach_task_self(), allocation, allocation_size);
        return 0;
    }
    g_mem_base = (ptrdiff_t)guest_base;
    want = (void *)(uintptr_t)guest_base;
#else
    mach_vm_address_t address = (mach_vm_address_t)(uintptr_t)want;
    kern_return_t kr = mach_vm_allocate(mach_task_self(), &address,
        (mach_vm_size_t)VOID_GUEST_SPAN, VM_FLAGS_FIXED);
    if (kr != KERN_SUCCESS) {
        void_log("[void] fixed guest window reservation failed: mach=%d", (int)kr);
        return 0;
    }
    kr = mach_vm_protect(mach_task_self(), address,
        (mach_vm_size_t)VOID_GUEST_SPAN, FALSE, VM_PROT_NONE);
    if (kr != KERN_SUCCESS) {
        void_log("[void] guest window protection failed: mach=%d", (int)kr);
        mach_vm_deallocate(mach_task_self(), address, (mach_vm_size_t)VOID_GUEST_SPAN);
        return 0;
    }
#endif
#else
    void *got = mmap(want, VOID_GUEST_SPAN, PROT_NONE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (got == MAP_FAILED) {
        void_log("[void] guest window reservation failed: %s", strerror(errno));
        return 0;
    }
    if (got != want) {
        void_log("[void] guest window landed at %p instead of %p", got, want);
        munmap(got, VOID_GUEST_SPAN);
        return 0;
    }
#endif"""
if source.count(old_reserve) != 1:
    raise SystemExit("memory.c: expected exactly one guest-window mmap reservation block")
source = source.replace(old_reserve, new_reserve, 1)
changes.append("Use a non-clobbering fixed Mach VM reservation for the iOS guest window instead of Darwin mmap hints")

old_fault = """    if (fault < (uintptr_t)VOID_GUEST_BASE ||
        fault >= (uintptr_t)VOID_GUEST_BASE + (uintptr_t)VOID_GUEST_SPAN) return 0;
    *guest_va = (uint32_t)(fault - (uintptr_t)VOID_GUEST_BASE);"""
new_fault = """    uintptr_t guest_base = (uintptr_t)g_mem_base;
    if (fault < guest_base ||
        fault >= guest_base + (uintptr_t)VOID_GUEST_SPAN) return 0;
    *guest_va = (uint32_t)(fault - guest_base);"""
if source.count(old_fault) != 1:
    raise SystemExit("memory.c: expected exactly one fixed-base fault translation block")
source = source.replace(old_fault, new_fault, 1)
changes.append("Translate host faults relative to the runtime-selected guest-window base")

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
static _Atomic int holder_host_tid;
#endif
static _Atomic int hold_sample_state, hold_sampler;   /* hold_sampler: 1 ready, -1 unavailable */"""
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
/*
 * Darwin ARM64 equivalent of the Linux diagnostic sampler. The requester
 * signals the currently published holder pthread; the handler reads only
 * the interrupted register context and writes fixed-size atomic samples.
 * This is diagnostic-only and does not acquire, release, or alter mlock.
 */
#if defined(__aarch64__)
#define IOS_HOLD_SAMPLE_SIGNAL SIGUSR2
#define HOLD_FRAMES 6
enum { HOLD_IDLE, HOLD_ASKED, HOLD_RECORDING, HOLD_RECORDED };
static _Atomic int hold_sample_state, hold_sampler;
static _Atomic uintptr_t holder_stack_lo, holder_stack_hi;
static __thread uintptr_t t_stack_lo, t_stack_hi;
static _Atomic uintptr_t ios_holder_pthread;
static _Atomic int ios_holder_is_main;
static _Atomic uintptr_t ios_hold_pc, ios_hold_lr, ios_hold_x8, ios_hold_frames[HOLD_FRAMES];

static void ios_hold_sample_handler(int signo, siginfo_t *info, void *context)
{
    (void)signo; (void)info;
    int asked = HOLD_ASKED;
    if (!atomic_compare_exchange_strong(&hold_sample_state, &asked, HOLD_RECORDING)) return;
    const ucontext_t *uc = (const ucontext_t *)context;
    if (!uc || !uc->uc_mcontext) {
        atomic_store(&hold_sample_state, HOLD_IDLE);
        return;
    }
    atomic_store(&ios_hold_pc, (uintptr_t)uc->uc_mcontext->__ss.__pc);
    atomic_store(&ios_hold_lr, (uintptr_t)uc->uc_mcontext->__ss.__x[30]);
    atomic_store(&ios_hold_x8, (uintptr_t)uc->uc_mcontext->__ss.__x[8]);
    uintptr_t fp = (uintptr_t)uc->uc_mcontext->__ss.__fp;
    uintptr_t lo = atomic_load(&holder_stack_lo), hi = atomic_load(&holder_stack_hi);
    for (int i = 0; i < HOLD_FRAMES; ++i) {
        uintptr_t ret = 0;
        if (lo && fp >= lo && hi >= (uintptr_t)(2 * sizeof(uintptr_t)) &&
            fp <= hi - 2 * sizeof(uintptr_t) && !(fp & 7u)) {
            const uintptr_t *record = (const uintptr_t *)fp;
            ret = record[1];
            fp = record[0] > fp ? record[0] : 0;
        } else {
            fp = 0;
        }
        atomic_store(&ios_hold_frames[i], ret);
    }
    atomic_store(&hold_sample_state, HOLD_RECORDED);
}

static _Atomic unsigned ios_cpu_sample_unblock_errors;
static __thread int ios_cpu_signal_unblocked;

static void holder_stack_publish(void)
{
    pthread_t self = pthread_self();
    atomic_store_explicit(&ios_holder_pthread, (uintptr_t)self, memory_order_relaxed);
    if (!t_stack_hi) {
        uintptr_t hi = (uintptr_t)pthread_get_stackaddr_np(self);
        size_t size = pthread_get_stacksize_np(self);
        if (hi && size && hi >= size) {
            t_stack_hi = hi;
            t_stack_lo = hi - size;
        }
    }
    atomic_store_explicit(&holder_stack_lo, t_stack_lo, memory_order_relaxed);
    atomic_store_explicit(&holder_stack_hi, t_stack_hi, memory_order_relaxed);
    /* Signal masks are per-thread. Make the profiler's private signal
       deliverable on the main guest pthread before it becomes a target. */
    if (t_main_thread) {
        sigset_t sample_set;
        sigemptyset(&sample_set);
        sigaddset(&sample_set, SIGUSR1);
        int mask_error = pthread_sigmask(SIG_UNBLOCK, &sample_set, NULL);
        if (mask_error) atomic_fetch_add(&ios_cpu_sample_unblock_errors, 1);
        else ios_cpu_signal_unblocked = 1;
    }
    /* Publish main-thread eligibility only after its signal mask is ready. */
    atomic_store_explicit(&ios_holder_is_main,
        t_main_thread && ios_cpu_signal_unblocked, memory_order_release);
}

static void hold_sample_request(void)
{
    int ready = atomic_load(&hold_sampler);
    if (!ready) {
        struct sigaction old, action;
        memset(&action, 0, sizeof action);
        int free_signal = !sigaction(IOS_HOLD_SAMPLE_SIGNAL, NULL, &old) &&
                         !(old.sa_flags & SA_SIGINFO) && old.sa_handler == SIG_DFL;
        action.sa_sigaction = ios_hold_sample_handler;
        action.sa_flags = SA_SIGINFO | SA_RESTART;
        sigemptyset(&action.sa_mask);
        ready = free_signal && !sigaction(IOS_HOLD_SAMPLE_SIGNAL, &action, NULL) ? 1 : -1;
        atomic_store(&hold_sampler, ready);
    }
    int idle = HOLD_IDLE;
    pthread_t target = (pthread_t)atomic_load(&ios_holder_pthread);
    if (ready < 0 || !target ||
        !atomic_compare_exchange_strong(&hold_sample_state, &idle, HOLD_ASKED)) return;
    if (pthread_kill(target, IOS_HOLD_SAMPLE_SIGNAL))
        atomic_store(&hold_sample_state, HOLD_IDLE);
}

static void ios_hold_address_text(char *out, size_t size, uintptr_t address)
{
    Dl_info info;
    if (address && dladdr((void *)address, &info) && info.dli_fbase) {
        const char *name = strrchr(info.dli_fname, '/');
        snprintf(out, size, " %s+0x%lx", name ? name + 1 : info.dli_fname,
            (unsigned long)(address - (uintptr_t)info.dli_fbase));
    } else {
        snprintf(out, size, " %#lx", (unsigned long)address);
    }
}

static _Atomic int ios_cpu_sample_state, ios_cpu_sample_ready;
static _Atomic uintptr_t ios_cpu_sample_pc;
static _Atomic unsigned ios_cpu_sample_handler_calls, ios_cpu_sample_bad_state;
static _Atomic unsigned ios_cpu_sample_send_errors, ios_cpu_sample_timeouts;
enum { IOS_CPU_IDLE, IOS_CPU_ASKED, IOS_CPU_RECORDING, IOS_CPU_RECORDED };

/* Low-rate sampling of the actual main guest pthread. The signal handler only
 * copies the interrupted PC; symbol lookup and logging run on this helper. */
static void ios_cpu_sample_handler(int signo, siginfo_t *info, void *context)
{
    (void)signo; (void)info;
    atomic_fetch_add_explicit(&ios_cpu_sample_handler_calls, 1, memory_order_relaxed);
    int asked = IOS_CPU_ASKED;
    if (!atomic_compare_exchange_strong(&ios_cpu_sample_state, &asked, IOS_CPU_RECORDING)) {
        atomic_fetch_add_explicit(&ios_cpu_sample_bad_state, 1, memory_order_relaxed);
        return;
    }
    const ucontext_t *uc = (const ucontext_t *)context;
    if (!uc || !uc->uc_mcontext) {
        atomic_store(&ios_cpu_sample_state, IOS_CPU_IDLE);
        return;
    }
    atomic_store(&ios_cpu_sample_pc, (uintptr_t)uc->uc_mcontext->__ss.__pc);
    atomic_store(&ios_cpu_sample_state, IOS_CPU_RECORDED);
}

typedef struct { uintptr_t key; unsigned count; char name[112]; } ios_cpu_hotspot;

static void *ios_cpu_sample_worker(void *unused)
{
    (void)unused;
    struct sigaction old, action;
    memset(&old, 0, sizeof old);
    memset(&action, 0, sizeof action);
    int available = !sigaction(SIGUSR1, NULL, &old) &&
        !(old.sa_flags & SA_SIGINFO) && old.sa_handler == SIG_DFL;
    action.sa_sigaction = ios_cpu_sample_handler;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&action.sa_mask);
    if (!available || sigaction(SIGUSR1, &action, NULL)) {
        void_log("[cpu-sample] disabled: SIGUSR1 is already in use or unavailable");
        atomic_store(&ios_cpu_sample_ready, -1);
        return NULL;
    }
    atomic_store(&ios_cpu_sample_ready, 1);
    ios_cpu_hotspot hot[16] = {{0}};
    unsigned total = 0, missed = 0;
    uint64_t report_at = now_ns();
    const struct timespec interval = { .tv_sec = 0, .tv_nsec = 10000000L };
    const struct timespec poll_delay = { .tv_sec = 0, .tv_nsec = 100000L };
    for (;;) {
        if (atomic_load_explicit(&ios_holder_is_main, memory_order_relaxed) &&
            atomic_load_explicit(&ios_holder_pthread, memory_order_relaxed) &&
            atomic_load_explicit(&ticket_next, memory_order_relaxed) !=
                atomic_load_explicit(&ticket_serving, memory_order_relaxed)) {
            int idle = IOS_CPU_IDLE;
            pthread_t target = (pthread_t)atomic_load_explicit(&ios_holder_pthread, memory_order_relaxed);
            if (atomic_compare_exchange_strong(&ios_cpu_sample_state, &idle, IOS_CPU_ASKED)) {
                int send_error = pthread_kill(target, SIGUSR1);
                if (!send_error) {
                    uint64_t deadline = now_ns() + 3000000ull;
                    int state;
                    do {
                        state = atomic_load_explicit(&ios_cpu_sample_state, memory_order_acquire);
                        if (state == IOS_CPU_RECORDED) break;
                        if (now_ns() >= deadline) break;
                        nanosleep(&poll_delay, NULL);
                    } while (1);
                    if (state == IOS_CPU_RECORDED) {
                        uintptr_t pc = atomic_load(&ios_cpu_sample_pc), key = pc;
                        Dl_info info;
                        char label[112];
                        if (pc && dladdr((void *)pc, &info) && info.dli_sname && info.dli_saddr) {
                            key = (uintptr_t)info.dli_saddr;
                            snprintf(label, sizeof label, "%s", info.dli_sname);
                        } else if (pc && dladdr((void *)pc, &info) && info.dli_fname) {
                            const char *base = strrchr(info.dli_fname, '/');
                            snprintf(label, sizeof label, "%s+0x%lx",
                                base ? base + 1 : info.dli_fname,
                                (unsigned long)(pc - (uintptr_t)info.dli_fbase));
                        } else {
                            snprintf(label, sizeof label, "pc:%#lx", (unsigned long)pc);
                        }
                        unsigned slot = 16;
                        for (unsigned i = 0; i < 16; ++i) if (hot[i].key == key) { slot = i; break; }
                        if (slot == 16) for (unsigned i = 0; i < 16; ++i) if (!hot[i].key) { slot = i; break; }
                        if (slot == 16) {
                            slot = 0;
                            for (unsigned i = 1; i < 16; ++i) if (hot[i].count < hot[slot].count) slot = i;
                            if (hot[slot].count > 1) {
                                hot[slot].key = 0; hot[slot].count = 0; hot[slot].name[0] = 0;
                            } else slot = 16;
                        }
                        if (slot < 16) {
                            hot[slot].key = key;
                            ++hot[slot].count;
                            snprintf(hot[slot].name, sizeof hot[slot].name, "%s", label);
                        }
                        ++total;
                    } else {
                        ++missed;
                        atomic_fetch_add_explicit(&ios_cpu_sample_timeouts, 1, memory_order_relaxed);
                    }
                } else {
                    ++missed;
                    atomic_fetch_add_explicit(&ios_cpu_sample_send_errors, 1, memory_order_relaxed);
                }
                atomic_store_explicit(&ios_cpu_sample_state, IOS_CPU_IDLE, memory_order_release);
            }
        }
        uint64_t now = now_ns();
        if (now - report_at >= 5000000000ull) {
            unsigned emitted = 0;
            for (unsigned rank = 0; rank < 5; ++rank) {
                unsigned best = 16;
                for (unsigned i = 0; i < 16; ++i)
                    if (hot[i].count && (best == 16 || hot[i].count > hot[best].count)) best = i;
                if (best == 16) break;
                void_log("[cpu-sample] top%u %s: %u/%u", rank + 1, hot[best].name, hot[best].count, total);
                hot[best].count = 0;
                ++emitted;
            }
            unsigned handler_calls = atomic_exchange(&ios_cpu_sample_handler_calls, 0);
            unsigned bad_state = atomic_exchange(&ios_cpu_sample_bad_state, 0);
            unsigned send_errors = atomic_exchange(&ios_cpu_sample_send_errors, 0);
            unsigned timeouts = atomic_exchange(&ios_cpu_sample_timeouts, 0);
            unsigned unblock_errors = atomic_exchange(&ios_cpu_sample_unblock_errors, 0);
            void_log("[cpu-sample] 5s main-thread samples=%u missed=%u hotspots=%u handler=%u bad_state=%u send_errors=%u timeouts=%u unblock_errors=%u",
                total, missed, emitted, handler_calls, bad_state, send_errors, timeouts, unblock_errors);
            memset(hot, 0, sizeof hot);
            total = missed = 0;
            report_at = now;
        }
        nanosleep(&interval, NULL);
    }
    return NULL;
}

static void ios_cpu_sample_start(void)
{
    pthread_t worker;
    int result = pthread_create(&worker, NULL, ios_cpu_sample_worker, NULL);
    if (result) {
        void_log("[cpu-sample] worker creation failed: %d", result);
        atomic_store(&ios_cpu_sample_ready, -1);
        return;
    }
    pthread_detach(worker);
}

static void hold_sample_text(char *out, size_t size)
{
    if (!size) return;
    out[0] = 0;
    int state = atomic_load(&hold_sample_state);
    if (state == HOLD_RECORDED) {
        size_t used = (size_t)snprintf(out, size, "; host pc");
        ios_hold_address_text(out + used, size - used, atomic_load(&ios_hold_pc));
        used = strlen(out);
        used += (size_t)snprintf(out + used, size - used, " x8 %lu lr",
            (unsigned long)atomic_load(&ios_hold_x8));
        ios_hold_address_text(out + used, size - used, atomic_load(&ios_hold_lr));
        used = strlen(out);
        used += (size_t)snprintf(out + used, size - used, " frames");
        for (int i = 0; i < HOLD_FRAMES && used + 40 < size; ++i) {
            uintptr_t frame = atomic_load(&ios_hold_frames[i]);
            if (!frame) break;
            ios_hold_address_text(out + used, size - used, frame);
            used = strlen(out);
        }
    }
    if (state != HOLD_RECORDING) atomic_store(&hold_sample_state, HOLD_IDLE);
}
#else
static void hold_sample_request(void) {}
static void hold_sample_text(char *out, size_t size) { if (size) out[0] = 0; }
static void holder_stack_publish(void) {}
#endif
#endif

"""
threads = threads[:start] + replacement + threads[end:]


# Guard the Linux-only includes that exist solely for the diagnostic sampler.
for old_inc, new_inc in [
    ("#include <sys/syscall.h>\n", "#if !defined(__APPLE__)\n#include <sys/syscall.h>\n#endif\n"),
]:
    if threads.count(old_inc) != 1:
        raise SystemExit(f"threads.c: expected exactly one {old_inc.strip()} include")
    threads = threads.replace(old_inc, new_inc, 1)
# Darwin's signal handler reads ARM64 registers from ucontext_t too.
if threads.splitlines().count("#include <ucontext.h>") != 1:
    raise SystemExit("threads.c: expected exactly one ucontext.h include")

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
    "Use a Darwin ARM64 pthread_kill/ucontext sampler for urgent holder PC/LR/FP diagnostics while leaving machine-lock scheduling unchanged",
    "Disable optional Linux CPU-affinity tuning on Apple while preserving main guest-thread identification and no-op affinity APIs",
])


# Additional Darwin ABI gaps identified by the iOS ARM64 compile probes.
def replace_once(path, old, new, label):
    data = path.read_text(encoding="utf-8")
    if data.count(old) != 1:
        raise SystemExit(f"{path.name}: expected exactly one {label}")
    path.write_text(data.replace(old, new, 1), encoding="utf-8", newline="\n")
    changes.append(label)

registry_path = root / "android/host/registry.c"
replace_once(registry_path,
    '    pthread_setname_np(pthread_self(), "registry writer");',
    '#if defined(__APPLE__)\n    pthread_setname_np("registry writer");\n#else\n    pthread_setname_np(pthread_self(), "registry writer");\n#endif',
    "Use Darwin's one-argument pthread_setname_np ABI")

iostat_path = root / "android/host/iostat.c"
iostat = iostat_path.read_text(encoding="utf-8")
if iostat.count("#include <malloc.h>") != 1 or iostat.count("    struct mallinfo host = mallinfo();") != 1 or iostat.count("(double)host.uordblks / mb,") != 1:
    raise SystemExit("iostat.c: expected pinned glibc mallinfo block")
iostat = iostat.replace("#include <malloc.h>", "#if !defined(__APPLE__)\n#include <malloc.h>\n#endif", 1)
iostat = iostat.replace("    struct mallinfo host = mallinfo();", "    double host_malloc_mb = 0.0;\n#if !defined(__APPLE__)\n    struct mallinfo host = mallinfo();\n    host_malloc_mb = (double)host.uordblks / 1048576.0;\n#endif", 1)
iostat = iostat.replace("(double)host.uordblks / mb,", "host_malloc_mb,", 1)
iostat = iostat.replace("#include <unistd.h>\n", "#include <unistd.h>\n#if defined(__APPLE__)\n#include <mach/mach.h>\n#include <mach/task_info.h>\n#endif\n", 1)
old_memory_sample = '''    const double mb = 1048576.0;
    void_log("[mem] rss %.0f MB swap %.0f MB | guest committed %.0f resident %.0f heaps %d footprint %.0f peak %.0f MB "'''
new_memory_sample = '''    const double mb = 1048576.0;
    long rss_kb = proc_kb("/proc/self/status", "VmRSS:");
    long swap_kb = proc_kb("/proc/self/status", "VmSwap:");
    double rss_mb = rss_kb > 0 ? (double)rss_kb / 1024.0 : 0.0;
    double swap_mb = swap_kb > 0 ? (double)swap_kb / 1024.0 : 0.0;
    double phys_footprint_mb = 0.0;
    int phys_footprint_valid = 0;
#if defined(__APPLE__)
    task_vm_info_data_t vm_info;
    mach_msg_type_number_t vm_count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&vm_info, &vm_count) == KERN_SUCCESS) {
        rss_mb = (double)vm_info.resident_size / mb;
        phys_footprint_mb = (double)vm_info.phys_footprint / mb;
        phys_footprint_valid = 1;
    }
#endif
    void_log("[mem] rss %.0f MB phys_footprint %.0f MB%s swap %.0f MB | guest committed %.0f resident %.0f heaps %d footprint %.0f peak %.0f MB "'''
if iostat.count(old_memory_sample) != 1:
    raise SystemExit("iostat.c: expected one original memory sample for Darwin telemetry")
iostat = iostat.replace(old_memory_sample, new_memory_sample, 1)
args_old = '        proc_kb("/proc/self/status", "VmRSS:") / 1024.0, proc_kb("/proc/self/status", "VmSwap:") / 1024.0,\n        committed / mb, resident / mb, heaps, footprint / mb, peak / mb, released / mb, host_malloc_mb,'
args_new = '        rss_mb, phys_footprint_mb, phys_footprint_valid ? "" : " (unavailable)", swap_mb,\n        committed / mb, resident / mb, heaps, footprint / mb, peak / mb, released / mb, host_malloc_mb,'
args_old_041 = '        proc_kb("/proc/self/status", "VmRSS:") / 1024.0, proc_kb("/proc/self/status", "VmSwap:") / 1024.0,\n        committed / mb, resident / mb, heaps, footprint / mb, peak / mb, released / mb, live_bytes / mb, (unsigned long long)live_blocks, host_malloc_mb,'
args_new_041 = '        rss_mb, phys_footprint_mb, phys_footprint_valid ? "" : " (unavailable)", swap_mb,\n        committed / mb, resident / mb, heaps, footprint / mb, peak / mb, released / mb, live_bytes / mb, (unsigned long long)live_blocks, host_malloc_mb,'
if iostat.count(args_old) == 1:
    iostat = iostat.replace(args_old, args_new, 1)
elif iostat.count(args_old_041) == 1:
    iostat = iostat.replace(args_old_041, args_new_041, 1)
else:
    raise SystemExit("iostat.c: expected one supported original memory argument list (0.4-dev or 0.4.1-dev)")
iostat = iostat.replace('"host malloc %.0f MB | gl textures', '"host malloc %.0f MB (glibc only) | gl textures', 1)
if "phys_footprint" not in iostat:
    raise SystemExit("iostat.c: Darwin physical-footprint telemetry was not applied")
diag_anchor = "static double thread_cpu(pthread_t t)"
if iostat.count(diag_anchor) != 1:
    raise SystemExit("iostat.c: expected one reporter helper insertion point")
diag_source_path = Path(__file__).with_name("ios_cleanup_runtime_diag.c")
if not diag_source_path.is_file():
    raise SystemExit("iostat.c: focused cleanup diagnostic C source is missing")
diag_source = diag_source_path.read_text(encoding="utf-8")
for symbol in (
    "s2_cleanup_diag_set_caller", "s2_cleanup_diag_enter", "s2_cleanup_diag_progress",
    "s2_cleanup_diag_callback_begin", "s2_cleanup_diag_callback_end",
    "s2_cleanup_diag_helper_begin", "s2_cleanup_diag_helper_end",
    "s2_cleanup_diag_exit", "s2_cleanup_diag_report",
):
    if symbol not in diag_source:
        raise SystemExit("iostat.c: focused cleanup diagnostic is missing " + symbol)
iostat = iostat.replace(diag_anchor, diag_source + "\n" + diag_anchor, 1)

report_anchor = '        if (moved) void_log("%s", line);'
if iostat.count(report_anchor) != 1:
    raise SystemExit("iostat.c: expected one 2-second reporter activity point")
iostat = iostat.replace(report_anchor, report_anchor + "\n        s2_cleanup_diag_report();", 1)
iostat_path.write_text(iostat, encoding="utf-8", newline="\n")
changes.append("Add Darwin TASK_VM_INFO resident/phys_footprint telemetry and keep glibc mallinfo disabled on Apple")

# Android 0.4.1-dev split optional heap diagnostics into include files.
# Keep the diagnostic feature available on iOS without Linux-only APIs.
heaptrack_path = root / "android/host/heaptrack.inc"
heaptrack = heaptrack_path.read_text(encoding="utf-8")
heap_old = """        deadline.tv_sec += 300;
        int error;
        do {
            error = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL);
        } while (error == EINTR);"""
heap_new = """        int error = 0;
#if defined(__APPLE__)
        struct timespec delay = { 300, 0 };
        while (nanosleep(&delay, &delay)) {
            if (errno == EINTR) continue;
            error = errno;
            break;
        }
#else
        deadline.tv_sec += 300;
        do {
            error = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL);
        } while (error == EINTR);
#endif"""
if heap_old in heaptrack:
    heaptrack = heaptrack.replace(heap_old, heap_new, 1)
elif "struct timespec delay = { 300, 0 };" not in heaptrack:
    raise SystemExit("heaptrack.inc: unsupported reporter timer implementation")
heaptrack_path.write_text(heaptrack, encoding="utf-8", newline="\n")
changes.append("Use Darwin nanosleep for the optional heaptrack reporter while retaining Android absolute CLOCK_MONOTONIC timing")

memdiag_path = root / "android/host/memdiag.inc"
memdiag = memdiag_path.read_text(encoding="utf-8")
if "#include <malloc.h>" in memdiag:
    memdiag = memdiag.replace("#include <malloc.h>", "#if !defined(__APPLE__)\n#include <malloc.h>\n#endif", 1)
elif "#if !defined(__APPLE__)\n#include <malloc.h>\n#endif" not in memdiag:
    raise SystemExit("memdiag.inc: unsupported malloc header include")
mallinfo_old = """    struct mallinfo info = mallinfo();
    void_log("[memdiag] host subsystem=all_malloc allocated_bytes=%llu diag_table_bytes=%zu heaptrack_table_bytes=%zu",
        (unsigned long long)(size_t)info.uordblks, sizeof *md, ht ? sizeof *ht : (size_t)0);"""
mallinfo_new = """#if defined(__APPLE__)
    void_log("[memdiag] host subsystem=all_malloc allocated_bytes=unavailable diag_table_bytes=%zu heaptrack_table_bytes=%zu",
        sizeof *md, ht ? sizeof *ht : (size_t)0);
#else
    struct mallinfo info = mallinfo();
    void_log("[memdiag] host subsystem=all_malloc allocated_bytes=%llu diag_table_bytes=%zu heaptrack_table_bytes=%zu",
        (unsigned long long)(size_t)info.uordblks, sizeof *md, ht ? sizeof *ht : (size_t)0);
#endif"""
if mallinfo_old in memdiag:
    memdiag = memdiag.replace(mallinfo_old, mallinfo_new, 1)
elif "allocated_bytes=unavailable" not in memdiag:
    raise SystemExit("memdiag.inc: unsupported glibc mallinfo report")
mem_old = """        deadline.tv_sec += 60;
        int error;
        do { error = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL); } while (error == EINTR);"""
mem_new = """        int error = 0;
#if defined(__APPLE__)
        struct timespec delay = { 60, 0 };
        while (nanosleep(&delay, &delay)) {
            if (errno == EINTR) continue;
            error = errno;
            break;
        }
#else
        deadline.tv_sec += 60;
        do { error = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, NULL); } while (error == EINTR);
#endif"""
if mem_old in memdiag:
    memdiag = memdiag.replace(mem_old, mem_new, 1)
elif "struct timespec delay = { 60, 0 };" not in memdiag:
    raise SystemExit("memdiag.inc: unsupported reporter timer implementation")
memdiag_path.write_text(memdiag, encoding="utf-8", newline="\n")
changes.append("Guard glibc mallinfo on Apple and use nanosleep for the optional memory-diagnostic reporter")

replace_once(root / "android/host/sims2_fast.c",
    'void sub_A0039752(void) __attribute__((alias("sims2_rgbx_row")));\nvoid sub_A003AA9F(void) __attribute__((alias("sims2_alpha_row")));',
    "void sub_A0039752(void) { sims2_rgbx_row(); }\nvoid sub_A003AA9F(void) { sims2_alpha_row(); }",
    "Replace two ELF function aliases with Darwin-compatible forwarding entry points")
replace_once(root / "android/host/sims2_rgb24.c",
    'void sub_A00390A6(void) __attribute__((alias("sims2_rgb24_row")));',
    "void sub_A00390A6(void) { sims2_rgb24_row(); }",
    "Replace RGB24 ELF alias with a Darwin-compatible forwarding entry point")

shims_path = root / "android/host/sims2_shims.c"
shims = shims_path.read_text(encoding="utf-8")
for old, new in [
    ("#include <sys/syscall.h>\n", "#if !defined(__APPLE__)\n#include <sys/syscall.h>\n#endif\n"),
    ("#include <sys/random.h>\n", "#if !defined(__APPLE__)\n#include <sys/random.h>\n#else\n#include <stdlib.h>\n#endif\n"),
]:
    if shims.count(old) != 1:
        raise SystemExit(f"sims2_shims.c: expected exactly one {old.strip()} include")
    shims = shims.replace(old, new, 1)
old = "        if (syscall(SYS_getrandom, chunk, (size_t)n, 0u) != (long)n)   /* the libc wrapper is API 28 */ for (uint32_t i = 0; i < n; ++i) chunk[i] = (uint8_t)rand();"
new = "#if defined(__APPLE__)\n        arc4random_buf(chunk, (size_t)n);\n#else\n" + old + "\n#endif"
if shims.count(old) != 1:
    raise SystemExit("sims2_shims.c: expected exactly one getrandom syscall")
shims_path.write_text(shims.replace(old, new, 1), encoding="utf-8", newline="\n")
changes.append("Use arc4random_buf for the Windows cryptographic-random shim on Apple")

replace_once(root / "android/host/system.c",
    "        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR) {}",
    """#if defined(__APPLE__)
        for (;;) {
            struct timespec now, remaining;
            clock_gettime(CLOCK_MONOTONIC, &now);
            remaining.tv_sec = next.tv_sec - now.tv_sec;
            remaining.tv_nsec = next.tv_nsec - now.tv_nsec;
            if (remaining.tv_nsec < 0) { remaining.tv_nsec += 1000000000L; remaining.tv_sec--; }
            if (remaining.tv_sec < 0 || (remaining.tv_sec == 0 && remaining.tv_nsec == 0)) break;
            if (!nanosleep(&remaining, NULL) || errno != EINTR) break;
        }
#else
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR) {}
#endif""",
    "Replace clock_nanosleep(TIMER_ABSTIME) with an EINTR-safe monotonic sleep loop")

zip_path = root / "android/host/zip_files.c"
zip_source = zip_path.read_text(encoding="utf-8")
for old, new in [
    ("#include <sys/syscall.h>\n", "#if !defined(__APPLE__)\n#include <sys/syscall.h>\n#endif\n"),
    ("#include <string.h>\n", "#include <string.h>\n#include <stdio.h>\n"),
]:
    if zip_source.count(old) != 1:
        raise SystemExit(f"zip_files.c: expected exactly one {old.strip()} include")
    zip_source = zip_source.replace(old, new, 1)
old = """        st->st_mtim.tv_sec = (time_t)(e->time / 1000u);
        st->st_mtim.tv_nsec = (long)(e->time % 1000u) * 1000000L;
        st->st_atim = st->st_ctim = st->st_mtim;"""
new = """#if defined(__APPLE__)
        st->st_mtimespec.tv_sec = (time_t)(e->time / 1000u);
        st->st_mtimespec.tv_nsec = (long)(e->time % 1000u) * 1000000L;
        st->st_atimespec = st->st_ctimespec = st->st_mtimespec;
#else
        st->st_mtim.tv_sec = (time_t)(e->time / 1000u);
        st->st_mtim.tv_nsec = (long)(e->time % 1000u) * 1000000L;
        st->st_atim = st->st_ctim = st->st_mtim;
#endif"""
if zip_source.count(old) != 1:
    raise SystemExit("zip_files.c: expected exactly one Linux stat timestamp block")
zip_source = zip_source.replace(old, new, 1)
old = '    int fd = (int)syscall(__NR_memfd_create, "sims2-zip-view", MFD_CLOEXEC);'
new = """#if defined(__APPLE__)
    FILE *temporary = tmpfile();
    if (!temporary) return -1;
    int fd = dup(fileno(temporary));
    fclose(temporary);
#else
    int fd = (int)syscall(__NR_memfd_create, "sims2-zip-view", MFD_CLOEXEC);
#endif"""
if zip_source.count(old) != 1:
    raise SystemExit("zip_files.c: expected exactly one memfd_create call")
zip_path.write_text(zip_source.replace(old, new, 1), encoding="utf-8", newline="\n")
changes.append("Use Darwin stat timestamps and an unlinked tmpfile descriptor instead of Linux memfd_create")


# Thread naming, stat timestamps and optional CPU-affinity diagnostics.
replace_once(root / "android/host/audio.c",
    '        pthread_setname_np(pthread_self(), "snd producer");',
    '#if defined(__APPLE__)\n        pthread_setname_np("snd producer");\n#else\n        pthread_setname_np(pthread_self(), "snd producer");\n#endif',
    "Use Darwin pthread_setname_np signature for audio producer")

files_host = host_path.read_text(encoding="utf-8")
apple_stat = """#if defined(__APPLE__)
/* Darwin uses the *_timespec spelling; keep the upstream Win32 timestamp
 * conversion code shared without changing its Linux/Android field names. */
#define st_mtim st_mtimespec
#define st_atim st_atimespec
#define st_ctim st_ctimespec
#endif
"""
if files_host.count("#define st_mtim st_mtimespec") != 0:
    raise SystemExit("host.h: Darwin stat aliases already present; refusing duplicate patch")
files_host = files_host.replace("#include <pthread.h>\n", "#include <pthread.h>\n" + apple_stat, 1)
host_path.write_text(files_host, encoding="utf-8", newline="\n")
changes.append("Map Linux stat timestamp member spellings to Darwin struct stat fields")

iostat_path = root / "android/host/iostat.c"
iostat = iostat_path.read_text(encoding="utf-8")
old = """static double thread_cpu(pthread_t t)
{
    clockid_t id;
    struct timespec ts;
    if (pthread_getcpuclockid(t, &id) || clock_gettime(id, &ts)) return 0;
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}"""
new = """static double thread_cpu(pthread_t t)
{
#if defined(__APPLE__)
    (void)t; /* Darwin does not expose pthread_getcpuclockid for another thread. */
    return 0.0;
#else
    clockid_t id;
    struct timespec ts;
    if (pthread_getcpuclockid(t, &id) || clock_gettime(id, &ts)) return 0;
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
#endif
}"""
if iostat.count(old) != 1:
    raise SystemExit("iostat.c: expected exactly one thread_cpu implementation")
iostat = iostat.replace(old, new, 1)
old = "static void *reporter(void *arg)\n{\n    (void)arg;"
new = "static void *reporter(void *arg)\n{\n#if defined(__APPLE__)\n    pthread_setname_np(\"s2-iostat\");\n#endif\n    (void)arg;"
if iostat.count(old) != 1:
    raise SystemExit("iostat.c: expected exactly one reporter entry")
iostat = iostat.replace(old, new, 1)
old = '    if (!pthread_create(&t, &attr, reporter, NULL)) pthread_setname_np(t, "s2-iostat");'
new = "    pthread_create(&t, &attr, reporter, NULL);"
if iostat.count(old) != 1:
    raise SystemExit("iostat.c: expected exactly one remote reporter naming call")
iostat = iostat.replace(old, new, 1)
iostat_path.write_text(iostat, encoding="utf-8", newline="\n")
changes.append("Disable unsupported cross-thread CPU-time query on Apple and name the reporter from its own thread")

readcache_path = root / "android/host/readcache.c"
readcache = readcache_path.read_text(encoding="utf-8")
old = """    cpu_set_t all;                               /* not the guest's big core */
    CPU_ZERO(&all);
    long cores = sysconf(_SC_NPROCESSORS_CONF);
    for (long i = 0; i < cores && i < CPU_SETSIZE; ++i) CPU_SET(i, &all);
    if (cores > 0) sched_setaffinity(0, sizeof all, &all);"""
new = """#if !defined(__APPLE__)
    cpu_set_t all;                               /* not the guest's big core */
    CPU_ZERO(&all);
    long cores = sysconf(_SC_NPROCESSORS_CONF);
    for (long i = 0; i < cores && i < CPU_SETSIZE; ++i) CPU_SET(i, &all);
    if (cores > 0) sched_setaffinity(0, sizeof all, &all);
#endif"""
if readcache.count(old) != 1:
    raise SystemExit("readcache.c: expected exactly one optional flusher affinity block")
readcache_path.write_text(readcache.replace(old, new, 1), encoding="utf-8", newline="\n")
changes.append("Disable optional Linux CPU-affinity tuning for the read-cache flusher on Apple")

extender_path = root / "android/host/sims2_extender.c"
extender = extender_path.read_text(encoding="utf-8")
old = """static void limit_to_one_cpu(void)
{
    cpu_set_t cpus;
    if (!sched_getaffinity(0, sizeof cpus, &cpus)) {
        for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
            if (!CPU_ISSET(cpu, &cpus)) continue;
            CPU_ZERO(&cpus);
            CPU_SET(cpu, &cpus);
            if (!sched_setaffinity(0, sizeof cpus, &cpus)) {
                void_log("[ts2extender] guest threads use CPU %d", cpu);
                return;
            }
            break;
        }
    }
    void_log("[ts2extender] could not set the guest CPU affinity");
}"""
new = """static void limit_to_one_cpu(void)
{
#if defined(__APPLE__)
    /* iOS owns thread placement; do not request Linux CPU affinity. */
    void_log("[ts2extender] CPU affinity is managed by iOS");
#else
    cpu_set_t cpus;
    if (!sched_getaffinity(0, sizeof cpus, &cpus)) {
        for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
            if (!CPU_ISSET(cpu, &cpus)) continue;
            CPU_ZERO(&cpus);
            CPU_SET(cpu, &cpus);
            if (!sched_setaffinity(0, sizeof cpus, &cpus)) {
                void_log("[ts2extender] guest threads use CPU %d", cpu);
                return;
            }
            break;
        }
    }
    void_log("[ts2extender] could not set the guest CPU affinity");
#endif
}"""
if extender.count(old) != 1:
    raise SystemExit("sims2_extender.c: expected exactly one CPU affinity helper")
extender_path.write_text(extender.replace(old, new, 1), encoding="utf-8", newline="\n")
changes.append("Disable TS2 Extender's optional Linux CPU-affinity pinning on Apple")

# The testingCheats boolProp sampler is platform-neutral guest work. The
# pinned upstream calls it only on Android; enable the same sampler on iOS.
touch_path = root / "android/host/sims2_touch.c"
touch = touch_path.read_text(encoding="utf-8")
old_testing = """#ifdef __ANDROID__
    if (s2_touch_context() & (S2_TOUCH_TOWN | S2_TOUCH_LIVE | S2_TOUCH_BUY | S2_TOUCH_BUILD))
        s2_cheats_sample_testing();
#endif"""
new_testing = """if (s2_touch_context() & (S2_TOUCH_TOWN | S2_TOUCH_LIVE | S2_TOUCH_BUY | S2_TOUCH_BUILD))
        s2_cheats_sample_testing();"""
if old_testing in touch:
    touch = touch.replace(old_testing, new_testing, 1)
    touch_path.write_text(touch, encoding="utf-8", newline="\n")
    changes.append("Run the original testingCheats guest boolProp sampler on iOS gameplay contexts as well as Android")
elif "s2_cheats_sample_testing();" not in touch:
    raise SystemExit("sims2_touch.c: expected testing-cheats sampler call not found")

# Platform-neutral cheat catalog ABI for UIKit. Keep JNI wrappers below intact.
cheat_path = root / "android/host/sims2_cheats.c"
cheat = cheat_path.read_text(encoding="utf-8")
if "uint64_t s2_cheats_request_utf8(const char *command)" not in cheat:
    cheat += """

/* Non-JNI owner API used by UIKit. Rows are copied while holding cheat_lock;
 * callers never retain pointers into the native registry. */
uint64_t s2_cheats_request_utf8(const char *command) { return cheat_request(command); }
uint64_t s2_cheats_status_native(unsigned serial) { return cheat_status(serial); }
void s2_cheats_cancel_native(void) { cheat_cancel(); }
int s2_cheats_testing_enabled_native(void) { return atomic_load(&testing_cheats) != 0; }
int s2_cheats_rows_native(unsigned serial, unsigned *count)
{
    if (count) *count = 0;
    pthread_mutex_lock(&cheat_lock);
    int ready = serial == cheat_serial && cheat_state == CHEAT_DONE &&
        cheat_result == S2_SLIDER_CHANGED && !*cheat_command;
    if (ready && count) *count = cheat_count;
    pthread_mutex_unlock(&cheat_lock);
    return ready;
}
int s2_cheats_row_native(unsigned serial, unsigned index, char *out, size_t capacity)
{
    if (!out || !capacity) return 0;
    out[0] = 0;
    pthread_mutex_lock(&cheat_lock);
    int ok = serial == cheat_serial && cheat_state == CHEAT_DONE &&
        cheat_result == S2_SLIDER_CHANGED && !*cheat_command &&
        index < cheat_count && cheat_rows[index];
    if (ok) {
        size_t length = strlen(cheat_rows[index]);
        if (length >= capacity) ok = 0;
        else memcpy(out, cheat_rows[index], length + 1);
    }
    pthread_mutex_unlock(&cheat_lock);
    return ok;
}
"""
cheat_path.write_text(cheat, encoding="utf-8", newline="\n")
changes.append("Expose copied-row, serial-checked platform-neutral C ABI for UIKit cheat catalog without changing Android JNI")

cheat_header = root / "android/host/sims2_cheats.h"
header = cheat_header.read_text(encoding="utf-8")
if "s2_cheats_request_utf8" not in header:
    header = header.replace("#include <stdint.h>", "#include <stdint.h>\n#include <stddef.h>")
    header = header.replace("#endif", """/* Platform-neutral UI-owner API; row text is copied into caller storage. */
uint64_t s2_cheats_request_utf8(const char *command);
uint64_t s2_cheats_status_native(unsigned serial);
void s2_cheats_cancel_native(void);
int s2_cheats_testing_enabled_native(void);
int s2_cheats_rows_native(unsigned serial, unsigned *count);
int s2_cheats_row_native(unsigned serial, unsigned index, char *out, size_t capacity);
#endif""")
    cheat_header.write_text(header, encoding="utf-8", newline="\n")

# Checked guest-memory transfers use a gate plus a per-thread page cache.
# The gate prevents VM writers from changing mappings/protections while a fast
# access is in flight; cached metadata avoids a mutex and page-table walk on the
# common single-page path. Cross-page accesses retain the exact slow validator.
access_anchor = """static int range_access(uint32_t address, uint32_t size, int write)
{
    if (!size) return 1;
    uint64_t end = (uint64_t)address + size;
    if (end > 0x100000000ull) return 0;
    for (uint32_t p = address >> 12; p <= (uint32_t)((end - 1) >> 12); ++p) {
        if (page_state[p] != ST_COMMIT) return 0;
        int prot = host_prot(page_protect[p]);
        if (!(prot & PROT_READ) || (write && !(prot & PROT_WRITE))) return 0;
    }
    return 1;
}

int void_vm_readable(uint32_t address, uint32_t size) { return range_access(address, size, 0); }
int void_vm_writable(uint32_t address, uint32_t size) { return range_access(address, size, 1); }"""
access_anchor_041 = """static int range_access(uint32_t address, uint32_t size, int write)
{
    if (!size) return 1;
    uint64_t end = (uint64_t)address + size;
    if (end > 0x100000000ull) return 0;
    for (uint32_t p = address >> 12; p <= (uint32_t)((end - 1) >> 12); ++p) {
        if (page_state[p] != ST_COMMIT) return 0;
        int prot = host_prot(page_protect[p]);
        if (!(prot & PROT_READ) || (write && !(prot & PROT_WRITE))) return 0;
    }
    return 1;
}

/* The caller already checked accessibility of this aligned word. */
int void_vm_snapshot_safe(uint32_t address)
{
    uint32_t page = address >> 12;
    return page_state[page] == ST_COMMIT && !alloc_file_backed[page_alloc[page]];
}

int void_vm_readable(uint32_t address, uint32_t size) { return range_access(address, size, 0); }
int void_vm_writable(uint32_t address, uint32_t size) { return range_access(address, size, 1); }"""

access_addition = """static int range_access(uint32_t address, uint32_t size, int write)
{
    if (!size) return 1;
    uint64_t end = (uint64_t)address + size;
    if (end > 0x100000000ull) return 0;
    for (uint32_t p = address >> 12; p <= (uint32_t)((end - 1) >> 12); ++p) {
        if (page_state[p] != ST_COMMIT) return 0;
        int prot = host_prot(page_protect[p]);
        if (!(prot & PROT_READ) || (write && !(prot & PROT_WRITE))) return 0;
    }
    return 1;
}

static int vm_cached_range_access(uint32_t address, uint32_t size, int write)
{
    if (!size) return 1;
    uint64_t end = (uint64_t)address + size;
    if (end > 0x100000000ull) return 0;
    uint32_t page = address >> 12;
    if (((end - 1) >> 12) != page) return range_access(address, size, write);

    uint64_t epoch = atomic_load_explicit(&vm_access_epoch, memory_order_acquire);
    vm_access_cache_entry *entry = &vm_access_cache[page & 63u];
    if (entry->page != page || entry->epoch != epoch) {
        entry->state = page_state[page];
        entry->protect = page_protect[page];
        entry->page = page;
        entry->epoch = epoch;
    }
    if (entry->state != ST_COMMIT) return 0;
    int prot = host_prot(entry->protect);
    return (prot & PROT_READ) && (!write || (prot & PROT_WRITE));
}

static int vm_range_checked(uint32_t address, uint32_t size, int write)
{
    if (!vm_access_enter()) {
        pthread_mutex_lock(&vm_lock);
        int ok = range_access(address, size, write);
        pthread_mutex_unlock(&vm_lock);
        return ok;
    }
    int ok = vm_cached_range_access(address, size, write);
    vm_access_leave();
    return ok;
}

int void_vm_readable(uint32_t address, uint32_t size) { return vm_range_checked(address, size, 0); }
int void_vm_writable(uint32_t address, uint32_t size) { return vm_range_checked(address, size, 1); }

int void_vm_read_checked(uint32_t address, void *out, uint32_t size)
{
    if (!size) return 1;
    if (!out) return 0;
    if (!vm_access_enter()) {
        pthread_mutex_lock(&vm_lock);
        int ok = range_access(address, size, 0);
        if (ok) memcpy(out, GPTR(address), size);
        pthread_mutex_unlock(&vm_lock);
        return ok;
    }
    int ok = vm_cached_range_access(address, size, 0);
    if (ok) memcpy(out, GPTR(address), size);
    vm_access_leave();
    return ok;
}

int void_vm_write_checked(uint32_t address, const void *data, uint32_t size)
{
    if (!size) return 1;
    if (!data) return 0;
    if (!vm_access_enter()) {
        pthread_mutex_lock(&vm_lock);
        int ok = range_access(address, size, 1);
        if (ok) memcpy(GPTR(address), data, size);
        pthread_mutex_unlock(&vm_lock);
        return ok;
    }
    int ok = vm_cached_range_access(address, size, 1);
    if (ok) memcpy(GPTR(address), data, size);
    vm_access_leave();
    return ok;
}

int void_vm_move_checked(uint32_t destination, uint32_t source, uint32_t size)
{
    if (!size) return 1;
    if (!vm_access_enter()) {
        pthread_mutex_lock(&vm_lock);
        int ok = range_access(source, size, 0) && range_access(destination, size, 1);
        if (ok) memmove(GPTR(destination), GPTR(source), size);
        pthread_mutex_unlock(&vm_lock);
        return ok;
    }
    int ok = vm_cached_range_access(source, size, 0) &&
        vm_cached_range_access(destination, size, 1);
    if (ok) memmove(GPTR(destination), GPTR(source), size);
    vm_access_leave();
    return ok;
}

int void_vm_fill_checked(uint32_t destination, int value, uint32_t size)
{
    if (!size) return 1;
    if (!vm_access_enter()) {
        pthread_mutex_lock(&vm_lock);
        int ok = range_access(destination, size, 1);
        if (ok) memset(GPTR(destination), value, size);
        pthread_mutex_unlock(&vm_lock);
        return ok;
    }
    int ok = vm_cached_range_access(destination, size, 1);
    if (ok) memset(GPTR(destination), value, size);
    vm_access_leave();
    return ok;
}"""
snapshot_helper = """/* The caller already checked accessibility of this aligned word. */
int void_vm_snapshot_safe(uint32_t address)
{
    uint32_t page = address >> 12;
    return page_state[page] == ST_COMMIT && !alloc_file_backed[page_alloc[page]];
}"""

access_addition_041 = access_addition.replace(
    "static int vm_cached_range_access",
    snapshot_helper + "\n\nstatic int vm_cached_range_access",
    1,
)
if source.count(access_anchor) == 1:
    source = source.replace(access_anchor, access_addition, 1)
elif source.count(access_anchor_041) == 1:
    source = source.replace(access_anchor_041, access_addition_041, 1)
else:
    raise SystemExit("memory.c: expected 0.4-dev or 0.4.1-dev guest-memory query block")
changes.append("Replace per-guest-access VM mutex/page-table walks with a gate-protected thread-local page cache; VM writers drain readers and invalidate caches by epoch")

host_path = root / "android/host/host.h"
host = host_path.read_text(encoding="utf-8")
host_anchor = """int void_vm_readable(uint32_t address, uint32_t size);
int void_vm_find(const uint8_t *pattern, uint32_t length, uint32_t *hits, int max);"""
host_addition = """int void_vm_readable(uint32_t address, uint32_t size);
/* Exact guest-page checked transfers; validate + transfer are serialized
 * against VM protection, decommit, release and file-map changes. */
int void_vm_read_checked(uint32_t address, void *out, uint32_t size);
int void_vm_write_checked(uint32_t address, const void *data, uint32_t size);
int void_vm_move_checked(uint32_t destination, uint32_t source, uint32_t size);
int void_vm_fill_checked(uint32_t destination, int value, uint32_t size);
int void_vm_find(const uint8_t *pattern, uint32_t length, uint32_t *hits, int max);"""
if host.count(host_anchor) != 1:
    raise SystemExit("host.h: expected exact VM query declaration anchor")
host = host.replace(host_anchor, host_addition, 1)
host_path.write_text(host, encoding="utf-8", newline="\n")
changes.append("Declare checked guest-memory transfer API for host runtime and generated-code integration")


# Scalar guest-memory operand accessors. Fail closed with the exact guest VA,
# width, direction and lifted instruction address when metadata denies access.
access_impl_anchor = """int void_vm_fill_checked(uint32_t destination, int value, uint32_t size)
{
    if (!size) return 1;
    if (!vm_access_enter()) {
        pthread_mutex_lock(&vm_lock);
        int ok = range_access(destination, size, 1);
        if (ok) memset(GPTR(destination), value, size);
        pthread_mutex_unlock(&vm_lock);
        return ok;
    }
    int ok = vm_cached_range_access(destination, size, 1);
    if (ok) memset(GPTR(destination), value, size);
    vm_access_leave();
    return ok;
}"""
access_impl_addition = access_impl_anchor + """

_Noreturn void void_guest_memory_fault(uint32_t pc, uint32_t address,
                                       uint32_t width, int write)
{
    void_fatal("[guest memory] %s fault pc=%08X va=%08X width=%u",
               write ? "write" : "read", pc, address, width);
}

uint64_t void_guest_load(uint32_t address, uint32_t width, uint32_t pc)
{
    uint64_t value = 0;
    if ((width != 1 && width != 2 && width != 4 && width != 8) ||
        !void_vm_read_checked(address, &value, width))
        void_guest_memory_fault(pc, address, width, 0);
    return value;
}

void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc)
{
    if ((width != 1 && width != 2 && width != 4 && width != 8) ||
        !void_vm_write_checked(address, &value, width))
        void_guest_memory_fault(pc, address, width, 1);
}"""
if source.count(access_impl_anchor) != 1:
    raise SystemExit("memory.c: checked fill implementation anchor changed")
source = source.replace(access_impl_anchor, access_impl_addition, 1)
changes.append("Add fail-closed scalar guest load/store accessors with PC, VA, width and direction diagnostics")

host_scalar_anchor = """int void_vm_fill_checked(uint32_t destination, int value, uint32_t size);
int void_vm_find"""
host_scalar_addition = """int void_vm_fill_checked(uint32_t destination, int value, uint32_t size);
uint64_t void_guest_load(uint32_t address, uint32_t width, uint32_t pc);
void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);
_Noreturn void void_guest_memory_fault(uint32_t pc, uint32_t address, uint32_t width, int write);
int void_vm_find"""
if host.count(host_scalar_anchor) != 1:
    raise SystemExit("host.h: scalar accessor declaration anchor changed")
host = host.replace(host_scalar_anchor, host_scalar_addition, 1)
host_path.write_text(host, encoding="utf-8", newline="\n")
changes.append("Declare fail-closed scalar guest-memory accessors")


# Route ordinary lifted x86 scalar memory operands through checked transfers.
# This deliberately leaves string/SSE/x87 special emitters for separate passes.
lift_path = root / "tools/liftlib.py"
lift = lift_path.read_text(encoding="utf-8")
class_anchor = """class CheckedLifter(Lifter):
    def _make_condition(self, mnemonic):"""
class_replacement = """class CheckedLifter(Lifter):
    def _fmt_mem_read(self, mem, size: int) -> str:
        addr = self._fmt_mem_addr(mem)
        pc = getattr(self, "_guest_access_pc", 0)
        return f"void_guest_load({addr}, {size}u, 0x{pc:08X}u)"

    def _fmt_mem_write(self, mem, size: int, value: str) -> str:
        addr = self._fmt_mem_addr(mem)
        pc = getattr(self, "_guest_access_pc", 0)
        if size == 1:
            value = f"(uint8_t)({value})"
        elif size == 2:
            value = f"(uint16_t)({value})"
        elif size == 4:
            value = f"(uint32_t)({value})"
        elif size == 8:
            value = f"(uint64_t)({value})"
        else:
            return f'void_lift_trap(0x{pc:08X}u, "unsupported scalar guest store width {size}");'
        return f"void_guest_store({addr}, (uint64_t)({value}), {size}u, 0x{pc:08X}u)"

    def _make_condition(self, mnemonic):"""
if lift.count(class_anchor) != 1:
    raise SystemExit("liftlib.py: CheckedLifter class anchor changed")
lift = lift.replace(class_anchor, class_replacement, 1)
insn_anchor = """    def lift_instruction(self, instruction):
        mnemonic = instruction.mnemonic.split()[-1]"""
insn_replacement = """    def lift_instruction(self, instruction):
        self._guest_access_pc = instruction.address & 0xFFFFFFFF
        mnemonic = instruction.mnemonic.split()[-1]"""
if lift.count(insn_anchor) != 1:
    raise SystemExit("liftlib.py: CheckedLifter instruction anchor changed")
lift = lift.replace(insn_anchor, insn_replacement, 1)
lift_path.write_text(lift, encoding="utf-8", newline="\n")
changes.append("Route generic lifted scalar memory operands through checked guest load/store helpers; unsupported stores trap")


# Convert the project's custom control-flow and REP-MOVS emitters too; these
# bypass the vendor's generic operand formatter.
custom_anchor = """        if self.computed_ret and not self.dos and mnemonic in ("ret", "retn"):
            # Pop the real guest target and the callee-cleanup bytes before
            # dispatching. Only the synthetic return marker returns straight to C.
            cleanup = (instruction.operands[0].imm & 0xFFFF) if instruction.operands else 0
            return [f"{{ uint32_t _rt = MEM32(esp); esp += {4 + cleanup}; RECOMP_FLAGS_OUT(); "
                    f"if (_rt != RECOMP_RETADDR) RECOMP_RET_JUMP(_rt); return; }} "
                    f"/* 0x{instruction.address:08X}: {instruction.mnemonic} {instruction.op_str} */"]"""
custom_replacement = """        if self.computed_ret and not self.dos and mnemonic in ("ret", "retn"):
            # Checked stack read; the stack pointer update occurs only after it succeeds.
            cleanup = (instruction.operands[0].imm & 0xFFFF) if instruction.operands else 0
            return [f"{{ uint32_t _rt = (uint32_t)void_guest_load(esp, 4u, 0x{instruction.address:08X}u); esp += {4 + cleanup}; RECOMP_FLAGS_OUT(); "
                    f"if (_rt != RECOMP_RETADDR) RECOMP_RET_JUMP(_rt); return; }} "
                    f"/* 0x{instruction.address:08X}: {instruction.mnemonic} {instruction.op_str} */"]"""
if lift.count(custom_anchor) != 1:
    raise SystemExit("liftlib.py: computed-ret custom emitter anchor changed")
lift = lift.replace(custom_anchor, custom_replacement, 1)
rep_anchor = """                return [f"while (ecx) {{ MEM{size * 8}(edi) = MEM{size * 8}(esi); "
                        f"esi += _df * {size}; edi += _df * {size}; --ecx; }} "
                        f"/* 0x{instruction.address:08X}: {instruction.mnemonic} {instruction.op_str} */"]"""
rep_replacement = """                return [f"while (ecx) {{ uint64_t _v = void_guest_load(esi, {size}u, 0x{instruction.address:08X}u); "
                        f"void_guest_store(edi, _v, {size}u, 0x{instruction.address:08X}u); "
                        f"esi += _df * {size}; edi += _df * {size}; --ecx; }} "
                        f"/* 0x{instruction.address:08X}: {instruction.mnemonic} {instruction.op_str} */"]"""
if lift.count(rep_anchor) != 1:
    raise SystemExit("liftlib.py: custom REP MOVS emitter anchor changed")
lift = lift.replace(rep_anchor, rep_replacement, 1)
lift_path.write_text(lift, encoding="utf-8", newline="\n")
changes.append("Route custom computed-RET stack reads and sequential REP-MOVS elements through checked guest transfers")


# The pinned runtime stack macros bypass the operand formatter. Route them
# through checked transfers as well; macro call sites currently lack a lifted
# PC parameter, so diagnostics use PC=0 until stack lowering is instruction-aware.
runtime_types_path = root / "android/runtime/recomp_types.h"
runtime_types = runtime_types_path.read_text(encoding="utf-8")
guest_base_anchor = """#ifndef VOID_GUEST_BASE
#define VOID_GUEST_BASE 0x2000000000ull
#endif"""
guest_base_replacement = """#ifndef VOID_GUEST_BASE
#if defined(VOID_IOS_APP)
/* 32 GiB: below the iOS arm64 user VM ceiling, with room for the 4 GiB span. */
#define VOID_GUEST_BASE 0x0000000800000000ull
#else
#define VOID_GUEST_BASE 0x2000000000ull
#endif
#endif"""
if runtime_types.count(guest_base_anchor) != 1:
    raise SystemExit("recomp_types.h: expected one default ARM64 guest base")
runtime_types = runtime_types.replace(guest_base_anchor, guest_base_replacement, 1)
base_guard_anchor = """#define VOID_GUEST_SEGMENTED 0
#elif defined(__arm__)"""
base_guard_replacement = """#define VOID_GUEST_SEGMENTED 0
#if defined(VOID_IOS_APP) && ((VOID_GUEST_BASE + VOID_GUEST_SPAN) > 0x0000000FC0000000ull)
#error "iOS ARM64 guest window exceeds the supported user VM range"
#endif
#elif defined(__arm__)"""
if runtime_types.count(base_guard_anchor) != 1:
    raise SystemExit("recomp_types.h: guest base range guard anchor changed")
runtime_types = runtime_types.replace(base_guard_anchor, base_guard_replacement, 1)
pointer_macro_anchor = """/* Equal to VOID_GUEST_BASE once the window is reserved; kept for code that
 * still reads it. Generated code does not: ADDR folds the constant. */
extern VOID_HIDDEN ptrdiff_t g_mem_base;

#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE)
/* Host pointer <-> guest VA for host code. */
#define GPTR(va)     ((void *)ADDR(va))
#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)VOID_GUEST_BASE))"""
pointer_macro_replacement = """/* Actual host base of the guest window. iOS selects this at runtime because
 * fixed virtual addresses are not stable across iOS process layouts. */
extern VOID_HIDDEN ptrdiff_t g_mem_base;

/* Keep constant-folded guest addressing on other targets. */
#if defined(VOID_IOS_APP)
#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)g_mem_base)
#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)g_mem_base))
#else
#define ADDR(va)     ((uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE)
#define GVA(p)       ((uint32_t)((uintptr_t)(p) - (uintptr_t)VOID_GUEST_BASE))
#endif
/* Host pointer <-> guest VA for host code. */
#define GPTR(va)     ((void *)ADDR(va))"""
if runtime_types.count(pointer_macro_anchor) != 1:
    raise SystemExit("recomp_types.h: expected one fixed-base ADDR/GPTR/GVA block")
runtime_types = runtime_types.replace(pointer_macro_anchor, pointer_macro_replacement, 1)
changes.append("Use the runtime-selected base in iOS ADDR/GPTR/GVA while retaining constant-folded addressing elsewhere")
changes.append("Keep the guest VA ceiling guard; resolve the iOS host base dynamically at startup")
proto_anchor = """#include <stdint.h>"""
proto_addition = """#include <stdint.h>
/* iOS checked guest accessors: declarations must precede every inline helper. */
uint64_t void_guest_load(uint32_t address, uint32_t width, uint32_t pc);
void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);
void void_guest_read_bytes(uint32_t address, void *out, uint32_t size, uint32_t pc);
void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc);
void void_guest_fill_bytes(uint32_t address, int value, uint32_t size, uint32_t pc);"""
if runtime_types.count(proto_anchor) != 1:
    raise SystemExit("recomp_types.h: guest memory macro anchor changed")
runtime_types = runtime_types.replace(proto_anchor, proto_addition, 1)
replacements = [
    ("    MEM32(sp) = _pv; \\", "    void_guest_store((sp), (uint64_t)_pv, 4u, 0); \\"),
    ("    uint32_t _v = MEM32(sp); \\", "    uint32_t _v = (uint32_t)void_guest_load((sp), 4u, 0); \\"),
    ("    uint32_t v = MEM32(*sp);", "    uint32_t v = (uint32_t)void_guest_load(*sp, 4u, 0);"),
    ("    MEM16(sp) = _pv; \\", "    void_guest_store((sp), (uint64_t)_pv, 2u, 0); \\"),
    ("    uint16_t v = MEM16(*sp);", "    uint16_t v = (uint16_t)void_guest_load(*sp, 2u, 0);"),
]
for old, new in replacements:
    if runtime_types.count(old) != 1:
        raise SystemExit("recomp_types.h: expected exactly one stack macro fragment: " + old)
    runtime_types = runtime_types.replace(old, new, 1)
runtime_types_path.write_text(runtime_types, encoding="utf-8", newline="\n")

core_path = root / "android/host/core.c"
core = core_path.read_text(encoding="utf-8")
core_base_anchor = "VOID_HIDDEN ptrdiff_t g_mem_base = (ptrdiff_t)VOID_GUEST_BASE;"
core_base_replacement = """#if defined(VOID_IOS_APP)
VOID_HIDDEN ptrdiff_t g_mem_base;
#else
VOID_HIDDEN ptrdiff_t g_mem_base = (ptrdiff_t)VOID_GUEST_BASE;
#endif"""
if core.count(core_base_anchor) != 1:
    raise SystemExit("core.c: expected one initial guest memory base definition")
core = core.replace(core_base_anchor, core_base_replacement, 1)
core_path.write_text(core, encoding="utf-8", newline="\n")
changes.append("Initialize the iOS guest base only after XNU selects the reserved host range")
changes.append("Route PUSH32/POP32_VAL/PUSH16/POP16_VAL and derived PUSHAD/POPAD stack transfers through checked guest accessors")


# Patch pcrecomp's indirect control-flow emitters, which bypass _fmt_read().
# The submodule is pinned by the repository; exact matches make drift fatal.
vendor_lift_path = root / "reference/pcrecomp/tools/lift/lift32.py"
vendor_lift = vendor_lift_path.read_text(encoding="utf-8")
vendor_replacements = [
    ('lines.append(f"PUSH32(esp, _seg_cs); RECOMP_ICALL(MEM32({addr})); {comment}")',
     'lines.append(f"PUSH32(esp, _seg_cs); RECOMP_ICALL((uint32_t){self._fmt_mem_read(ops[0].mem, 4)}); {comment}")'),
    ('lines.append(f"RECOMP_ICALL(MEM32({addr})); {comment}")',
     'lines.append(f"RECOMP_ICALL((uint32_t){self._fmt_mem_read(ops[0].mem, 4)}); {comment}")'),
    ('f"MEM32({self._fmt_mem_addr(ops[0].mem)})", comment))',
     'self._fmt_mem_read(ops[0].mem, 4), comment))'),
]
for old, new in vendor_replacements:
    if vendor_lift.count(old) != 1:
        raise SystemExit("pcrecomp lift32.py: indirect control-flow emitter anchor changed: " + old)
    vendor_lift = vendor_lift.replace(old, new, 1)

# POP r/m evaluates its effective destination after the stack value is popped.
# Sequence the operations to avoid both a non-assignable checked-load destination
# and unspecified C argument evaluation order for ESP-relative destinations.
pop_anchor = """                if _stack_bits(insn, ops[0]) == 16:
                    # _fmt_write keeps a 16-bit destination's upper half, for a
                    # register (SET_LO16) and for memory (MEM16) alike.
                    lines.append(f"{self._fmt_write(ops[0], 'POP16_VAL(esp)')}; {comment}")
                else:
                    lines.append(f"POP32(esp, {self._fmt_read(ops[0])}); {comment}")"""
pop_replacement = """                if _stack_bits(insn, ops[0]) == 16:
                    if ops[0].type == X86_OP_MEM:
                        lines.append(
                            f"{{ uint16_t _pop_value = (uint16_t)POP16_VAL(esp); "
                            f"{self._fmt_write(ops[0], '_pop_value')}; }} {comment}"
                        )
                    else:
                        lines.append(f"{self._fmt_write(ops[0], 'POP16_VAL(esp)')}; {comment}")
                else:
                    if ops[0].type == X86_OP_MEM:
                        lines.append(
                            f"{{ uint32_t _pop_value = POP32_VAL(esp); "
                            f"{self._fmt_write(ops[0], '_pop_value')}; }} {comment}"
                        )
                    else:
                        lines.append(f"POP32(esp, {self._fmt_read(ops[0])}); {comment}")"""
if vendor_lift.count(pop_anchor) != 1:
    raise SystemExit("pcrecomp lift32.py: POP r/m emitter anchor changed")
vendor_lift = vendor_lift.replace(pop_anchor, pop_replacement, 1)
vendor_lift_path.write_text(vendor_lift, encoding="utf-8", newline="\n")
changes.append("Sequence POP r/m memory destinations through checked stores after the stack pop")
changes.append("Route indirect CALL and computed JMP memory operands through CheckedLifter scalar accessors")


# The project-specific IAT-tail jump override also bypasses the vendor formatter.
iat_anchor = """return ["{ uint32_t _rt = MEM32(esp);",
                            f"  RECOMP_ITAIL(MEM32(0x{slot:08X}u));","""
iat_replacement = """return [f"{{ uint32_t _rt = (uint32_t)void_guest_load(esp, 4u, 0x{instruction.address:08X}u);",
                            f"  RECOMP_ITAIL((uint32_t)void_guest_load(0x{slot:08X}u, 4u, 0x{instruction.address:08X}u));","""
if lift.count(iat_anchor) != 1:
    raise SystemExit("liftlib.py: custom IAT-tail memory emitter anchor changed")
lift = lift.replace(iat_anchor, iat_replacement, 1)
lift_path.write_text(lift, encoding="utf-8", newline="\n")
changes.append("Route project-specific IAT tail-jump stack and slot reads through checked helpers")


# Replace vendor x87 raw guest-pointer casts and direct MEM reads/writes.
x87_replacements = [
    ('lines.append(f"fp_push(*(float*)&{val}); {comment}")',
     'addr = self._fmt_mem_addr(ops[0].mem)\n                        lines.append(f"{{ uint32_t _u = (uint32_t)void_guest_load({addr}, 4u, 0x{insn.address:08X}u); float _v; memcpy(&_v, &_u, 4); fp_push(_v); }} {comment}")'),
    ('lines.append(f"fp_push(*(double*)ADDR({addr})); {comment}")',
     'lines.append(f"{{ uint64_t _u = void_guest_load({addr}, 8u, 0x{insn.address:08X}u); double _v; memcpy(&_v, &_u, 8); fp_push(_v); }} {comment}")'),
    ('lines.append(f"fp_push(fp_ld80((const uint8_t*)ADDR({addr}))); {comment}")',
     'lines.append(f"fp_push(void_guest_fp_ld80({addr})); {comment}")'),
    ('lines.append(f"fp_push((double)(int16_t)MEM16({addr})); {comment}")',
     'lines.append(f"fp_push((double)(int16_t)void_guest_load({addr}, 2u, 0x{insn.address:08X}u)); {comment}")'),
    ('lines.append(f"fp_push((double)(int32_t)MEM32({addr})); {comment}")',
     'lines.append(f"fp_push((double)(int32_t)void_guest_load({addr}, 4u, 0x{insn.address:08X}u)); {comment}")'),
    ('lines.append(f"fp_push_i64((int64_t)MEM64({addr})); {comment}")',
     'lines.append(f"fp_push_i64((int64_t)void_guest_load({addr}, 8u, 0x{insn.address:08X}u)); {comment}")'),
    ('lines.append(f"{{ float _v = (float)fp_pop(); *(float*)ADDR({addr}) = _v; }} {comment}")',
     'lines.append(f"{{ float _v = (float)fp_pop(); uint32_t _u; memcpy(&_u, &_v, 4); void_guest_store({addr}, _u, 4u, 0x{insn.address:08X}u); }} {comment}")'),
    ('lines.append(f"{{ double _v = fp_pop(); *(double*)ADDR({addr}) = _v; }} {comment}")',
     'lines.append(f"{{ double _v = fp_pop(); uint64_t _u; memcpy(&_u, &_v, 8); void_guest_store({addr}, _u, 8u, 0x{insn.address:08X}u); }} {comment}")'),
    ('lines.append(f"fp_st80((uint8_t*)ADDR({addr}), fp_pop()); {comment}")',
     'lines.append(f"void_guest_fp_st80({addr}, fp_pop()); {comment}")'),
    ('lines.append(f"{{ float _v = (float)_st[0]; *(float*)ADDR({addr}) = _v; }} {comment}")',
     'lines.append(f"{{ float _v = (float)_st[0]; uint32_t _u; memcpy(&_u, &_v, 4); void_guest_store({addr}, _u, 4u, 0x{insn.address:08X}u); }} {comment}")'),
    ('lines.append(f"*(double*)ADDR({addr}) = _st[0]; {comment}")',
     'lines.append(f"{{ uint64_t _u; memcpy(&_u, &_st[0], 8); void_guest_store({addr}, _u, 8u, 0x{insn.address:08X}u); }} {comment}")'),
    ('lines.append(f"MEM16({addr}) = (int16_t)fp_to_int({src}); {comment}")',
     'lines.append(f"void_guest_store({addr}, (uint16_t)(int16_t)fp_to_int({src}), 2u, 0x{insn.address:08X}u); {comment}")'),
    ('lines.append(f"MEM32({addr}) = (uint32_t)(int32_t)fp_to_int({src}); {comment}")',
     'lines.append(f"void_guest_store({addr}, (uint32_t)(int32_t)fp_to_int({src}), 4u, 0x{insn.address:08X}u); {comment}")'),
]
for old, new in x87_replacements:
    if vendor_lift.count(old) != 1:
        raise SystemExit("pcrecomp lift32.py: x87 emitter anchor changed: " + old)
    vendor_lift = vendor_lift.replace(old, new, 1)
vendor_lift_path.write_text(vendor_lift, encoding="utf-8", newline="\n")
changes.append("Route x87 scalar and 80-bit guest loads/stores through checked accessors")


# Remaining scalar special cases bypass the generic operand formatter.
special_replacements = [
    ('expr = f"MEM32(0x{site:08X}u)"',
     'expr = f"void_guest_load(0x{site:08X}u, 4u, 0x{insn.address:08X}u)"'),
    ('a = f"MEM32({addr})"',
     'a = f"void_guest_load({addr}, 4u, 0x{insn.address:08X}u)"'),
    ('write = lambda v: f"MEM32({addr}) = {v}"',
     'write = lambda v: f"void_guest_store({addr}, (uint32_t)({v}), 4u, 0x{insn.address:08X}u)"'),
    ('lines.append(f"if (MEM32(esp) != RECOMP_RETADDR) {{ uint32_t _rt = MEM32(esp); esp += 4;"',
     'lines.append(f"if ((uint32_t)void_guest_load(esp, 4u, 0x{insn.address:08X}u) != RECOMP_RETADDR) {{ uint32_t _rt = (uint32_t)void_guest_load(esp, 4u, 0x{insn.address:08X}u); esp += 4;"'),
    ('lines.append(f"SET_LO8(eax, MEM8(ebx + LO8(eax))); {comment}")',
     'lines.append(f"SET_LO8(eax, (uint8_t)void_guest_load(ebx + LO8(eax), 1u, 0x{insn.address:08X}u)); {comment}")'),
    ('lines.append(f"recomp_set_seg({DOS_SEG_IDX[seg]}, MEM16({addr} + 4)); "',
     'lines.append(f"recomp_set_seg({DOS_SEG_IDX[seg]}, (uint16_t)void_guest_load({addr} + 4, 2u, 0x{insn.address:08X}u)); "'),
    ('f"{self._fmt_write(ops[0], f\'MEM32({addr})\')}; {comment}"',
     'f"{self._fmt_write(ops[0], f\'void_guest_load({addr}, 4u, 0x{insn.address:08X}u)\')}; {comment}"'),
    ('f"{self._fmt_write(ops[0], f\'MEM32({addr})\')}; "',
     'f"{self._fmt_write(ops[0], f\'void_guest_load({addr}, 4u, 0x{insn.address:08X}u)\')}; "'),
    ('f"_seg_{m[1:]} = MEM16({addr} + 4); {comment}"',
     'f"_seg_{m[1:]} = (uint16_t)void_guest_load({addr} + 4, 2u, 0x{insn.address:08X}u); {comment}"'),
    ('lines.append(f"_flag_a = eax; _flag_b = MEM32(edi); _flag_k = FK_CMP; "',
     'lines.append(f"_flag_a = eax; _flag_b = (uint32_t)void_guest_load(edi, 4u, 0x{insn.address:08X}u); _flag_k = FK_CMP; "'),
]
for old, new in special_replacements:
    if vendor_lift.count(old) != 1:
        raise SystemExit("pcrecomp lift32.py: special memory emitter anchor changed: " + old)
    vendor_lift = vendor_lift.replace(old, new, 1)
vendor_lift_path.write_text(vendor_lift, encoding="utf-8", newline="\n")
changes.append("Route bit-test, patch-site, RET, XLAT and far-pointer memory accesses through checked helpers")


x87_extra = [
    ('f"MEM64({addr}) = (uint64_t)_q; }} {comment}"',
     'f"void_guest_store({addr}, (uint64_t)_q, 8u, 0x{insn.address:08X}u); }} {comment}"'),
    ('f"(double)(int16_t)MEM16({addr})"',
     'f"(double)(int16_t)void_guest_load({addr}, 2u, 0x{insn.address:08X}u)"'),
    ('f"(double)(int32_t)MEM32({addr})"',
     'f"(double)(int32_t)void_guest_load({addr}, 4u, 0x{insn.address:08X}u)"'),
    ('lines.append(f"MEM16({addr}) = (uint16_t){sw}; {comment}")',
     'lines.append(f"void_guest_store({addr}, (uint16_t){sw}, 2u, 0x{insn.address:08X}u); {comment}")'),
    ('lines.append(f"MEM16({addr}) = _fpu_cw; {comment}")',
     'lines.append(f"void_guest_store({addr}, _fpu_cw, 2u, 0x{insn.address:08X}u); {comment}")'),
    ('lines.append(f"_fpu_cw = MEM16({addr}); {comment}")',
     'lines.append(f"_fpu_cw = (uint16_t)void_guest_load({addr}, 2u, 0x{insn.address:08X}u); {comment}")'),
]
for old, new in x87_extra:
    if vendor_lift.count(old) != 1:
        raise SystemExit("pcrecomp lift32.py: additional x87 emitter anchor changed: " + old)
    vendor_lift = vendor_lift.replace(old, new, 1)
vendor_lift_path.write_text(vendor_lift, encoding="utf-8", newline="\n")
changes.append("Route x87 qword integer, integer arithmetic, status/control word guest memory through checked accessors")


# Arbitrary-width checked byte transfers for SIMD and x87 80-bit operands.
byte_anchor = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc)
{
    if ((width != 1 && width != 2 && width != 4 && width != 8) ||
        !void_vm_write_checked(address, &value, width))
        void_guest_memory_fault(pc, address, width, 1);
}"""
byte_addition = byte_anchor + """

void void_guest_read_bytes(uint32_t address, void *out, uint32_t size, uint32_t pc)
{
    if (!size || !out || !void_vm_read_checked(address, out, size))
        void_guest_memory_fault(pc, address, size, 0);
}

void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc)
{
    if (!size || !data || !void_vm_write_checked(address, data, size))
        void_guest_memory_fault(pc, address, size, 1);
}"""
if source.count(byte_anchor) != 1:
    raise SystemExit("memory.c: scalar store anchor changed")
source = source.replace(byte_anchor, byte_addition, 1)
host_byte_anchor = """_Noreturn void void_guest_memory_fault(uint32_t pc, uint32_t address, uint32_t width, int write);
int void_vm_find"""
host_byte_addition = """_Noreturn void void_guest_memory_fault(uint32_t pc, uint32_t address, uint32_t width, int write);
void void_guest_read_bytes(uint32_t address, void *out, uint32_t size, uint32_t pc);
void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc);
int void_vm_find"""
if host.count(host_byte_anchor) != 1:
    raise SystemExit("host.h: byte accessor declaration anchor changed")
host = host.replace(host_byte_anchor, host_byte_addition, 1)
host_path.write_text(host, encoding="utf-8", newline="\n")
changes.append("Add checked arbitrary-width byte transfers for SIMD and x87 operands")


fill_anchor = """void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc)
{
    if (!size || !data || !void_vm_write_checked(address, data, size))
        void_guest_memory_fault(pc, address, size, 1);
}"""
fill_addition = fill_anchor + """

void void_guest_fill_bytes(uint32_t address, int value, uint32_t size, uint32_t pc)
{
    if (!size || !void_vm_fill_checked(address, value, size))
        void_guest_memory_fault(pc, address, size, 1);
}"""
if source.count(fill_anchor) != 1:
    raise SystemExit("memory.c: checked byte write anchor changed")
source = source.replace(fill_anchor, fill_addition, 1)
host_fill_anchor = """void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc);
int void_vm_find"""
host_fill_addition = """void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc);
void void_guest_fill_bytes(uint32_t address, int value, uint32_t size, uint32_t pc);
int void_vm_find"""
if host.count(host_fill_anchor) != 1:
    raise SystemExit("host.h: checked byte fill declaration anchor changed")
host = host.replace(host_fill_anchor, host_fill_addition, 1)
host_path.write_text(host, encoding="utf-8", newline="\n")
changes.append("Add checked arbitrary-width guest fill helper for x87 environment stores")

# SIMD's central 128-bit memory accessors use checked copies, not raw ADDR memcpy.
xmm_anchor = """static inline xmm_t xmm_ld(uint32_t a) { xmm_t v; memcpy(&v, (const void*)ADDR(a), 16); return v; }
static inline void  xmm_st(uint32_t a, xmm_t v) { memcpy((void*)ADDR(a), &v, 16); }"""
xmm_replacement = """static inline xmm_t xmm_ld(uint32_t a) { xmm_t v; void_guest_read_bytes(a, &v, 16, 0); return v; }
static inline void  xmm_st(uint32_t a, xmm_t v) { void_guest_write_bytes(a, &v, 16, 0); }"""
if runtime_types.count(xmm_anchor) != 1:
    raise SystemExit("recomp_types.h: xmm accessors changed")
runtime_types = runtime_types.replace(xmm_anchor, xmm_replacement, 1)
# x87 80-bit helpers are wrapped at the guest-VA boundary, keeping conversion code local.
fp_anchor = """static inline void fp_st80(uint8_t* p, double v) {"""
if runtime_types.count(fp_anchor) != 1:
    raise SystemExit("recomp_types.h: fp_st80 anchor changed")
fp_wrapper = """static inline double void_guest_fp_ld80(uint32_t a) {
    uint8_t b[10]; void_guest_read_bytes(a, b, 10, 0); return fp_ld80(b);
}
static inline void void_guest_fp_st80(uint32_t a, double v) {
    uint8_t b[10]; fp_st80(b, v); void_guest_write_bytes(a, b, 10, 0);
}

static inline void fp_st80(uint8_t* p, double v) {"""
# This wrapper must follow the fp_st80 definition, so add it before the CPUID section.
cpuid_anchor = """/* ============================================================
 * CPUID stub"""
if runtime_types.count(cpuid_anchor) != 1:
    raise SystemExit("recomp_types.h: CPUID section anchor changed")
runtime_types = runtime_types.replace(cpuid_anchor, fp_wrapper.split("\n\nstatic inline void fp_st80")[0] + "\n\n" + cpuid_anchor, 1)
runtime_types_path.write_text(runtime_types, encoding="utf-8", newline="\n")
changes.append("Route central XMM loads/stores through checked byte transfers and add checked x87 80-bit wrappers")


# Make the checked byte helpers visible to every generated C translation unit.
types_proto_anchor = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);"""
types_proto_addition = types_proto_anchor + """
void void_guest_read_bytes(uint32_t address, void *out, uint32_t size, uint32_t pc);
void void_guest_write_bytes(uint32_t address, const void *data, uint32_t size, uint32_t pc);
void void_guest_fill_bytes(uint32_t address, int value, uint32_t size, uint32_t pc);"""
if runtime_types.count(types_proto_anchor) != 1:
    raise SystemExit("recomp_types.h: checked scalar prototypes changed")
runtime_types = runtime_types.replace(types_proto_anchor, types_proto_addition, 1)
runtime_types_path.write_text(runtime_types, encoding="utf-8", newline="\n")
changes.append("Expose checked byte helper prototypes to generated C")

# Patch the project's SSE extension raw copies/fills.
sse_ext_path = root / "tools/sse_ext.py"
sse_ext = sse_ext_path.read_text(encoding="utf-8")
sse_replacements = [
    ('memcpy((void *)ADDR(_e), 0, 28)', 'void_guest_memory_fault(0, _e, 28, 1)'),
    ('memset((void *)ADDR(_e), 0, 28)', 'void_guest_fill_bytes(_e, 0, 28, 0)'),
    ('memcpy(_b, (const void *)ADDR({addr(s)}), {width})', 'void_guest_read_bytes({addr(s)}, _b, {width}, 0)'),
]
for old, new in sse_replacements:
    if old in sse_ext:
        sse_ext = sse_ext.replace(old, new)
sse_ext_path.write_text(sse_ext, encoding="utf-8", newline="\n")
changes.append("Replace project SSE extension raw guest copies/fills with checked byte operations")


# Replace every vendor string instruction lowering with element-at-a-time
# checked transfers. This preserves REP partial progress and DF semantics;
# bulk memcpy/memset cannot report an x86 mid-string access fault correctly.
string_lift_anchor = """    def lift_instruction(self, instruction):
        self._guest_access_pc = instruction.address & 0xFFFFFFFF
        mnemonic = instruction.mnemonic.split()[-1]"""
string_lift_replacement = """    def _lift_checked_string(self, instruction, mnemonic):
        base = mnemonic.split()[-1]
        prefixes = []
        ignored = (0x26, 0x2E, 0x36, 0x3E, 0x64, 0x65, 0x66, 0x67, 0xF0, 0xF2, 0xF3)
        opcode = 0
        for byte in instruction.bytes:
            if byte in ignored:
                prefixes.append(byte)
                continue
            opcode = byte
            break
        pc = instruction.address & 0xFFFFFFFF
        if base in ("movsb", "movsw", "movsd", "stosb", "stosw", "stosd", "lodsb", "lodsw", "lodsd"):
            expected = {"movsb": 0xA4, "movsw": 0xA5, "movsd": 0xA5,
                        "stosb": 0xAA, "stosw": 0xAB, "stosd": 0xAB,
                        "lodsb": 0xAC, "lodsw": 0xAD, "lodsd": 0xAD}[base]
            if opcode != expected:
                return None
            if any(p in (0x26, 0x2E, 0x36, 0x3E, 0x64, 0x65, 0x67, 0xF0) for p in prefixes):
                return [f'void_lift_trap(0x{pc:08X}u, "unsupported string segment/address/lock prefix");']
            width = {"b": 1, "w": 2, "d": 4}[base[-1]]
            rep = any(p in (0xF2, 0xF3) for p in prefixes)
            if base.startswith("movs"):
                body = (f"uint64_t _v = void_guest_load(esi, {width}u, 0x{pc:08X}u); "
                        f"void_guest_store(edi, _v, {width}u, 0x{pc:08X}u); "
                        f"esi += _df * {width}; edi += _df * {width};")
            elif base.startswith("stos"):
                body = (f"void_guest_store(edi, (uint64_t)eax, {width}u, 0x{pc:08X}u); "
                        f"edi += _df * {width};")
            else:
                if width == 1:
                    load = f"SET_LO8(eax, (uint8_t)void_guest_load(esi, 1u, 0x{pc:08X}u));"
                elif width == 2:
                    load = f"SET_LO16(eax, (uint16_t)void_guest_load(esi, 2u, 0x{pc:08X}u));"
                else:
                    load = f"eax = (uint32_t)void_guest_load(esi, 4u, 0x{pc:08X}u);"
                body = load + f" esi += _df * {width};"
            if rep:
                return [f"while (ecx) {{ {body} --ecx; }} /* 0x{pc:08X}: {instruction.mnemonic} {instruction.op_str} */"]
            return [f"{{ {body} }} /* 0x{pc:08X}: {instruction.mnemonic} {instruction.op_str} */"]

        cmp_base = Lifter._string_cmp_base(instruction, mnemonic)
        if cmp_base:
            if any(p in (0x26, 0x2E, 0x36, 0x3E, 0x64, 0x65, 0x67, 0xF0) for p in prefixes):
                return [f'void_lift_trap(0x{pc:08X}u, "unsupported string compare segment/address/lock prefix");']
            width = {"b": 1, "w": 2, "d": 4}[cmp_base[-1]]
            is_cmps = cmp_base.startswith("cmps")
            rep_equal = 0xF3 in prefixes or (len(mnemonic.split()) > 1 and mnemonic.split()[0] in ("rep", "repe", "repz"))
            rep_not_equal = 0xF2 in prefixes or (len(mnemonic.split()) > 1 and mnemonic.split()[0] in ("repne", "repnz"))
            rep = rep_equal or rep_not_equal
            if is_cmps:
                load = (f"uint32_t _a = (uint32_t)void_guest_load(esi, {width}u, 0x{pc:08X}u); "
                        f"uint32_t _b = (uint32_t)void_guest_load(edi, {width}u, 0x{pc:08X}u); "
                        f"esi += _df * {width}; edi += _df * {width};")
            else:
                acc = {1: "LO8(eax)", 2: "LO16(eax)", 4: "eax"}[width]
                load = (f"uint32_t _a = {acc}; "
                        f"uint32_t _b = (uint32_t)void_guest_load(edi, {width}u, 0x{pc:08X}u); "
                        f"edi += _df * {width};")
            compare = "_flag_a = _a; _flag_b = _b; _cf = (uint32_t)CMP_B(_a, _b); _flag_k = FK_CMP;"
            if rep:
                stop = "_a != _b" if rep_equal else "_a == _b"
                code = (f"if (ecx) {{ uint32_t _a = 0, _b = 0; "
                        f"while (ecx) {{ {load} {compare} --ecx; if ({stop}) break; }} }}")
                self._flag_state = None
            else:
                code = f"{{ {load} {compare} }}"
                self._flag_state = ("cmp", "_flag_a, _flag_b")
            self._flag_seq += 1
            return [code + f" /* 0x{pc:08X}: {instruction.mnemonic} {instruction.op_str} */"]
        return None

    def lift_instruction(self, instruction):
        self._guest_access_pc = instruction.address & 0xFFFFFFFF
        mnemonic = instruction.mnemonic.split()[-1]
        _checked_string = self._lift_checked_string(instruction, mnemonic)
        if _checked_string is not None:
            return _checked_string"""
if lift.count(string_lift_anchor) != 1:
    raise SystemExit("liftlib.py: CheckedLifter instruction anchor changed")
lift = lift.replace(string_lift_anchor, string_lift_replacement, 1)
lift_path.write_text(lift, encoding="utf-8", newline="\n")
changes.append("Route MOVS/STOS/LODS/CMPS/SCAS through checked per-element transfers preserving REP partial progress and DF")


# SSE/SSE2 has a separate formatter; route its lane and MXCSR accesses too.
sse_lift_path = root / "reference/pcrecomp/tools/lift/lift32_sse.py"
sse_lift = sse_lift_path.read_text(encoding="utf-8")
sse_anchor = """    if not is_sse(m, ops):
        return None

    def addr(op):"""
sse_replacement = """    if not is_sse(m, ops):
        return None
    pc = getattr(L, "_guest_access_pc", 0)

    def addr(op):"""
if sse_lift.count(sse_anchor) != 1:
    raise SystemExit("lift32_sse.py: lift_sse prologue anchor changed")
sse_lift = sse_lift.replace(sse_anchor, sse_replacement, 1)
sse_replacements = [
    ('return f"sse_f32(MEM32({a}))"', 'return f"sse_f32((uint32_t)void_guest_load({a}, 4u, 0x{pc:08X}u))"'),
    ('return f"sse_f64(MEM64({a}))"', 'return f"sse_f64(void_guest_load({a}, 8u, 0x{pc:08X}u))"'),
    ('return f"MEM{size * 8}({a})"', 'return f"void_guest_load({a}, {size}u, 0x{pc:08X}u)"'),
    ('return one(f"g_mxcsr = MEM32({addr(d)});")', 'return one(f"g_mxcsr = (uint32_t)void_guest_load({addr(d)}, 4u, 0x{pc:08X}u);")'),
    ('return one(f"MEM32({addr(d)}) = g_mxcsr;")', 'return one(f"void_guest_store({addr(d)}, g_mxcsr, 4u, 0x{pc:08X}u);")'),
    ('return one(f"_xmm[{di}].u64[{h}] = MEM64({addr(s)});")', 'return one(f"_xmm[{di}].u64[{h}] = void_guest_load({addr(s)}, 8u, 0x{pc:08X}u);")'),
    ('return one(f"MEM64({addr(d)}) = _xmm[{_xi(s)}].u64[{h}];")', 'return one(f"void_guest_store({addr(d)}, _xmm[{_xi(s)}].u64[{h}], 8u, 0x{pc:08X}u);")'),
]
for old, new in sse_replacements:
    if sse_lift.count(old) != 1:
        raise SystemExit("lift32_sse.py: memory emitter anchor changed: " + old)
    sse_lift = sse_lift.replace(old, new, 1)
# MOVSS/MOVSD used a dynamically selected MEM32/MEM64 lvalue instead of the
# scalar formatter above. Rewrite both memory directions through checked APIs.
mov_scalar_anchor = """    if m in ('movss', 'movsd') and len(ops) == 2:
        k = 'u32' if m == 'movss' else 'u64'
        mem = 'MEM32' if m == 'movss' else 'MEM64'
        if di is not None and _xi(s) is not None:
            return one(f"_xmm[{di}].{k}[0] = _xmm[{_xi(s)}].{k}[0];")
        if di is not None:
            return one(f"_xmm[{di}].u64[0] = {mem}({addr(s)}); _xmm[{di}].u64[1] = 0;")
        return one(f"{mem}({addr(d)}) = _xmm[{_xi(s)}].{k}[0];")"""
mov_scalar_replacement = """    if m in ('movss', 'movsd') and len(ops) == 2:
        k = 'u32' if m == 'movss' else 'u64'
        size = 4 if m == 'movss' else 8
        if di is not None and _xi(s) is not None:
            return one(f"_xmm[{di}].{k}[0] = _xmm[{_xi(s)}].{k}[0];")
        if di is not None:
            value = f"void_guest_load({addr(s)}, {size}u, 0x{pc:08X}u)"
            if size == 4:
                value = f"(uint32_t)({value})"
            return one(f"_xmm[{di}].u64[0] = {value}; _xmm[{di}].u64[1] = 0;")
        return one(f"void_guest_store({addr(d)}, (uint64_t)_xmm[{_xi(s)}].{k}[0], {size}u, 0x{pc:08X}u);")"""
if sse_lift.count(mov_scalar_anchor) != 1:
    raise SystemExit("lift32_sse.py: expected exactly one MOVSS/MOVSD dynamic memory emitter")
sse_lift = sse_lift.replace(mov_scalar_anchor, mov_scalar_replacement, 1)
changes.append("Route MOVSS/MOVSD memory source and destination through checked guest accessors")

sse_lift_path.write_text(sse_lift, encoding="utf-8", newline="\n")
changes.append("Route SSE/SSE2 lane, MXCSR and 64-bit move memory operands through checked guest accessors")

# Close remaining x87 integer arithmetic and qword-store paths.



# Complete project SSE-extension memory operands, including the x87 environment.
sse_ext_replacements = [
    ('return one(f"_fpu_cw = MEM16({addr(d)});")',
     'return one(f"_fpu_cw = (uint16_t)void_guest_load({addr(d)}, 2u, 0x{insn.address:08X}u);")'),
    ('f"{{ uint32_t _e = {a}; void_guest_fill_bytes(_e, 0, 28, 0); MEM16(_e) = _fpu_cw; "',
     'f"{{ uint32_t _e = {a}; void_guest_fill_bytes(_e, 0, 28, 0x{insn.address:08X}u); void_guest_store(_e, _fpu_cw, 2u, 0x{insn.address:08X}u); "'),
    ('f"MEM16(_e + 4) = (uint16_t)((_fp_top & 7) << 11); MEM16(_e + 8) = 0xFFFFu; }}"',
     'f"void_guest_store(_e + 4, (uint16_t)((_fp_top & 7) << 11), 2u, 0x{insn.address:08X}u); void_guest_store(_e + 8, 0xFFFFu, 2u, 0x{insn.address:08X}u); }}"'),
    ('f"{{ uint64_t _v = MEM64({addr(s)}); _xmm[{di}].u64[0] = _v; _xmm[{di}].u64[1] = _v; }}"',
     'f"{{ uint64_t _v = void_guest_load({addr(s)}, 8u, 0x{insn.address:08X}u); _xmm[{di}].u64[0] = _v; _xmm[{di}].u64[1] = _v; }}"'),
    ('f"{{ uint8_t _b[16]; void_guest_read_bytes({addr(s)}, _b, {width}, 0); "',
     'f"{{ uint8_t _b[16]; void_guest_read_bytes({addr(s)}, _b, {width}, 0x{insn.address:08X}u); "'),
    ('return one(f"MEM8({addr(d)}) = (uint8_t){value};")',
     'return one(f"void_guest_store({addr(d)}, (uint8_t){value}, 1u, 0x{insn.address:08X}u);")'),
    ('src = f"MEM8({addr(s)})" if (s.type == X86_OP_MEM and m == \'pinsrb\') else L._fmt_read(s)',
     'src = f"(uint8_t)void_guest_load({addr(s)}, 1u, 0x{insn.address:08X}u)" if (s.type == X86_OP_MEM and m == \'pinsrb\') else L._fmt_read(s)'),
    ('src = f"MEM16({addr(s)})" if s.type == X86_OP_MEM else L._fmt_read(s)',
     'src = f"(uint16_t)void_guest_load({addr(s)}, 2u, 0x{insn.address:08X}u)" if s.type == X86_OP_MEM else L._fmt_read(s)'),
]
for old, new in sse_ext_replacements:
    if sse_ext.count(old) != 1:
        raise SystemExit("sse_ext.py: memory emitter anchor changed: " + old)
    sse_ext = sse_ext.replace(old, new, 1)
sse_ext_path.write_text(sse_ext, encoding="utf-8", newline="\n")
changes.append("Route SSE extension, x87 environment, and packed-lane memory operands through checked transfers")


fisttp_old = """return one(f"MEM{bits}({addr(d)}) = (uint{bits}_t)sx_fisttp(fp_pop(), {bits});")"""
fisttp_new = """return one(f"void_guest_store({addr(d)}, (uint64_t)sx_fisttp(fp_pop(), {bits}), {bits // 8}u, 0x{insn.address:08X}u);")"""
if sse_ext.count(fisttp_old) != 1:
    raise SystemExit("sse_ext.py: FISTTP store anchor changed")
sse_ext = sse_ext.replace(fisttp_old, fisttp_new, 1)
sse_ext_path.write_text(sse_ext, encoding="utf-8", newline="\n")
changes.append("Route FISTTP memory stores through checked guest writes")

# MMX is an 8-byte guest access and has its own vendor formatter.
mmx_anchor = """    def _fmt_mem_read(self, mem, size: int) -> str:"""
mmx_replacement = """    def _mm_read(self, op) -> str:
        if op.type == X86_OP_MEM:
            return f"void_guest_load({self._fmt_mem_addr(op.mem)}, 8u, 0x{getattr(self, '_guest_access_pc', 0):08X}u)"
        return super()._mm_read(op)

    def _mm_write(self, op, value: str) -> str:
        if op.type == X86_OP_MEM:
            return f"void_guest_store({self._fmt_mem_addr(op.mem)}, (uint64_t)({value}), 8u, 0x{getattr(self, '_guest_access_pc', 0):08X}u)"
        return super()._mm_write(op, value)

    def _fmt_mem_read(self, mem, size: int) -> str:"""
if lift.count(mmx_anchor) != 1:
    raise SystemExit("liftlib.py: CheckedLifter formatter insertion point changed")
lift = lift.replace(mmx_anchor, mmx_replacement, 1)
lift_path.write_text(lift, encoding="utf-8", newline="\n")
changes.append("Route MMX memory operands through checked 64-bit accessors")


# x87 arithmetic source operands use a separate formatter from scalar operands.
fpu_anchor = """    def _mm_read(self, op) -> str:"""
fpu_replacement = """    def _fmt_fpu_src(self, ops) -> str:
        op = ops[0] if len(ops) == 1 else ops[1] if len(ops) > 1 else ops[0]
        if op.type == X86_OP_MEM:
            addr = self._fmt_mem_addr(op.mem)
            pc = getattr(self, "_guest_access_pc", 0)
            if op.size == 4:
                return f"(double)sse_f32((uint32_t)void_guest_load({addr}, 4u, 0x{pc:08X}u))"
            if op.size == 8:
                return f"sse_f64(void_guest_load({addr}, 8u, 0x{pc:08X}u))"
            return f"(double)(int32_t)void_guest_load({addr}, 4u, 0x{pc:08X}u)"
        return super()._fmt_fpu_src(ops)

    def _mm_read(self, op) -> str:"""
if lift.count(fpu_anchor) != 1:
    raise SystemExit("liftlib.py: x87 source formatter insertion anchor changed")
lift = lift.replace(fpu_anchor, fpu_replacement, 1)
lift_path.write_text(lift, encoding="utf-8", newline="\n")
changes.append("Route x87 arithmetic source operands through checked scalar reads")

# The normal-map native fast path is optional. If this game's lifted
# D3DX instruction layout differs from the pinned fast-path fingerprint,
# preserve the original lifted loop instead of aborting source generation.
build_android_path = root / "tools/build_android.py"
build_android = build_android_path.read_text(encoding="utf-8")
normal_map_guard = '        raise ValueError("D3DXComputeNormalMap pixel loop layout changed")'
if build_android.count(normal_map_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one normal-map pixel layout guard")
build_android = build_android.replace(
    normal_map_guard,
    '        return text  # Optional fast path: preserve the original lifted loop when layout differs.',
    1,
)
thumbnail_loop_anchor = '                for call, wrapper in calls.items():'
if build_android.count(thumbnail_loop_anchor) != 1:
    raise SystemExit("build_android.py: expected exactly one thumbnail wrapper loop")
build_android = build_android.replace(
    thumbnail_loop_anchor,
    '                original_thumbnail_text = text\n' + thumbnail_loop_anchor,
    1,
)
thumbnail_guard = '                        raise ValueError("thumbnail call site changed: " + str(call))'
if build_android.count(thumbnail_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one thumbnail call-site guard")
build_android = build_android.replace(
    thumbnail_guard,
    '                        text = original_thumbnail_text; break  # Optional preview deferral: keep original call sites when layout differs.',
    1,
)
changes.append("Preserve original thumbnail call sites atomically when optional preview deferral fingerprints differ")
ucp_block = r"""                    if text.count(call) != 1:
                        raise ValueError("expected one UCP floor button call")
                    before = b"    const uint32_t toolbar = esi, old_floor = MEM32(toolbar + 0x34);\n"
                    after = b"\n    if (MEM32(toolbar + 0x34) != old_floor) s2_touch_note_floor_button();"
                    text = b"void s2_touch_note_floor_button(void);\n" + text.replace(
                        call, before + call + after, 1)"""
if build_android.count(ucp_block) != 1:
    raise SystemExit("build_android.py: expected exactly one UCP floor callback patch block")
ucp_replacement = r"""                    if text.count(call) == 1:
                        before = b"    const uint32_t toolbar = esi, old_floor = MEM32(toolbar + 0x34);\n"
                        after = b"\n    if (MEM32(toolbar + 0x34) != old_floor) s2_touch_note_floor_button();"
                        text = b"void s2_touch_note_floor_button(void);\n" + text.replace(
                            call, before + call + after, 1)
                    # If the lifted call-site differs, keep the original toolbar code."""
build_android = build_android.replace(ucp_block, ucp_replacement, 1)
changes.append("Make the optional touch floor-button notification conditional on its exact lifted call-site fingerprint")

pie_menu_guard = '        raise ValueError(f"{name}: expected two pie-menu map value loads")'
if build_android.count(pie_menu_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one pie-menu layout guard")
build_android = build_android.replace(
    pie_menu_guard,
    '        return text  # Optional null-site tweak: preserve original lifted code when its layout differs.',
    1,
)
neighborhood_guard = '            raise ValueError("expected one absent neighborhood-flythrough default")'
if build_android.count(neighborhood_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one neighborhood-flythrough layout guard")
build_android = build_android.replace(
    neighborhood_guard,
    '            return text  # Optional default tweak: preserve upstream behavior when the lifted layout differs.',
    1,
)
height_guard = '        raise ValueError("D3DXComputeNormalMap height row layout changed")'
if build_android.count(height_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one normal-map height layout guard")
build_android = build_android.replace(
    height_guard,
    '        return text  # Optional fast path: preserve the original lifted loop when layout differs.',
    1,
)
save_quit_guard = '        raise ValueError(f"{name}: save/quit site changed")'
if build_android.count(save_quit_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one save/quit site guard")
build_android = build_android.replace(
    save_quit_guard,
    '        return text  # Optional save/quit integration: preserve original guest code when the lifted fingerprint differs.',
    1,
)
changes.append("Preserve original save/quit guest code when optional native integration fingerprints differ")

dot_crlf_anchor = '    crlf = b"\\r\\n" in text'
if build_android.count(dot_crlf_anchor) != 1:
    raise SystemExit("build_android.py: expected exactly one inline_dot newline probe")
build_android = build_android.replace(
    dot_crlf_anchor,
    '    original_text = text\n' + dot_crlf_anchor,
    1,
)
dot_hash_guard = '        raise ValueError("changed original dot leaf")'
if build_android.count(dot_hash_guard) != 1:
    raise SystemExit("build_android.py: expected exactly one dot-leaf fingerprint guard")
build_android = build_android.replace(
    dot_hash_guard,
    '        return original_text  # Optional PGO inline optimization: preserve original calls on fingerprint mismatch.',
    1,
)
changes.append("Fall back to original dot helper calls when the optional PGO inline leaf fingerprint differs")


# Some upstream post-lifter optimizations synthesize guest accesses after the
# CheckedLifter has already run. Route those reads through the same checked VM
# helpers; the prefetch itself remains a non-faulting hint.
prefetch_impl_anchor = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc)
{
    if ((width != 1 && width != 2 && width != 4 && width != 8) ||
        !void_vm_write_checked(address, &value, width))
        void_guest_memory_fault(pc, address, width, 1);
}"""
prefetch_impl_replacement = prefetch_impl_anchor + """

void void_guest_prefetch(uint32_t address, uint32_t pc)
{
    (void)pc;
    pthread_mutex_lock(&vm_lock);
    if (range_access(address, 1, 0))
        __builtin_prefetch(GPTR(address), 0, 3);
    pthread_mutex_unlock(&vm_lock);
}"""
if source.count(prefetch_impl_anchor) != 1:
    raise SystemExit("memory.c: guest prefetch implementation anchor changed")
source = source.replace(prefetch_impl_anchor, prefetch_impl_replacement, 1)

prefetch_host_anchor = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);
_Noreturn void void_guest_memory_fault"""
prefetch_host_replacement = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);
void void_guest_prefetch(uint32_t address, uint32_t pc);
_Noreturn void void_guest_memory_fault"""
if host.count(prefetch_host_anchor) != 1:
    raise SystemExit("host.h: guest prefetch declaration anchor changed")
host = host.replace(prefetch_host_anchor, prefetch_host_replacement, 1)
host_path.write_text(host, encoding="utf-8", newline="\n")

prefetch_types_anchor = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);
void void_guest_read_bytes"""
prefetch_types_replacement = """void void_guest_store(uint32_t address, uint64_t value, uint32_t width, uint32_t pc);
void void_guest_prefetch(uint32_t address, uint32_t pc);
void void_guest_read_bytes"""
if runtime_types.count(prefetch_types_anchor) != 1:
    raise SystemExit("recomp_types.h: guest prefetch declaration anchor changed")
runtime_types = runtime_types.replace(prefetch_types_anchor, prefetch_types_replacement, 1)
runtime_types_path.write_text(runtime_types, encoding="utf-8", newline="\n")

particle_helper_anchor = '''helper = b"""static inline __attribute__((always_inline)) void prefetch_particle(uint32_t node, uint32_t head)
{
    uint32_t next = MEM32(node);
    /* A non-sentinel successor is a live 12-byte node; only hint its payload. */
    if (next != head && next >= 0x10000u && next <= 0xFFFDFFF4u)
        __builtin_prefetch((const void *)ADDR(MEM32(next + 8)), 0, 3);
}

"""'''
particle_helper_replacement = '''helper = b"""static inline __attribute__((always_inline)) void prefetch_particle(uint32_t node, uint32_t head)
{
    uint32_t next = (uint32_t)void_guest_load(node, 4u, 0);
    /* A non-sentinel successor is a live 12-byte node; only hint its payload. */
    if (next != head && next >= 0x10000u && next <= 0xFFFDFFF4u) {
        uint32_t payload = (uint32_t)void_guest_load(next + 8u, 4u, 0);
        void_guest_prefetch(payload, 0);
    }
}

"""'''
if build_android.count(particle_helper_anchor) != 1:
    raise SystemExit("build_android.py: particle prefetch helper anchor changed")
build_android = build_android.replace(particle_helper_anchor, particle_helper_replacement, 1)

particle_head_sites = [
    ('b"MEM32(edi + 0x14)"',
     'b"(uint32_t)void_guest_load(edi + 0x14, 4u, 0)"'),
    ('b"MEM32(MEM32(MEM32(ebp - 0x30) + 0x74) + 0x14)"',
     'b"(uint32_t)void_guest_load((uint32_t)void_guest_load((uint32_t)void_guest_load(ebp - 0x30, 4u, 0) + 0x74, 4u, 0) + 0x14, 4u, 0)"'),
]
for old, new in particle_head_sites:
    if build_android.count(old) != 1:
        raise SystemExit("build_android.py: particle head expression anchor changed: " + old)
    build_android = build_android.replace(old, new, 1)

jump_table_anchor = 'return (b"{ uint32_t _jx = %s; _itail_tgt = (uint32_t)(MEM32(%s * 4 + 0x%08Xu)); "'
jump_table_replacement = 'return (b"{ uint32_t _jx = %s; _itail_tgt = (uint32_t)void_guest_load((uint32_t)(%s * 4u + 0x%08Xu), 4u, 0); "'
if build_android.count(jump_table_anchor) != 1:
    raise SystemExit("build_android.py: direct jump-table emitter anchor changed")
build_android = build_android.replace(jump_table_anchor, jump_table_replacement, 1)

# The upstream optimizer intentionally leaves very large jump tables on the
# address-switch path. That fallback still reads its guest table entry, so it
# must use a checked load as well. Also check tables for which no dense target
# list can be built.
large_jump_anchor = """        if len(labels) > 2000:
            # Bodies labelled at nearly every instruction (the CRT's memcpy
            # family: 112 tables, ~5,000 labels) took clang over ten minutes
            # with label tables; they keep the switch.
            continue"""
large_jump_replacement = """        if len(labels) > 2000:
            # Retain the existing address switch, but make each table read checked.
            def checked_table_jump(jump):
                register = jump.group(1)
                table = int(jump.group(2), 16) if jump.group(2) else (-int(jump.group(3), 16)) & 0xFFFFFFFF
                return (b"{ _itail_tgt = (uint32_t)void_guest_load((uint32_t)(%s * 4u + 0x%08Xu), 4u, 0); goto _ljump; }"
                        % (register, table))
            body = JUMP_TABLE.sub(checked_table_jump, body)
            parts += [text[pos:match.end()], body]
            pos = end.end()
            continue"""
if build_android.count(large_jump_anchor) != 1:
    raise SystemExit("build_android.py: large jump-table fallback anchor changed")
build_android = build_android.replace(large_jump_anchor, large_jump_replacement, 1)

no_targets_anchor = """            if not targets:
                return jump.group(0)"""
no_targets_replacement = """            if not targets:
                return (b"{ _itail_tgt = (uint32_t)void_guest_load((uint32_t)(%s * 4u + 0x%08Xu), 4u, 0); goto _ljump; }"
                        % (register, table))"""
if build_android.count(no_targets_anchor) != 1:
    raise SystemExit("build_android.py: empty jump-table target fallback anchor changed")
build_android = build_android.replace(no_targets_anchor, no_targets_replacement, 1)

if "uint32_t next = MEM32(node)" in build_android or "__builtin_prefetch((const void *)ADDR(MEM32(next + 8))" in build_android:
    raise SystemExit("build_android.py: unchecked particle prefetch emitter remains")
if 'MEM32(%s * 4 + 0x%08Xu)' in build_android or "return jump.group(0)" in build_android:
    raise SystemExit("build_android.py: unchecked direct jump-table emitter remains")
changes.append("Route post-lift particle prefetch and direct jump-table reads through checked guest-memory accessors")

build_android_path.write_text(build_android, encoding="utf-8", newline="\n")
changes.append("Fall back to the original lifted D3DX normal-map loop when optional native fast-path instruction fingerprints differ")

files_path = root / "android/host/files.c"
files_source = files_path.read_text(encoding="utf-8")
files_source, copyfile_changed = patch_copyfile_source(files_source)
if copyfile_changed:
    files_path.write_text(files_source, encoding="utf-8", newline="\n")
    changes.append("Release the guest machine during normal CopyFile host I/O and track in-flight neighborhood copies")
else:
    changes.append("Normal CopyFile host I/O already releases the guest machine")

path.write_text(source, encoding="utf-8", newline="\n")
report = {
    "scope": "ephemeral Darwin compatibility patch to the pinned upstream checkout; guest-window reservation and 16 KiB mapping behavior still require runtime validation",
    "upstream_files": ["android/host/memory.c", "android/host/host.h", "android/runtime/recomp_types.h", "tools/liftlib.py", "reference/pcrecomp/tools/lift/lift32.py", "reference/pcrecomp/tools/lift/lift32_sse.py", "tools/sse_ext.py", "android/host/pe.c", "android/host/threads.c", "android/host/registry.c", "android/host/iostat.c", "android/host/sims2_fast.c", "android/host/sims2_rgb24.c", "android/host/sims2_shims.c", "android/host/system.c", "android/host/zip_files.c", "android/host/audio.c", "android/host/files.c", "android/host/readcache.c", "android/host/sims2_extender.c"],
    "changes": changes,
    "host_page_size_policy": "preserve upstream host_page grouping; on iOS reserve a contiguous 4 GiB plus 64 KiB with vm_allocate(VM_FLAGS_ANYWHERE), align the guest base to 64 KiB, set the allocation VM_PROT_NONE, and use the runtime base for ADDR/GPTR/GVA and fault translation; validate MAP_FIXED subrange mapping and 16 KiB mprotect/mincore/madvise at runtime",
}
Path("ios-memory-patch-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
