#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>

/* Targeted runtime instrumentation for guest cleanup function 0xA0933FEA.
 * Hot-path work is limited to function entry/exit, callback boundaries, and
 * one progress update per 256 linked-list nodes. No per-node logging or I/O. */
#define S2_CLEANUP_DIAG_SLOTS 128u
#define S2_CLEANUP_DIAG_FRAMES 8u
#define S2_CLEANUP_ACTIVE_SLOTS 16u

typedef struct {
    uint64_t started_ns, callback_started_ns, callback_ns, helper_started_ns;
    uint32_t object, caller, call_site, iterations, callbacks, pending_callback, pending_helper;
} s2_cleanup_diag_frame;

typedef struct {
    _Atomic uint32_t va;
    _Atomic uint64_t calls, ns, max_ns;
} s2_cleanup_diag_key;

static _Thread_local s2_cleanup_diag_frame s2_cleanup_frames[S2_CLEANUP_DIAG_FRAMES];
static _Thread_local unsigned s2_cleanup_depth;
static _Thread_local unsigned s2_cleanup_dropped_depth;
static s2_cleanup_diag_key s2_cleanup_callers[S2_CLEANUP_DIAG_SLOTS];
static s2_cleanup_diag_key s2_cleanup_callsites[S2_CLEANUP_DIAG_SLOTS];
static s2_cleanup_diag_key s2_cleanup_callbacks[S2_CLEANUP_DIAG_SLOTS];
static s2_cleanup_diag_key s2_cleanup_helpers[S2_CLEANUP_DIAG_SLOTS];

static _Atomic uint64_t s2_cleanup_calls, s2_cleanup_ns, s2_cleanup_max_ns;
static _Atomic uint64_t s2_cleanup_iterations, s2_cleanup_callback_calls, s2_cleanup_callback_ns;
static _Atomic uint64_t s2_cleanup_helper_calls, s2_cleanup_helper_ns;
static _Atomic uint64_t s2_cleanup_reasons[3], s2_cleanup_frame_overflow;
static _Atomic uint64_t s2_cleanup_key_overflow;
typedef struct {
    _Atomic int state; /* 0=free, 2=claimed/writing, 1=published */
    _Atomic uint64_t sequence; /* even=stable, odd=writer updating */
    _Atomic uint32_t object, caller, call_site, iterations;
    _Atomic uint32_t callback, helper, depth;
    _Atomic uint64_t started_ns, callback_started_ns, helper_started_ns;
} s2_cleanup_active_slot;

static s2_cleanup_active_slot s2_cleanup_active_slots[S2_CLEANUP_ACTIVE_SLOTS];
static _Thread_local int s2_cleanup_active_slot_index = -1;
static _Thread_local uint32_t s2_cleanup_pending_caller, s2_cleanup_pending_call_site;
static _Atomic uint64_t s2_cleanup_active_slot_overflow;

static void s2_cleanup_max_update(_Atomic uint64_t *slot, uint64_t value)
{
    uint64_t old = atomic_load_explicit(slot, memory_order_relaxed);
    while (old < value && !atomic_compare_exchange_weak_explicit(
        slot, &old, value, memory_order_relaxed, memory_order_relaxed)) {}
}

static void s2_cleanup_key_record(s2_cleanup_diag_key *table, uint32_t va, uint64_t ns)
{
    if (!va) return;
    uint32_t first = va % S2_CLEANUP_DIAG_SLOTS;
    for (uint32_t n = 0; n < S2_CLEANUP_DIAG_SLOTS; ++n) {
        s2_cleanup_diag_key *row = &table[(first + n) % S2_CLEANUP_DIAG_SLOTS];
        uint32_t found = atomic_load_explicit(&row->va, memory_order_acquire);
        if (found == 0) {
            uint32_t empty = 0;
            if (atomic_compare_exchange_strong_explicit(
                    &row->va, &empty, va, memory_order_release, memory_order_relaxed)) {
                found = va;
            } else {
                found = empty;
            }
        }
        if (found == va) {
            atomic_fetch_add_explicit(&row->calls, 1, memory_order_relaxed);
            atomic_fetch_add_explicit(&row->ns, ns, memory_order_relaxed);
            s2_cleanup_max_update(&row->max_ns, ns);
            return;
        }
    }
    /* Preserve evidence that the fixed attribution table could not retain a VA. */
    atomic_fetch_add_explicit(&s2_cleanup_key_overflow, 1, memory_order_relaxed);
}

static int s2_cleanup_claim_active_slot(void)
{
    if (s2_cleanup_active_slot_index >= 0) return s2_cleanup_active_slot_index;
    if (s2_cleanup_active_slot_index == -2) return -1;
    for (unsigned i = 0; i < S2_CLEANUP_ACTIVE_SLOTS; ++i) {
        int expected = 0;
        if (atomic_compare_exchange_strong_explicit(
                &s2_cleanup_active_slots[i].state, &expected, 2,
                memory_order_acq_rel, memory_order_relaxed)) {
            s2_cleanup_active_slot_index = (int)i;
            return (int)i;
        }
    }
    s2_cleanup_active_slot_index = -2;
    atomic_fetch_add_explicit(&s2_cleanup_active_slot_overflow, 1, memory_order_relaxed);
    return -1;
}

static void s2_cleanup_publish_active(void)
{
    if (!s2_cleanup_depth) {
        if (s2_cleanup_active_slot_index >= 0) {
            s2_cleanup_active_slot *slot =
                &s2_cleanup_active_slots[(unsigned)s2_cleanup_active_slot_index];
            atomic_store_explicit(&slot->state, 0, memory_order_release);
        }
        /* Reset both a released slot and the per-thread "no slot" sentinel. */
        s2_cleanup_active_slot_index = -1;
        return;
    }
    int index = s2_cleanup_claim_active_slot();
    if (index < 0) return;
    s2_cleanup_active_slot *slot = &s2_cleanup_active_slots[(unsigned)index];
    const s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth - 1];
    atomic_fetch_add_explicit(&slot->sequence, 1, memory_order_acq_rel);
    atomic_store_explicit(&slot->object, f->object, memory_order_relaxed);
    atomic_store_explicit(&slot->caller, f->caller, memory_order_relaxed);
    atomic_store_explicit(&slot->call_site, f->call_site, memory_order_relaxed);
    atomic_store_explicit(&slot->iterations, f->iterations, memory_order_relaxed);
    atomic_store_explicit(&slot->callback, f->pending_callback, memory_order_relaxed);
    atomic_store_explicit(&slot->helper, f->pending_helper, memory_order_relaxed);
    atomic_store_explicit(&slot->depth, s2_cleanup_depth, memory_order_relaxed);
    atomic_store_explicit(&slot->started_ns, f->started_ns, memory_order_relaxed);
    atomic_store_explicit(&slot->callback_started_ns, f->callback_started_ns, memory_order_relaxed);
    atomic_store_explicit(&slot->helper_started_ns, f->helper_started_ns, memory_order_relaxed);
    atomic_fetch_add_explicit(&slot->sequence, 1, memory_order_release);
    atomic_store_explicit(&slot->state, 1, memory_order_release);
}

void s2_cleanup_diag_set_caller(uint32_t caller, uint32_t call_site)
{
    s2_cleanup_pending_caller = caller;
    s2_cleanup_pending_call_site = call_site;
}

void s2_cleanup_diag_enter(uint32_t object)
{
    uint32_t caller = s2_cleanup_pending_caller;
    uint32_t call_site = s2_cleanup_pending_call_site;
    s2_cleanup_pending_caller = 0;
    s2_cleanup_pending_call_site = 0;
    if (s2_cleanup_dropped_depth) {
        ++s2_cleanup_dropped_depth;
        return;
    }
    if (s2_cleanup_depth >= S2_CLEANUP_DIAG_FRAMES) {
        s2_cleanup_dropped_depth = 1;
        atomic_fetch_add_explicit(&s2_cleanup_frame_overflow, 1, memory_order_relaxed);
        return;
    }
    s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth++];
    memset(f, 0, sizeof *f);
    f->started_ns = void_stat_now();
    f->object = object;
    f->caller = caller;
    f->call_site = call_site;
    s2_cleanup_publish_active();
}

void s2_cleanup_diag_progress(uint32_t iterations)
{
    if (s2_cleanup_dropped_depth || !s2_cleanup_depth) return;
    s2_cleanup_frames[s2_cleanup_depth - 1].iterations = iterations;
    s2_cleanup_publish_active();
}

void s2_cleanup_diag_callback_begin(uint32_t target)
{
    if (s2_cleanup_dropped_depth || !s2_cleanup_depth) return;
    s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth - 1];
    f->pending_callback = target;
    f->callback_started_ns = void_stat_now();
    s2_cleanup_publish_active();
}

void s2_cleanup_diag_callback_end(uint32_t target)
{
    if (s2_cleanup_dropped_depth || !s2_cleanup_depth) return;
    s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth - 1];
    if (f->pending_callback == target && f->callback_started_ns) {
        uint64_t elapsed = void_stat_now() - f->callback_started_ns;
        s2_cleanup_key_record(s2_cleanup_callbacks, target, elapsed);
        atomic_fetch_add_explicit(&s2_cleanup_callback_calls, 1, memory_order_relaxed);
        atomic_fetch_add_explicit(&s2_cleanup_callback_ns, elapsed, memory_order_relaxed);
        ++f->callbacks;
        f->callback_ns += elapsed;
    }
    f->pending_callback = 0;
    f->callback_started_ns = 0;
    s2_cleanup_publish_active();
}

void s2_cleanup_diag_helper_begin(uint32_t target)
{
    if (s2_cleanup_dropped_depth || !s2_cleanup_depth) return;
    s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth - 1];
    f->pending_helper = target;
    f->helper_started_ns = void_stat_now();
    s2_cleanup_publish_active();
}

void s2_cleanup_diag_helper_end(uint32_t target)
{
    if (s2_cleanup_dropped_depth || !s2_cleanup_depth) return;
    s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth - 1];
    if (f->pending_helper == target && f->helper_started_ns) {
        uint64_t elapsed = void_stat_now() - f->helper_started_ns;
        s2_cleanup_key_record(s2_cleanup_helpers, target, elapsed);
        atomic_fetch_add_explicit(&s2_cleanup_helper_calls, 1, memory_order_relaxed);
        atomic_fetch_add_explicit(&s2_cleanup_helper_ns, elapsed, memory_order_relaxed);
    }
    f->pending_helper = 0;
    f->helper_started_ns = 0;
    s2_cleanup_publish_active();
}

void s2_cleanup_diag_exit(uint32_t reason, uint32_t iterations)
{
    if (s2_cleanup_dropped_depth) {
        --s2_cleanup_dropped_depth;
        return;
    }
    if (!s2_cleanup_depth) return;
    s2_cleanup_diag_frame *f = &s2_cleanup_frames[s2_cleanup_depth - 1];
    uint64_t elapsed = void_stat_now() - f->started_ns;
    f->iterations = iterations;
    atomic_fetch_add_explicit(&s2_cleanup_calls, 1, memory_order_relaxed);
    atomic_fetch_add_explicit(&s2_cleanup_ns, elapsed, memory_order_relaxed);
    atomic_fetch_add_explicit(&s2_cleanup_iterations, iterations, memory_order_relaxed);
    s2_cleanup_max_update(&s2_cleanup_max_ns, elapsed);
    if (reason < 3u) atomic_fetch_add_explicit(&s2_cleanup_reasons[reason], 1, memory_order_relaxed);
    s2_cleanup_key_record(s2_cleanup_callers, f->caller, elapsed);
    s2_cleanup_key_record(s2_cleanup_callsites, f->call_site, elapsed);
    --s2_cleanup_depth;
    s2_cleanup_publish_active();
}

typedef struct {
    uint32_t va;
    uint64_t calls, ns, max_ns;
} s2_cleanup_diag_top;

static void s2_cleanup_report_keys(s2_cleanup_diag_key *table, const char *label)
{
    s2_cleanup_diag_top top[4] = {{0}};
    for (uint32_t i = 0; i < S2_CLEANUP_DIAG_SLOTS; ++i) {
        s2_cleanup_diag_key *row = &table[i];
        s2_cleanup_diag_top item = {
            atomic_load_explicit(&row->va, memory_order_relaxed),
            atomic_exchange_explicit(&row->calls, 0, memory_order_relaxed),
            atomic_exchange_explicit(&row->ns, 0, memory_order_relaxed),
            atomic_exchange_explicit(&row->max_ns, 0, memory_order_relaxed),
        };
        if (!item.va || !item.calls) continue;
        for (unsigned k = 0; k < 4; ++k) {
            if (item.ns > top[k].ns) {
                for (unsigned move = 3; move > k; --move) top[move] = top[move - 1];
                top[k] = item;
                break;
            }
        }
    }
    char line[640];
    size_t at = (size_t)snprintf(line, sizeof line, "[s2-cleanup] %s", label);
    for (unsigned i = 0; i < 4 && at < sizeof line; ++i) {
        if (!top[i].calls) continue;
        at += (size_t)snprintf(line + at, sizeof line - at,
            " 0x%08X=%llu/%.2fms(max %.2f)",
            top[i].va, (unsigned long long)top[i].calls,
            (double)top[i].ns / 1e6, (double)top[i].max_ns / 1e6);
    }
    if (at > strlen(label) + 18u) void_log("%s", line);
}

static void s2_cleanup_diag_report(void)
{
    uint64_t calls = atomic_exchange_explicit(&s2_cleanup_calls, 0, memory_order_relaxed);
    uint64_t total_ns = atomic_exchange_explicit(&s2_cleanup_ns, 0, memory_order_relaxed);
    uint64_t max_ns = atomic_exchange_explicit(&s2_cleanup_max_ns, 0, memory_order_relaxed);
    uint64_t iterations = atomic_exchange_explicit(&s2_cleanup_iterations, 0, memory_order_relaxed);
    uint64_t callback_calls = atomic_exchange_explicit(&s2_cleanup_callback_calls, 0, memory_order_relaxed);
    uint64_t callback_ns = atomic_exchange_explicit(&s2_cleanup_callback_ns, 0, memory_order_relaxed);
    uint64_t helper_calls = atomic_exchange_explicit(&s2_cleanup_helper_calls, 0, memory_order_relaxed);
    uint64_t helper_ns = atomic_exchange_explicit(&s2_cleanup_helper_ns, 0, memory_order_relaxed);
    uint64_t retained = atomic_exchange_explicit(&s2_cleanup_reasons[0], 0, memory_order_relaxed);
    uint64_t self_reference = atomic_exchange_explicit(&s2_cleanup_reasons[1], 0, memory_order_relaxed);
    uint64_t released = atomic_exchange_explicit(&s2_cleanup_reasons[2], 0, memory_order_relaxed);
    uint64_t overflow = atomic_exchange_explicit(&s2_cleanup_frame_overflow, 0, memory_order_relaxed);
    uint64_t key_overflow = atomic_exchange_explicit(&s2_cleanup_key_overflow, 0, memory_order_relaxed);
    if (calls || callback_calls || helper_calls || overflow || key_overflow) {
        void_log("[s2-cleanup] 2s calls=%llu total=%.2fms avg=%.3fms max=%.2fms loops=%llu callbacks=%llu callback_total=%.2fms helpers=%llu helper_total=%.2fms exits(ref-retained/self-guard/full-cleanup)=%llu/%llu/%llu nested-overflow=%llu key-overflow=%llu",
            (unsigned long long)calls, (double)total_ns / 1e6,
            calls ? (double)total_ns / (double)calls / 1e6 : 0.0,
            (double)max_ns / 1e6, (unsigned long long)iterations,
            (unsigned long long)callback_calls, (double)callback_ns / 1e6,
            (unsigned long long)helper_calls, (double)helper_ns / 1e6,
            (unsigned long long)retained, (unsigned long long)self_reference,
            (unsigned long long)released, (unsigned long long)overflow,
            (unsigned long long)key_overflow);
        s2_cleanup_report_keys(s2_cleanup_callers, "callers:");
        s2_cleanup_report_keys(s2_cleanup_callsites, "guest call sites:");
        s2_cleanup_report_keys(s2_cleanup_callbacks, "callback targets:");
        s2_cleanup_report_keys(s2_cleanup_helpers, "direct cleanup helpers:");
    }

    uint64_t active_slot_overflow = atomic_exchange_explicit(
        &s2_cleanup_active_slot_overflow, 0, memory_order_relaxed);
    if (active_slot_overflow) {
        void_log("[s2-cleanup] active-slot-overflow=%llu",
            (unsigned long long)active_slot_overflow);
    }
    for (unsigned i = 0; i < S2_CLEANUP_ACTIVE_SLOTS; ++i) {
        s2_cleanup_active_slot *slot = &s2_cleanup_active_slots[i];
        if (atomic_load_explicit(&slot->state, memory_order_acquire) != 1) continue;
        uint64_t sequence_before = atomic_load_explicit(&slot->sequence, memory_order_acquire);
        if (sequence_before & 1u) continue;
        uint64_t now = void_stat_now();
        uint64_t started = atomic_load_explicit(&slot->started_ns, memory_order_relaxed);
        uint32_t object = atomic_load_explicit(&slot->object, memory_order_relaxed);
        uint32_t caller = atomic_load_explicit(&slot->caller, memory_order_relaxed);
        uint32_t call_site = atomic_load_explicit(&slot->call_site, memory_order_relaxed);
        uint32_t loops = atomic_load_explicit(&slot->iterations, memory_order_relaxed);
        uint32_t callback = atomic_load_explicit(&slot->callback, memory_order_relaxed);
        uint32_t depth = atomic_load_explicit(&slot->depth, memory_order_relaxed);
        uint64_t callback_started = atomic_load_explicit(&slot->callback_started_ns, memory_order_relaxed);
        uint32_t helper = atomic_load_explicit(&slot->helper, memory_order_relaxed);
        uint64_t helper_started = atomic_load_explicit(&slot->helper_started_ns, memory_order_relaxed);
        uint64_t elapsed = started && now >= started ? now - started : 0;
        uint64_t sequence_after = atomic_load_explicit(&slot->sequence, memory_order_acquire);
        if (sequence_before != sequence_after || (sequence_after & 1u) ||
            atomic_load_explicit(&slot->state, memory_order_acquire) != 1) continue;
        if (elapsed >= 250000000ull) {
            uint64_t callback_elapsed = callback_started && now >= callback_started ? now - callback_started : 0;
            uint64_t helper_elapsed = helper_started && now >= helper_started ? now - helper_started : 0;
            uint32_t current_guest = __atomic_load_n(&g_cur_func, __ATOMIC_RELAXED);
            void_log("[s2-cleanup] ACTIVE %.0fms object=0x%08X caller=0x%08X call_site=0x%08X loops>=%u callback=0x%08X callback_ms=%.1f helper=0x%08X helper_ms=%.1f g_cur_func_snapshot=0x%08X depth=%u slot=%u",
                (double)elapsed / 1e6, object, caller, call_site, loops, callback,
                (double)callback_elapsed / 1e6, helper, (double)helper_elapsed / 1e6, current_guest, depth, i);
        }
    }
}

