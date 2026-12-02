#include <vulkan/vulkan.h>

/* Link-only probe: the iOS static MoltenVK archive must export its entry point. */
int main(void)
{
    PFN_vkGetInstanceProcAddr get_proc = vkGetInstanceProcAddr;
    return get_proc == 0;
}
