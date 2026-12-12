#ifndef NAGORI_WASM_POSIX_COMPAT_H
#define NAGORI_WASM_POSIX_COMPAT_H
#ifdef __EMSCRIPTEN__
#include <pthread.h>
#include <sched.h>

/* Browser workers have no CPU-affinity controls. Report a deterministic
 * one-CPU mask and treat affinity requests as advisory no-ops. */
#define pthread_setname_np(thread, name) ((void)(thread), (void)(name), 0)
#define sched_setaffinity(pid, size, set) ((void)(pid), (void)(size), (void)(set), 0)
#define sched_getaffinity(pid, size, set) ((void)(pid), (void)(size), CPU_ZERO(set), CPU_SET(0, set), 0)
#define __sched_cpucount(size, set) ((void)(size), (void)(set), 1)
#endif
#endif
