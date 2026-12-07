#!/usr/bin/env python3
"""Fail-closed static checks for the Darwin ARM64 on-demand holder diagnostic."""
from pathlib import Path

patch = Path("tools/ios_patch_upstream.py").read_text(encoding="utf-8")
host = Path("tools/ios_build_host_objects.py").read_text(encoding="utf-8")
slice_tuning = Path("tools/ios_main_slice_tuning.py").read_text(encoding="utf-8")
build = Path("tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")

checks = {
    "Darwin ARM64 on-demand holder sampler is defined": "static _Atomic int hold_sample_state, hold_sampler;" in patch and "#if defined(__aarch64__)" in patch,
    "holder sampler uses pthread_kill": "pthread_kill(target, IOS_HOLD_SAMPLE_SIGNAL)" in patch,
    "holder sampler uses SIGUSR2": "IOS_HOLD_SAMPLE_SIGNAL SIGUSR2" in patch,
    "holder sampler reads interrupted ARM64 PC": "uc->uc_mcontext->__ss.__pc" in patch and "ios_hold_pc" in patch,
    "holder sampler reads ARM64 LR": "uc->uc_mcontext->__ss.__x[30]" in patch,
    "holder sampler reads ARM64 frame pointer": "uc->uc_mcontext->__ss.__fp" in patch,
    "Darwin stack bounds use pthread APIs": "pthread_get_stackaddr_np(self)" in patch and "pthread_get_stacksize_np(self)" in patch,
    "Linux-only host TID sampler remains Apple-guarded": 'old_tid_store = "    atomic_store_explicit(&holder_host_tid, gettid(), memory_order_relaxed);"' in patch and 'threads = threads.replace(old_tid_store, "#if !defined(__APPLE__)' in patch,
    "sampler replacement ends before machine ticket-lock implementation": 'old_sampler_end = "static int park_ticket(uint64_t ticket)"' in patch and "threads = threads[:start] + replacement + threads[end:]" in patch,
    "host object build checks on-demand handler symbol": '"_ios_hold_sample_handler" in nm.stdout' in host,
    "host object build checks pthread_kill import": '"_pthread_kill" in undefined.stdout' in host,
    "full build runs Darwin holder-diagnostic static gate": "python tools/check_ios_darwin_profiler.py" in build,
    "periodic CPU sampler is absent": "ios_cpu_sample_worker" not in patch and "ios_cpu_sample_start" not in slice_tuning,
    "no SIGUSR1 sampling path remains": "SIGUSR1" not in patch,
}
missing = [name for name, ok] of Object.entries(checks).filter(([, ok]) => !ok).map(([name]) => name);
if (missing.length) throw new Error("FAIL: " + missing.join("; "));
print("PASS: on-demand Darwin ARM64 holder diagnostics compile; periodic CPU sampling is disabled");
