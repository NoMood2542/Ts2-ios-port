#!/usr/bin/env python3
"""Fail-closed static checks for the Darwin ARM64 urgent-holder CPU sampler."""
from pathlib import Path

patch = Path("tools/ios_patch_upstream.py").read_text(encoding="utf-8")
host = Path("tools/ios_build_host_objects.py").read_text(encoding="utf-8")
build = Path("tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")

checks = {
    "Darwin ARM64 sampler state is defined in Apple branch": "static _Atomic int hold_sample_state, hold_sampler;" in patch and "#if defined(__aarch64__)" in patch,
    "Darwin ARM64 sampler uses pthread_kill": "pthread_kill(target, IOS_HOLD_SAMPLE_SIGNAL)" in patch,
    "Darwin ARM64 sampler uses SIGUSR2": "IOS_HOLD_SAMPLE_SIGNAL SIGUSR2" in patch,
    "Darwin ARM64 PC comes from ucontext": "uc->uc_mcontext->__ss.__pc" in patch,
    "Darwin ARM64 LR comes from x30": "uc->uc_mcontext->__ss.__x[30]" in patch,
    "Darwin ARM64 frame pointer comes from FP": "uc->uc_mcontext->__ss.__fp" in patch,
    "Darwin stack bounds use pthread APIs": "pthread_get_stackaddr_np(self)" in patch and "pthread_get_stacksize_np(self)" in patch,
    "Linux-only host TID sampler remains Apple-guarded": 'old_tid_store = "    atomic_store_explicit(&holder_host_tid, gettid(), memory_order_relaxed);"' in patch and 'threads = threads.replace(old_tid_store, "#if !defined(__APPLE__)' in patch,
    "sampler replacement ends before machine ticket-lock implementation": 'old_sampler_end = "static int park_ticket(uint64_t ticket)"' in patch and "threads = threads[:start] + replacement + threads[end:]" in patch,
    "host object build checks handler symbol": '"_ios_hold_sample_handler" in nm.stdout' in host,
    "host object build checks pthread_kill import": '"_pthread_kill" in undefined.stdout' in host,
    "full build runs Darwin profiler static gate": "python tools/check_ios_darwin_profiler.py" in build,
}
missing = [name for name, ok in checks.items() if not ok]
if missing:
    raise SystemExit("FAIL: " + "; ".join(missing))
print("PASS: Darwin ARM64 urgent-holder sampler patch and compile gates are wired")
