#define VK_USE_PLATFORM_METAL_EXT 1
#include <vulkan/vulkan.h>
#include <vulkan/vulkan_metal.h>
#include <stddef.h>

VkResult void_ios_metal_create_surface(
    PFN_vkCreateMetalSurfaceEXT create_surface,
    VkInstance instance,
    void *retained_layer,
    VkSurfaceKHR *surface)
{
    if (!create_surface || !instance || !retained_layer || !surface)
        return VK_ERROR_INITIALIZATION_FAILED;
    VkMetalSurfaceCreateInfoEXT info = {
        .sType = VK_STRUCTURE_TYPE_METAL_SURFACE_CREATE_INFO_EXT,
        .pNext = NULL,
        .flags = 0,
        .pLayer = (CAMetalLayer *)retained_layer,
    };
    return create_surface(instance, &info, NULL, surface);
}
