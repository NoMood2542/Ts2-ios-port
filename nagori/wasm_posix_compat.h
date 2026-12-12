#ifndef NAGORI_WASM_POSIX_COMPAT_H
#define NAGORI_WASM_POSIX_COMPAT_H
#ifdef __EMSCRIPTEN__
#include <pthread.h>
#include <sched.h>

/* Emscripten workers have no host CPU-affinity API. The upstream host code
 * still uses Linux cpu_set_t to choose/log core masks, so provide a small,
 * deterministic bitset implementation for those compile-time operations. */
#ifndef CPU_SETSIZE
#define CPU_SETSIZE 1024
typedef struct { unsigned long __bits[(CPU_SETSIZE + (8 * sizeof(unsigned long)) - 1) / (8 * sizeof(unsigned long))]; } cpu_set_t;
#define CPU_ZERO(set) do { \
    cpu_set_t *__cpu_set = (set); \
    for (unsigned int __i = 0; __i < sizeof(*__cpu_set) / sizeof(__cpu_set->__bits[0]); ++__i) __cpu_set->__bits[__i] = 0; \
} while (0)
#define CPU_SET(cpu, set) do { \
    unsigned int __cpu = (unsigned int)(cpu); \
    cpu_set_t *__cpu_set = (set); \
    if (__cpu < CPU_SETSIZE) __cpu_set->__bits[__cpu / (8 * sizeof(unsigned long))] |= 1ul << (__cpu % (8 * sizeof(unsigned long))); \
} while (0)
#define CPU_ISSET(cpu, set) ( \
    (unsigned int)(cpu) < CPU_SETSIZE && \
    ((((const cpu_set_t *)(set))->__bits[(unsigned int)(cpu) / (8 * sizeof(unsigned long))] >> ((unsigned int)(cpu) % (8 * sizeof(unsigned long))) & 1ul) != 0))
#define CPU_COUNT(set) nagori_cpu_count((const cpu_set_t *)(set))
static inline int nagori_cpu_count(const cpu_set_t *set)
{
    int count = 0;
    for (unsigned int i = 0; i < sizeof(set->__bits) / sizeof(set->__bits[0]); ++i)
        count += __builtin_popcountl(set->__bits[i]);
    return count;
}

/* sched_getaffinity must be an expression in upstream if-conditions, while
 * CPU_ZERO/CPU_SET are statement macros. Keep their use inside this helper. */
static inline int nagori_sched_getaffinity(int pid, unsigned long size, cpu_set_t *set)
{
    (void)pid;
    (void)size;
    CPU_ZERO(set);
    CPU_SET(0, set);
    return 0;
}
#endif

/* Browser workers have no CPU-affinity controls. Report a deterministic
 * one-CPU mask and treat affinity requests as advisory no-ops. */
#define pthread_setname_np(thread, name) ((void)(thread), (void)(name), 0)
#define sched_setaffinity(pid, size, set) ((void)(pid), (void)(size), (void)(set), 0)
#define sched_getaffinity(pid, size, set) nagori_sched_getaffinity((pid), (size), (set))
#define __sched_cpucount(size, set) ((void)(size), (void)(set), 1)
#endif
#endif
