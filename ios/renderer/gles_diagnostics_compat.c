/*
 * iOS compatibility boundary for Android's GLES-only diagnostic API.
 *
 * The iOS build intentionally does not compile the Android EGL/GLES renderer;
 * it uses the native Vulkan/MoltenVK renderer instead. Upstream host code still
 * references these two GLES diagnostics when producing generic GPU/memory
 * reports, so provide the platform-correct empty snapshot here.
 *
 * Keep the generic Vulkan/resource counters in s2r_gpu_stats() untouched.
 */

#include <stdint.h>

void s2r_gles_mem_diag_dump(void)
{
    /* No GLES shader cache exists in the iOS renderer. */
}

void s2r_gles_cache_stats(uint64_t *entries,
                          uint64_t *creates,
                          uint64_t *deletes,
                          uint64_t *overflow,
                          uint64_t *programs,
                          uint64_t *stages)
{
    /* These fields specifically describe the omitted Android GLES backend. */
    if (entries)  *entries = 0;
    if (creates)  *creates = 0;
    if (deletes)  *deletes = 0;
    if (overflow) *overflow = 0;
    if (programs) *programs = 0;
    if (stages)   *stages = 0;
}
