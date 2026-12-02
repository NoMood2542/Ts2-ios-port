#include <TargetConditionals.h>
#include <stdint.h>
#include <mach/mach.h>
#include <mach/vm_map.h>

/* iOS excludes mach/mach_vm.h. These are the 64-bit vm_map equivalents used
 * by the guest-window reservation shim in android/host/memory.c. */
typedef vm_address_t ios_mach_vm_address_t;
typedef vm_size_t ios_mach_vm_size_t;

_Static_assert(sizeof(ios_mach_vm_address_t) == 8,
               "iOS arm64 vm_address_t must retain the full guest VA");
_Static_assert(sizeof(ios_mach_vm_size_t) == 8,
               "iOS arm64 vm_size_t must retain the 4 GiB span");

#define IOS_GUEST_BASE ((uint64_t)0x0000000800000000ULL)
#define IOS_GUEST_SPAN ((uint64_t)0x100000000ULL)
#define IOS_ARM64_USER_VM_LIMIT ((uint64_t)0x0000000FC0000000ULL)
_Static_assert(IOS_GUEST_BASE + IOS_GUEST_SPAN <= IOS_ARM64_USER_VM_LIMIT,
               "iOS guest window must fit below the arm64 user VM ceiling");


kern_return_t ios_vm_map_compat_compile_probe(void)
{
    ios_mach_vm_address_t address = (ios_mach_vm_address_t)0x2000000000ULL;
    ios_mach_vm_size_t size = (ios_mach_vm_size_t)0x100000000ULL;
    kern_return_t kr = vm_allocate(mach_task_self(), &address, size, VM_FLAGS_FIXED);
    if (kr != KERN_SUCCESS) return kr;
    kr = vm_protect(mach_task_self(), address, size, FALSE, VM_PROT_NONE);
    (void)vm_deallocate(mach_task_self(), address, size);
    return kr;
}
