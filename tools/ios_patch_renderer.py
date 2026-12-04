#!/usr/bin/env python3
"""Apply narrowly-scoped iOS Vulkan/MoltenVK adaptations to a pinned upstream checkout.

This script edits only the ephemeral CI checkout. It refuses upstream drift rather
than applying broad or ambiguous source replacements.
"""
from __future__ import annotations
import json
from pathlib import Path

REPORT = Path("ios-renderer-patch-report.json")

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main():
    root = Path("upstream")
    vulkan_path = root / "android/render/s2r_vulkan.c"
    driver_path = root / "android/render/s2r_vkdriver.c"
    if not vulkan_path.is_file() or not driver_path.is_file():
        raise SystemExit("Pinned upstream Vulkan renderer sources are missing")

    vulkan = vulkan_path.read_text(encoding="utf-8")
    changes = []
    vulkan = replace_once(vulkan, "#define VK_USE_PLATFORM_ANDROID_KHR 1",
        "#define VK_USE_PLATFORM_METAL_EXT 1", "select VK_EXT_metal_surface")
    vulkan = replace_once(vulkan, '#include <android/native_window.h>',
        '#include <vulkan/vulkan_metal.h>\n#include "metal_window.h"', "replace Android window header")
    vulkan = replace_once(vulkan, "X(vkCreateAndroidSurfaceKHR) \\",
        "X(vkCreateMetalSurfaceEXT) \\", "load Metal surface entry point")
    vulkan = replace_once(vulkan, "X(vkCreateInstance) X(vkEnumerateInstanceVersion)",
        "    X(vkCreateInstance) X(vkEnumerateInstanceVersion) X(vkEnumerateInstanceExtensionProperties)",
        "load instance extension enumeration")

    for android_name, ios_name, expected in (
        ("void_android_window_current(", "void_ios_metal_window_current(", 4),
        ("void_android_window_ack(", "void_ios_metal_window_ack(", 2),
        ("void_android_window_acquire(", "void_ios_metal_window_acquire(", 2),
    ):
        if vulkan.count(android_name) != expected:
            raise SystemExit(f"Expected {expected} occurrences of {android_name} in pinned Vulkan backend")
        vulkan = vulkan.replace(android_name, ios_name)
        changes.append(f"redirect {expected} {android_name} references to iOS Metal layer")

    for old, new, label in [
        ("void void_android_gpu_strings(const char *renderer, const char *version) __attribute__((weak));",
         "/* GPU information is available from Vulkan physical-device properties on iOS. */", "remove Android-only GPU callback"),
        ("ANativeWindow *window;", "void *window;", "store retained CAMetalLayer as opaque pointer"),
        ("ANativeWindow_release(V.window);", "void_ios_metal_window_release(V.window);", "release current layer"),
        ("ANativeWindow *window = (ANativeWindow *)void_ios_metal_window_acquire(&serial);",
         "void *window = void_ios_metal_window_acquire(&serial);", "acquire retained CAMetalLayer"),
        ("V.win_w = (uint32_t)ANativeWindow_getWidth(window);\n        V.win_h = (uint32_t)ANativeWindow_getHeight(window);",
         "void_ios_metal_window_size(window, &V.win_w, &V.win_h);", "read Metal drawable dimensions"),
        ("VkAndroidSurfaceCreateInfoKHR si = { VK_STRUCTURE_TYPE_ANDROID_SURFACE_CREATE_INFO_KHR };",
         "VkMetalSurfaceCreateInfoEXT si = { VK_STRUCTURE_TYPE_METAL_SURFACE_CREATE_INFO_EXT };", "create Metal surface descriptor"),
        ("si.window = window;", "si.pLayer = (CAMetalLayer *)window;", "bind CAMetalLayer to Vulkan"),
        ("vkCreateAndroidSurfaceKHR(", "vkCreateMetalSurfaceEXT(", "create Metal Vulkan surface"),
        ("VK_KHR_ANDROID_SURFACE_EXTENSION_NAME", "VK_EXT_METAL_SURFACE_EXTENSION_NAME", "enable Metal surface extension"),
    ]:
        vulkan = replace_once(vulkan, old, new, label)
        changes.append(label)

    vulkan = replace_once(vulkan, "if (void_android_gpu_strings) void_android_gpu_strings(V.props.deviceName, version);",
        "/* The Vulkan device properties are already retained in V.props. */",
        "remove Android-only GPU reporting callback")
    if vulkan.count("ANativeWindow_release((ANativeWindow *)current);") != 2:
        raise SystemExit("Expected two Android window release sites in pinned Vulkan backend")
    vulkan = vulkan.replace("ANativeWindow_release((ANativeWindow *)current);",
                            "void_ios_metal_window_release(current);")
    changes.append("release retained layer references")
    vulkan = replace_once(vulkan, "ANativeWindow_release((ANativeWindow *)first);",
        "void_ios_metal_window_release(first);", "release initial retained CAMetalLayer")
    vulkan = replace_once(vulkan, "vkCreateAndroidSurfaceKHR failed",
        "vkCreateMetalSurfaceEXT failed", "update Metal surface diagnostics")
    vulkan = replace_once(vulkan, 'V.sc_failed = "vkCreateAndroidSurfaceKHR";',
        'V.sc_failed = "vkCreateMetalSurfaceEXT";', "update stored Metal surface failure name")

    vulkan = replace_once(vulkan, '#include <vulkan/vulkan_metal.h>\n#include "metal_window.h"',
        '#include <vulkan/vulkan_metal.h>\n#include "metal_window.h"\n#ifndef VK_KHR_PORTABILITY_SUBSET_EXTENSION_NAME\n#define VK_KHR_PORTABILITY_SUBSET_EXTENSION_NAME "VK_KHR_portability_subset"\n#endif',
        "provide portability subset extension name for older SDK headers")

    # Enable portability enumeration only when the loader advertises it.
    old = """    const char *iext[2] = { VK_KHR_SURFACE_EXTENSION_NAME, VK_EXT_METAL_SURFACE_EXTENSION_NAME };
    VkInstanceCreateInfo ii = { VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO };
    ii.pApplicationInfo = &app; ii.enabledExtensionCount = 2; ii.ppEnabledExtensionNames = iext;"""
    new = """    uint32_t instance_ext_count = 0;
    VkResult extension_result = vkEnumerateInstanceExtensionProperties(NULL, &instance_ext_count, NULL);
    if (extension_result != VK_SUCCESS || instance_ext_count > 256) {
        LOGVK("could not enumerate Vulkan instance extensions (%d, %u)", (int)extension_result, instance_ext_count);
        s2r_fail_note("MoltenVK: could not enumerate Vulkan instance extensions");
        return 0;
    }
    VkExtensionProperties instance_exts[256];
    if (instance_ext_count && vkEnumerateInstanceExtensionProperties(NULL, &instance_ext_count, instance_exts) != VK_SUCCESS) {
        s2r_fail_note("MoltenVK: instance extension enumeration failed");
        return 0;
    }
    int portability_enum = 0;
    for (uint32_t i = 0; i < instance_ext_count; ++i)
        if (!strcmp(instance_exts[i].extensionName, VK_KHR_PORTABILITY_ENUMERATION_EXTENSION_NAME))
            portability_enum = 1;
    const char *iext[3] = { VK_KHR_SURFACE_EXTENSION_NAME, VK_EXT_METAL_SURFACE_EXTENSION_NAME,
                            VK_KHR_PORTABILITY_ENUMERATION_EXTENSION_NAME };
    VkInstanceCreateInfo ii = { VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO };
    ii.pApplicationInfo = &app;
    ii.flags = portability_enum ? VK_INSTANCE_CREATE_ENUMERATE_PORTABILITY_BIT_KHR : 0;
    ii.enabledExtensionCount = portability_enum ? 3u : 2u;
    ii.ppEnabledExtensionNames = iext;"""
    vulkan = replace_once(vulkan, old, new, "enumerate and enable Vulkan portability instance support")
    changes.append("Enable VK_KHR_portability_enumeration when advertised")

    old = """    const char *dext[1] = { VK_KHR_SWAPCHAIN_EXTENSION_NAME };
    VkDeviceCreateInfo di = { VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO };
    di.queueCreateInfoCount = 1; di.pQueueCreateInfos = &qi;
    di.enabledExtensionCount = 1; di.ppEnabledExtensionNames = dext;"""
    new = """    uint32_t device_ext_count = 0;
    r = vkEnumerateDeviceExtensionProperties(V.phys, NULL, &device_ext_count, NULL);
    if (r != VK_SUCCESS || device_ext_count > 256) {
        s2r_fail_note("MoltenVK: device extension enumeration failed");
        return 0;
    }
    VkExtensionProperties device_exts[256];
    if (device_ext_count && vkEnumerateDeviceExtensionProperties(V.phys, NULL, &device_ext_count, device_exts) != VK_SUCCESS) {
        s2r_fail_note("MoltenVK: device extension enumeration failed");
        return 0;
    }
    int portability_subset = 0;
    for (uint32_t i = 0; i < device_ext_count; ++i)
        if (!strcmp(device_exts[i].extensionName, VK_KHR_PORTABILITY_SUBSET_EXTENSION_NAME))
            portability_subset = 1;
    const char *dext[2] = { VK_KHR_SWAPCHAIN_EXTENSION_NAME, VK_KHR_PORTABILITY_SUBSET_EXTENSION_NAME };
    VkDeviceCreateInfo di = { VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO };
    di.queueCreateInfoCount = 1; di.pQueueCreateInfos = &qi;
    di.enabledExtensionCount = portability_subset ? 2u : 1u;
    di.ppEnabledExtensionNames = dext;"""
    vulkan = replace_once(vulkan, old, new, "enable VK_KHR_portability_subset when advertised")
    changes.append("Enable VK_KHR_portability_subset when advertised")

    remaining = [
        f"{index + 1}: {line.strip()}"
        for index, line in enumerate(vulkan.splitlines())
        if any(token in line for token in ("ANativeWindow", "void_android_window_", "vkCreateAndroidSurfaceKHR"))
    ]
    if remaining:
        raise SystemExit("Android WSI references remain in patched Vulkan renderer:\n" + "\n".join(remaining))
    # The generic D3D Present callback is not proof of an onscreen frame. Keep
    # the iOS first-frame notification at s2r_renderer_presented(), which the
    # Vulkan backend calls only after vkQueuePresentKHR succeeds.
    vulkan = replace_once(vulkan,
        "X(vkGetPhysicalDeviceSurfaceCapabilitiesKHR) \\",
        "X(vkGetPhysicalDeviceSurfaceCapabilitiesKHR) X(vkGetPhysicalDeviceSurfaceSupportKHR) \\",
        "load Vulkan surface presentation-support query")
    vulkan = replace_once(vulkan,
        "if (r == VK_SUCCESS || r == VK_ERROR_OUT_OF_DATE_KHR || r == VK_ERROR_SURFACE_LOST_KHR || s2r_renderer_has_presented()) return;",
        "if (r == VK_SUCCESS || r == VK_ERROR_OUT_OF_DATE_KHR || s2r_renderer_has_presented()) return;",
        "report a lost Metal surface instead of silently suppressing a pre-first-frame failure")
    vulkan = replace_once(vulkan,
        """        VkResult sr = vkCreateMetalSurfaceEXT(V.instance, &si, NULL, &V.surface);
        if (sr == VK_SUCCESS) swapchain_create();
        else { LOGVK("vkCreateMetalSurfaceEXT failed"); V.sc_result = sr; V.sc_failed = "vkCreateMetalSurfaceEXT"; }""",
        """        VkResult sr = vkCreateMetalSurfaceEXT(V.instance, &si, NULL, &V.surface);
        if (sr == VK_SUCCESS) {
            VkBool32 present_supported = VK_FALSE;
            VkResult support_result = vkGetPhysicalDeviceSurfaceSupportKHR(
                V.phys, V.queue_family, V.surface, &present_supported);
            if (support_result != VK_SUCCESS || !present_supported) {
                LOGVK("graphics queue family %u cannot present to the Metal surface (query %d, supported %u)",
                    V.queue_family, (int)support_result, (unsigned)present_supported);
                V.sc_result = support_result != VK_SUCCESS ? support_result : VK_ERROR_INITIALIZATION_FAILED;
                V.sc_failed = "selected graphics queue lacks Metal surface presentation support";
            } else {
                LOGVK("Metal surface presentation supported by queue family %u", V.queue_family);
                swapchain_create();
            }
        } else {
            LOGVK("vkCreateMetalSurfaceEXT failed: %d", (int)sr);
            V.sc_result = sr; V.sc_failed = "vkCreateMetalSurfaceEXT";
        }""",
        "validate selected graphics queue supports the Metal presentation surface")
    vulkan = replace_once(vulkan,
        """    if (r == VK_ERROR_DEVICE_LOST) s2r_renderer_lost(reason);
    s2r_renderer_failed(reason, 0);""",
        """#if defined(VOID_IOS_APP)
    /* The UIKit process owns both the game and renderer. Do not use Android's
     * process-killing failure path; preserve the live session so the user can
     * inspect and copy sims2.log from the on-screen diagnostics control. */
    LOGVK("%s; keeping the iOS app alive for diagnostics", reason);
    s2r_fail_note("%s", reason);
#else
    if (r == VK_ERROR_DEVICE_LOST) s2r_renderer_lost(reason);
    s2r_renderer_failed(reason, 0);
#endif""",
        "keep iOS app alive after a pre-first-frame surface/swapchain failure")
    vulkan = replace_once(vulkan,
        """    if (image == UINT32_MAX || (r != VK_SUCCESS && r != VK_SUBOPTIMAL_KHR)) {
        /* no window: the frame still completes, paced like a display */""",
        """    if (image == UINT32_MAX || (r != VK_SUCCESS && r != VK_SUBOPTIMAL_KHR)) {
        /* Make missing-window/swapchain/backbuffer state visible in sims2.log. */
        static unsigned no_present_logged;
        if (no_present_logged++ < 8)
            LOGVK("onscreen present skipped: ready=%d window=%d surface=%d swapchain=%d backbuffer=%d drawable=%ux%u VkResult=%d",
                V.ready, V.window != NULL, V.surface != VK_NULL_HANDLE, V.swapchain != VK_NULL_HANDLE,
                show != NULL, V.win_w, V.win_h, (int)r);
        /* no window: the frame still completes, paced like a display */""",
        "log why an onscreen Vulkan frame was skipped")
    vulkan = replace_once(vulkan,
        """    if (r == VK_SUCCESS || r == VK_SUBOPTIMAL_KHR) s2r_renderer_presented();
    if (r == VK_ERROR_OUT_OF_DATE_KHR || r == VK_SUBOPTIMAL_KHR) V.sc_dirty = 1;""",
        """    if (r == VK_SUCCESS || r == VK_SUBOPTIMAL_KHR) {
        static int first_present_logged;
        if (!first_present_logged++) LOGVK("first onscreen Vulkan frame presented successfully (%ux%u)",
            V.sc_extent.width, V.sc_extent.height);
        s2r_renderer_presented();
    }
    if (r == VK_ERROR_OUT_OF_DATE_KHR || r == VK_SUBOPTIMAL_KHR) V.sc_dirty = 1;""",
        "log confirmed first Vulkan present")
    vulkan = replace_once(vulkan,
        """    VkResult r = vkCreateGraphicsPipelines(V.dev, V.pcache, 1, &ci, NULL, &pipe);
    d3d_rt_wait_end();
    if (r != VK_SUCCESS) LOGVK("vkCreateGraphicsPipelines failed: %d (vs %s ps %s)", (int)r,
        vs->lib ? vs->lib->name : "ff", ps->lib ? ps->lib->name : "ff");""",
        """    VkResult r = vkCreateGraphicsPipelines(V.dev, V.pcache, 1, &ci, NULL, &pipe);
    if (r == VK_ERROR_INITIALIZATION_FAILED && V.pcache) {
        VkPipeline uncached = VK_NULL_HANDLE;
        VkResult retry = vkCreateGraphicsPipelines(V.dev, VK_NULL_HANDLE, 1, &ci, NULL, &uncached);
        LOGVK("pipeline cache bypass retry: cached=%d uncached=%d", (int)r, (int)retry);
        if (retry == VK_SUCCESS) { pipe = uncached; r = retry; }
        else if (uncached) vkDestroyPipeline(V.dev, uncached, NULL);
    }
    d3d_rt_wait_end();
    if (r != VK_SUCCESS) {
        LOGVK("vkCreateGraphicsPipelines failed: %d (vs %s uid=%u module=%p inputs=%04x specs=%u ps %s uid=%u module=%p inputs=%04x specs=%u; rp=%p color=%u depth=%u samples=%u mrt=%u topology=%u attrs=%u bindings=%08x instanced=%08x colorOn=%u depthOn=%u z=%u/%u stencil=%u blend=%u cull=%u bias=%u)",
            (int)r, vs->lib ? vs->lib->name : "ff", vs->uid, (void *)(uintptr_t)vs->module, vs->inputs, vs->spec_count,
            ps->lib ? ps->lib->name : "ff", ps->uid, (void *)(uintptr_t)ps->module, ps->inputs, ps->spec_count,
            (void *)(uintptr_t)ci.renderPass, k->cfmt, k->dfmt, k->samples, k->xcount,
            k->topology, k->nattr, k->bindings, k->instanced, k->has_color, k->has_depth,
            k->ztest, k->zwrite, k->stencil, k->blend, k->cull, k->bias);
        for (uint32_t i = 0; i < k->nattr && i < 16; ++i)
            LOGVK("pipeline attr[%u]: loc=%u binding=%u format=%u offset=%u", i,
                k->attr[i].loc, k->attr[i].binding, k->attr[i].format, k->attr[i].offset);
        for (uint32_t b = 0; b < 17; ++b) if (k->bindings & (1u << b))
            LOGVK("pipeline binding[%u]: stride=%u rate=%s", b, k->stride[b],
                (k->instanced & (1u << b)) ? "instance" : "vertex");
    }""",
        "retry failed pipelines without the persisted cache and log the complete D3D9/Vulkan pipeline key")
    # MoltenVK cannot compile the fixed-function fragment shader while its
    # 2D/cube/3D sampler variables alias the same descriptor binding. Use
    # distinct sampled-image bindings and one shared sampler binding per stage.
    vulkan = replace_once(vulkan,
        """            VkDescriptorPoolSize sizes[2] = { { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 4 * 1024 },
                                              { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8 * 1024 } };
            VkDescriptorPoolCreateInfo ci = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO };
            ci.maxSets = 1024; ci.poolSizeCount = 2; ci.pPoolSizes = sizes;""",
        """            VkDescriptorPoolSize sizes[4] = {
                { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 4 * 1024 },
                { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 20 * 1024 },
                { VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 24 * 1024 },
                { VK_DESCRIPTOR_TYPE_SAMPLER, 8 * 1024 }
            };
            VkDescriptorPoolCreateInfo ci = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO };
            ci.maxSets = 1024; ci.poolSizeCount = 4; ci.pPoolSizes = sizes;""",
        "size descriptor pools for separate fixed-function image and sampler descriptors")
    vulkan = replace_once(vulkan,
        """    vk_tex *views[24] = { 0 };
    VkSampler samplers[24] = { 0 };""",
        """    vk_tex *views[56] = { 0 };
    VkSampler samplers[56] = { 0 };""",
        "expand draw descriptor state for de-aliased fixed-function samplers")
    vulkan = replace_once(vulkan,
        """    for (uint32_t b = 4; b < 24; ++b) {
        if (!(used & (1u << b))) continue;
        uint32_t want = (uint32_t)((types >> (2 * b)) & 3u);""",
        """    for (uint32_t b = 4; b < 24; ++b) {
        if (!(used & (1u << b))) continue;
        /* FF pixel samplers are emitted below as separate image/sampler descriptors. */
        if (!draw->ps && b >= 4 && b < 12) continue;
        uint32_t want = (uint32_t)((types >> (2 * b)) & 3u);""",
        "keep aliased fixed-function slots out of the combined-sampler path")
    vulkan = replace_once(vulkan,
        """    /* the pass (an image read above may have ended it) */""",
        """    if (!draw->ps) {
        /* The fixed-function pixel shader declares three image types per stage.
         * Each image type has its own descriptor; the stage's sampler state is
         * one separate descriptor shared by all three image variants. */
        for (uint32_t stage = 0; stage < 8; ++stage) {
            uint32_t source_binding = 4u + stage;
            uint32_t want = (uint32_t)((types >> (2 * source_binding)) & 3u);
            if (want > 2) want = 0;
            int active = (used & (1u << source_binding)) != 0;
            s2r_image *img = active ? s2r_stage_image(d, stage) : NULL;
            vk_tex *tx = img ? (vk_tex *)img->backend : NULL;
            int bound = tx == t.color || tx == t.depth;
            for (uint32_t x = 0; x < t.xcount; ++x) if (tx == t.extra[x]) bound = 1;
            if (!tx || !tx->view || (uint32_t)tx->kind != want || bound) {
                tx = NULL;
            } else {
                if (tx->layout != VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL) {
                    VkCommandBuffer upload = cb_for(tx);
                    transition(upload, tx, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
                }
                tx->used = V.serial;
            }
            uint32_t levels = tx ? tx->levels : 1u;
            uint32_t first_level = tx ? s2r_stage_first_level(d, stage, tx->levels) : 0u;
            VkSampler sampler = sampler_for(st->ss[stage], levels, 0, first_level);
            for (uint32_t kind = 0; kind < 3; ++kind) {
                uint32_t binding = 24u + stage * 3u + kind;
                views[binding] = (kind == want && tx) ? tx : &V.dummy[kind];
                uint64_t image_key = (uint64_t)(uintptr_t)views[binding]->view;
                sig = (sig ^ fnv64(&image_key, sizeof image_key)) * 1099511628211ull ^ binding;
            }
            uint32_t sampler_binding = 48u + stage;
            samplers[sampler_binding] = sampler;
            uint64_t sampler_key = (uint64_t)(uintptr_t)sampler;
            sig = (sig ^ fnv64(&sampler_key, sizeof sampler_key)) * 1099511628211ull ^ sampler_binding;
        }
    }
    /* the pass (an image read above may have ended it) */""",
        "bind fixed-function textures with unique image descriptors and one sampler per stage")
    vulkan = replace_once(vulkan,
        """        VkDescriptorImageInfo imgs[24];
        VkWriteDescriptorSet w[25];""",
        """        VkDescriptorImageInfo imgs[56];
        VkWriteDescriptorSet w[56];""",
        "expand descriptor write storage for fixed-function sampler variants")
    vulkan = replace_once(vulkan,
        """        for (uint32_t b = 4; b < 24; ++b) {
            if (!views[b]) continue;
            imgs[b].sampler = samplers[b]; imgs[b].imageView = views[b]->view;
            imgs[b].imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
            w[n] = (VkWriteDescriptorSet){ VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET };
            w[n].dstSet = set; w[n].dstBinding = b; w[n].descriptorCount = 1;
            w[n].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER; w[n].pImageInfo = &imgs[b];
            ++n;
        }""",
        """        for (uint32_t b = 4; b < 56; ++b) {
            memset(&imgs[b], 0, sizeof imgs[b]);
            VkDescriptorType descriptor_type;
            if (b < 24) {
                if (!views[b] || !samplers[b]) continue;
                imgs[b].sampler = samplers[b];
                imgs[b].imageView = views[b]->view;
                imgs[b].imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
                descriptor_type = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            } else if (b < 48) {
                if (!views[b]) continue;
                imgs[b].imageView = views[b]->view;
                imgs[b].imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
                descriptor_type = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
            } else {
                if (!samplers[b]) continue;
                imgs[b].sampler = samplers[b];
                descriptor_type = VK_DESCRIPTOR_TYPE_SAMPLER;
            }
            w[n] = (VkWriteDescriptorSet){ VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET };
            w[n].dstSet = set; w[n].dstBinding = b; w[n].descriptorCount = 1;
            w[n].descriptorType = descriptor_type; w[n].pImageInfo = &imgs[b];
            ++n;
        }""",
        "write combined, sampled-image and standalone sampler descriptors")
    vulkan = replace_once(vulkan,
        """    VkDescriptorSetLayoutBinding binds[24];
    for (uint32_t b = 0; b < 24; ++b) {""",
        """    VkDescriptorSetLayoutBinding binds[56];
    for (uint32_t b = 0; b < 56; ++b) {""",
        "expand the Vulkan descriptor set layout for fixed-function sampler variants")
    vulkan = replace_once(vulkan,
        """        } else {
            binds[b].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            binds[b].stageFlags = b < 20 ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT;
        }""",
        """        } else if (b < 24) {
            binds[b].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
            binds[b].stageFlags = b < 20 ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT;
        } else if (b < 48) {
            binds[b].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
            binds[b].stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        } else {
            binds[b].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLER;
            binds[b].stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        }""",
        "assign proper Vulkan descriptor types to de-aliased fixed-function slots")
    vulkan = replace_once(vulkan,
        """    dci.bindingCount = 24; dci.pBindings = binds;""",
        """    dci.bindingCount = 56; dci.pBindings = binds;""",
        "create the expanded 56-binding main descriptor layout")

    # Vulkan guarantees at least 16 vertex bindings (indices 0..15). The old
    # fallback hard-coded binding 16, which may exceed the device limit.
    old_vertex_input = """    /* ---- vertex input: each declared input from its element, or a constant (0,0,0,1) */
    VkBuffer vbs[17] = { 0 };
    VkDeviceSize vb_offsets[17] = { 0 };
    for (uint32_t loc = 0; loc < 16; ++loc) {
        if (!(vs->inputs & (1u << loc))) continue;
        const d3d_vertex_element *e = s2r_input_element(d, draw->vs, loc);
        uint32_t i = k.nattr++;
        k.attr[i].loc = (uint8_t)loc;
        uint32_t tbit = e && e->type < 32 ? 1u << e->type : 0;
        s2r_buffer *b = e && e->stream < 16 && !draw->up_vertices ? s2r_buffer_of((d3d_buffer *)st->streams[e->stream]) : NULL;
        vk_buf *vb = b ? (vk_buf *)b->backend : NULL;
        int from_up = e && draw->up_vertices && e->stream == 0;
        if ((!vb && !from_up) || !(tbit & V.vtype_float)) {
            k.attr[i].binding = 16; k.attr[i].format = 255; k.attr[i].offset = 0;
            k.bindings |= 1u << 16; k.stride[16] = 0;
            vbs[16] = V.default_vb;
            continue;
        }
        k.attr[i].binding = (uint8_t)e->stream; k.attr[i].offset = e->offset;
        k.attr[i].format = e->type;
        k.bindings |= 1u << e->stream;
        if (draw->instances && (st->stream_freq[e->stream] & 0x80000000u)) k.instanced |= 1u << e->stream;
        if (from_up) {
            k.stride[0] = (uint16_t)draw->up_stride;
            vbs[0] = V.stream.buf;
            vb_offsets[0] = up_vb;
        } else {
            k.stride[e->stream] = (uint16_t)st->stream_stride[e->stream];
            vb->v[vb->cur].used = V.serial;
            vbs[e->stream] = vb->v[vb->cur].buf;
            vb_offsets[e->stream] = st->stream_offset[e->stream];
        }
    }
    VkPipeline pipe = pipeline_get(&k, vs, ps);"""
    new_vertex_input = """    /* ---- real input streams first, then a spare supported binding for constants */
    uint32_t binding_limit = V.props.limits.maxVertexInputBindings;
    if (binding_limit > 17u) binding_limit = 17u;
    uint32_t real_bindings = 0;
    for (uint32_t loc = 0; loc < 16; ++loc) {
        if (!(vs->inputs & (1u << loc))) continue;
        const d3d_vertex_element *e = s2r_input_element(d, draw->vs, loc);
        uint32_t tbit = e && e->type < 32 ? 1u << e->type : 0;
        s2r_buffer *b = e && e->stream < 16 && !draw->up_vertices ? s2r_buffer_of((d3d_buffer *)st->streams[e->stream]) : NULL;
        vk_buf *vb = b ? (vk_buf *)b->backend : NULL;
        int from_up = e && draw->up_vertices && e->stream == 0;
        if (e && e->stream < 16 && (vb || from_up) && (tbit & V.vtype_float))
            real_bindings |= 1u << e->stream;
    }
    uint32_t default_binding = UINT32_MAX;
    for (uint32_t b = 0; b < binding_limit; ++b) {
        if (!(real_bindings & (1u << b))) {
            default_binding = b;
            break;
        }
    }
    VkBuffer vbs[17] = { 0 };
    VkDeviceSize vb_offsets[17] = { 0 };
    for (uint32_t loc = 0; loc < 16; ++loc) {
        if (!(vs->inputs & (1u << loc))) continue;
        const d3d_vertex_element *e = s2r_input_element(d, draw->vs, loc);
        uint32_t i = k.nattr++;
        k.attr[i].loc = (uint8_t)loc;
        uint32_t tbit = e && e->type < 32 ? 1u << e->type : 0;
        s2r_buffer *b = e && e->stream < 16 && !draw->up_vertices ? s2r_buffer_of((d3d_buffer *)st->streams[e->stream]) : NULL;
        vk_buf *vb = b ? (vk_buf *)b->backend : NULL;
        int from_up = e && draw->up_vertices && e->stream == 0;
        if ((!vb && !from_up) || !(tbit & V.vtype_float)) {
            if (default_binding == UINT32_MAX) {
                static unsigned no_default_binding_logged;
                if (no_default_binding_logged++ < 8)
                    LOGVK("draw skipped: no spare vertex binding for default attributes (limit %u, used %#x)",
                        V.props.limits.maxVertexInputBindings, real_bindings);
                return;
            }
            k.attr[i].binding = (uint8_t)default_binding; k.attr[i].format = 255; k.attr[i].offset = 0;
            k.bindings |= 1u << default_binding; k.stride[default_binding] = 0;
            vbs[default_binding] = V.default_vb;
            continue;
        }
        k.attr[i].binding = (uint8_t)e->stream; k.attr[i].offset = e->offset;
        k.attr[i].format = e->type;
        k.bindings |= 1u << e->stream;
        if (draw->instances && (st->stream_freq[e->stream] & 0x80000000u)) k.instanced |= 1u << e->stream;
        if (from_up) {
            k.stride[0] = (uint16_t)draw->up_stride;
            vbs[0] = V.stream.buf;
            vb_offsets[0] = up_vb;
        } else {
            k.stride[e->stream] = (uint16_t)st->stream_stride[e->stream];
            vb->v[vb->cur].used = V.serial;
            vbs[e->stream] = vb->v[vb->cur].buf;
            vb_offsets[e->stream] = st->stream_offset[e->stream];
        }
    }
    if (k.nattr > V.props.limits.maxVertexInputAttributes) {
        LOGVK("draw skipped: %u attributes exceed device limit %u",
            k.nattr, V.props.limits.maxVertexInputAttributes);
        return;
    }
    VkPipeline pipe = pipeline_get(&k, vs, ps);"""
    vulkan = replace_once(vulkan, old_vertex_input, new_vertex_input,
        "select an in-range spare Vulkan vertex binding for default attributes")
    changes.append("Select a legal unused vertex binding for the constant-input fallback")

    # Rebuild only the fixed-function pixel shader from the patched source on
    # iOS. The APK's precompiled SPIR-V still has the old aliased bindings;
    # other runtime-library shaders remain loaded from the verified archive.
    ff_path = root / "android/render/shaders/ff.frag"
    ff = ff_path.read_text(encoding="utf-8")
    for stage in range(8):
        old = f"""#ifdef VULKAN
layout(binding = {4 + stage}) uniform highp sampler2D ff_2d{stage};
layout(binding = {4 + stage}) uniform highp samplerCube ff_cube{stage};
layout(binding = {4 + stage}) uniform highp sampler3D ff_vol{stage};
vec4 ff_tex{stage}(vec4 tc) {{ return FF_KIND_{stage} == 1 ? texture(ff_cube{stage}, tc.xyz) : FF_KIND_{stage} == 2 ? texture(ff_vol{stage}, tc.xyz) : texture(ff_2d{stage}, tc.xy); }}
"""
        new = f"""#ifdef VULKAN
layout(binding = {24 + stage * 3}) uniform highp texture2D ff_2d{stage};
layout(binding = {25 + stage * 3}) uniform highp textureCube ff_cube{stage};
layout(binding = {26 + stage * 3}) uniform highp texture3D ff_vol{stage};
layout(binding = {48 + stage}) uniform highp sampler ff_sampler{stage};
vec4 ff_tex{stage}(vec4 tc) {{ return FF_KIND_{stage} == 1 ? texture(samplerCube(ff_cube{stage}, ff_sampler{stage}), tc.xyz) : FF_KIND_{stage} == 2 ? texture(sampler3D(ff_vol{stage}, ff_sampler{stage}), tc.xyz) : texture(sampler2D(ff_2d{stage}, ff_sampler{stage}), tc.xy); }}
"""
        ff = replace_once(ff, old, new, f"de-alias fixed-function pixel sampler stage {stage}")
    ff_path.write_text(ff, encoding="utf-8")
    changes.append("De-alias the fixed-function Vulkan pixel shader into three sampled-image bindings and one shared sampler binding per stage")

    shaderlib_path = root / "android/render/s2r_shaderlib.c"
    shaderlib = shaderlib_path.read_text(encoding="utf-8")
    shaderlib = replace_once(shaderlib,
        """    if (s2r_lib_load()) {
        const s2r_lib_builtin *b = &s2r_shader_library.builtins[which];
        if (!ui && b->spv_words) { *words = b->spv_words; return s2r_shader_library.spv + b->spv; }
        if (ui && b->spv_ui_words) { *words = b->spv_ui_words; return s2r_shader_library.spv + b->spv_ui; }
    }""",
        """    int library_ready = s2r_lib_load();
#if defined(VOID_IOS_APP)
    int use_library_spirv = which != S2R_BUILTIN_FF_PS;
#else
    int use_library_spirv = 1;
#endif
    if (library_ready && use_library_spirv) {
        const s2r_lib_builtin *b = &s2r_shader_library.builtins[which];
        if (!ui && b->spv_words) { *words = b->spv_words; return s2r_shader_library.spv + b->spv; }
        if (ui && b->spv_ui_words) { *words = b->spv_ui_words; return s2r_shader_library.spv + b->spv_ui; }
    }""",
        "recompile the fixed-function pixel shader from de-aliased GLSL on iOS")
    shaderlib_path.write_text(shaderlib, encoding="utf-8")
    changes.append("Bypass the APK's precompiled fixed-function pixel SPIR-V on iOS; glslang compiles the patched source at runtime")

    vulkan = replace_once(vulkan,
        """    V.ready = 1;
    LOGVK(""",
        """    V.ready = 1;
    LOGVK("vertex input limits: bindings=%u attributes=%u binding_stride=%u attribute_offset=%u",
        V.props.limits.maxVertexInputBindings, V.props.limits.maxVertexInputAttributes,
        V.props.limits.maxVertexInputBindingStride, V.props.limits.maxVertexInputAttributeOffset);
    LOGVK(""",
        "log Vulkan vertex input device limits")

    vulkan_path.write_text(vulkan, encoding="utf-8")

    driver = driver_path.read_text(encoding="utf-8")
    driver = replace_once(driver, '#include "../launcher/native/panvk_identity.h"',
        '#if !defined(VOID_IOS_APP)\n#include "../launcher/native/panvk_identity.h"\n#endif',
        "exclude Android PanVK identity headers from iOS")
    driver = replace_once(driver, '#include <vulkan/vulkan.h>',
        '#include <vulkan/vulkan.h>\n#if defined(VOID_IOS_APP)\nextern PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance instance, const char *name);\n#endif',
        "declare linked MoltenVK entry point")
    signature = "PFN_vkGetInstanceProcAddr s2r_vk_open(int kind, char *error, size_t error_size)\n{\n"
    body = """#if defined(VOID_IOS_APP)
    (void)kind;
    if (error && error_size) error[0] = 0;
    return vkGetInstanceProcAddr;
#else
"""
    driver = replace_once(driver, signature, signature + body, "add direct static MoltenVK loader")
    tail = "    return get;\n}\n\n/* PanVK:"
    driver = replace_once(driver, tail, "    return get;\n#endif\n}\n\n/* PanVK:", "close iOS static loader branch")
    panvk_old = """/* PanVK: the driver the renderer talks to is the app's (its file is mapped), not a stand-in. */
int s2r_vk_panvk_mapped(void)
{
    const char *custom = custom_driver(S2R_VK_PANVK);
    char path[900];
    if (custom) snprintf(path, sizeof path, "%s", custom);
    else snprintf(path, sizeof path, "%s/%s", library_dir, PORT_PANVK_DRIVER);
    return port_panvk_mapped(path);
}"""
    panvk_new = """#if defined(VOID_IOS_APP)
int s2r_vk_panvk_mapped(void) { return 0; }
#else
/* PanVK: the driver the renderer talks to is the app's (its file is mapped), not a stand-in. */
int s2r_vk_panvk_mapped(void)
{
    const char *custom = custom_driver(S2R_VK_PANVK);
    char path[900];
    if (custom) snprintf(path, sizeof path, "%s", custom);
    else snprintf(path, sizeof path, "%s/%s", library_dir, PORT_PANVK_DRIVER);
    return port_panvk_mapped(path);
}
#endif"""
    driver = replace_once(driver, panvk_old, panvk_new, "replace Android-only PanVK identity helper on iOS")
    driver_path.write_text(driver, encoding="utf-8")
    changes.append("Resolve vkGetInstanceProcAddr directly from statically linked MoltenVK on iOS")

    core_path = root / "android/render/s2r_core.c"
    core = core_path.read_text(encoding="utf-8")
    core = replace_once(core, "#include <jni.h>",
        "#if !defined(VOID_IOS_APP)\n#include <jni.h>\n#endif", "guard Android JNI include")
    core = replace_once(core, "#include <sys/system_properties.h>",
        "#if !defined(VOID_IOS_APP)\n#include <sys/system_properties.h>\n#endif", "guard Android system property include")
    core = replace_once(core, "void void_registry_flush(void);\n",
        """void void_registry_flush(void);
void void_ios_frame_presented(void) __attribute__((weak));
void void_ios_renderer_failed(const char *reason, int device_lost) __attribute__((weak));

static void s2r_read_debug_property(const char *name, char *out, size_t cap)
{
    if (!cap) return;
    out[0] = 0;
#if defined(VOID_IOS_APP)
    const char *key = !strcmp(name, "debug.s2.renderer_fail") ? "S2_RENDERER_FAIL" : "S2_RENDERER";
    const char *value = getenv(key);
    if (value) snprintf(out, cap, "%s", value);
#else
    __system_property_get(name, out);
#endif
}
""", "add platform-neutral renderer debug-property accessor")
    core = replace_once(core, '__system_property_get("debug.s2.renderer_fail", v);',
        's2r_read_debug_property("debug.s2.renderer_fail", v, sizeof v);', "replace renderer failure property read")
    core = replace_once(core, '__system_property_get("debug.s2.renderer", v);',
        's2r_read_debug_property("debug.s2.renderer", v, sizeof v);', "replace renderer override property read")
    core = replace_once(core, "    if (void_android_renderer_failed) void_android_renderer_failed(reason, device_lost, recorded);",
        """#if defined(VOID_IOS_APP)
    if (void_ios_renderer_failed) void_ios_renderer_failed(reason, device_lost);
#else
    if (void_android_renderer_failed) void_android_renderer_failed(reason, device_lost, recorded);
#endif""", "route renderer failures to the iOS UI bridge")
    core = replace_once(core, "    if (void_android_frame_presented) void_android_frame_presented();",
        """#if !defined(VOID_IOS_APP)
    if (void_android_frame_presented) void_android_frame_presented();
#endif""", "keep Android callback at generic present boundary; iOS callback moves to successful Vulkan present")
    core = replace_once(core, "    port_renderer_presented();",
        """    port_renderer_presented();
#if defined(VOID_IOS_APP)
    if (void_ios_frame_presented) void_ios_frame_presented();
#endif""",
        "notify iOS only after vkQueuePresentKHR reports a successful present")
    core = replace_once(core, "static int selected = S2R_BACKEND_GLES;   /* native OpenGL ES until JNI chooses GLES or Vulkan */",
        """#if defined(VOID_IOS_APP)
static int selected = S2R_BACKEND_VULKAN; /* MoltenVK is the only iOS renderer */
#else
static int selected = S2R_BACKEND_GLES;   /* native OpenGL ES until JNI chooses GLES or Vulkan */
#endif""", "select MoltenVK by default on iOS")
    old = """        int turnip = !strcmp(v, "vulkan-turnip") || !strcmp(v, "turnip");
        int panvk = !strcmp(v, "vulkan-panvk") || !strcmp(v, "panvk");
        if (!strcmp(v, "vulkan") || turnip || panvk) {
            vk_kind = turnip ? S2R_VK_TURNIP : panvk ? S2R_VK_PANVK : S2R_VK_SYSTEM;
            backend = S2R_BACKEND_VULKAN;
        }"""
    new = """#if defined(VOID_IOS_APP)
        if (!strcmp(v, "vulkan") || !strcmp(v, "moltenvk")) {
            vk_kind = S2R_VK_SYSTEM;
            backend = S2R_BACKEND_VULKAN;
        }
#else
        int turnip = !strcmp(v, "vulkan-turnip") || !strcmp(v, "turnip");
        int panvk = !strcmp(v, "vulkan-panvk") || !strcmp(v, "panvk");
        if (!strcmp(v, "vulkan") || turnip || panvk) {
            vk_kind = turnip ? S2R_VK_TURNIP : panvk ? S2R_VK_PANVK : S2R_VK_SYSTEM;
            backend = S2R_BACKEND_VULKAN;
        }
#endif"""
    core = replace_once(core, old, new, "restrict iOS renderer selection to MoltenVK")
    # Preserve the cache-directory accessor and expose one explicit iOS setup entry point.
    core = replace_once(core, "/* ------------------------------------------------------------------ JNI */",
        """const char *void_app_cache_dir(void) { return cache_dir; }

#if defined(VOID_IOS_APP)
void s2r_ios_renderer_init(const char *cache)
{
    selected = S2R_BACKEND_VULKAN;
    s2r_set_vk_driver(S2R_VK_SYSTEM, NULL);
    snprintf(cache_dir, sizeof cache_dir, "%s", cache ? cache : "");
    port_renderer_failure_init();
}
#endif

/* ------------------------------------------------------------------ JNI */
#if !defined(VOID_IOS_APP)""", "add iOS renderer initialization and fence off JNI")
    core = replace_once(core, "/* The app's private cache folder (empty before nativeRenderer): the GLES program binaries go there too. */\nconst char *void_app_cache_dir(void) { return cache_dir; }\n",
        "", "remove duplicate app cache accessor from JNI section")
    core = core.rstrip() + "\n#endif /* !VOID_IOS_APP */\n"
    core = replace_once(core,
        "    device.be = selected == S2R_BACKEND_VULKAN ? &s2r_vulkan_backend : &s2r_gles_backend;",
        """#if defined(VOID_IOS_APP)
    device.be = &s2r_vulkan_backend;
#else
    device.be = selected == S2R_BACKEND_VULKAN ? &s2r_vulkan_backend : &s2r_gles_backend;
#endif""",
        "compile out the unavailable Android GLES backend reference on iOS")
    core_path.write_text(core, encoding="utf-8")
    changes.append("Adapt shared renderer core: default MoltenVK backend, iOS property bridge and JNI-free initialization")

    resource_path = root / "android/host/d3d9_resource.c"
    resource = resource_path.read_text(encoding="utf-8")
    resource = replace_once(resource, "#include <EGL/egl.h>",
        "/* iOS Vulkan target has no EGL; GLES-only persistent storage is disabled below. */",
        "remove Android EGL header from shared D3D9 resource source")
    block_start = "static _Atomic int buffer_subdata = -1, buffer_persistent = -1;"
    block_end = "static void run_buffer_destroy(void *args)"
    if resource.count(block_start) != 1 or resource.count(block_end) != 1:
        raise SystemExit("d3d9_resource.c: persistent GLES buffer-storage block changed")
    a0, a1 = resource.index(block_start), resource.index(block_end)
    original_storage = resource[a0:a1]
    ios_storage = """#if defined(VOID_IOS_APP)
typedef struct d3d_buffer_storage { int unused; } d3d_buffer_storage;
static _Atomic int buffer_subdata = -1, buffer_persistent = -1;
static void *buffer_storage;
static void buffer_storage_init(void) {}
static void buffer_storage_free(d3d_buffer *b) { (void)b; }
static int buffer_store_create(d3d_buffer *b, unsigned slot)
{
    (void)b; (void)slot;
    return 0;
}
static int buffer_storage_upload(d3d_buffer *b, int whole, int unsynchronized,
    uint32_t lo, uint32_t length, const uint8_t *src)
{
    (void)b; (void)whole; (void)unsynchronized; (void)lo; (void)length; (void)src;
    return 0;
}
#else
""" + original_storage + "#endif\n\n"
    resource = resource[:a0] + ios_storage + resource[a1:]
    create_start = "static void run_buffer_create(void *args)"
    create_end = "uint32_t d3d_buffer_create("
    if resource.count(create_start) != 1 or resource.count(create_end) != 1:
        raise SystemExit("d3d9_resource.c: pinned run_buffer_create boundaries changed")
    create_a, create_b = resource.index(create_start), resource.index(create_end)
    original_create = resource[create_a:create_b]
    ios_create = """#if defined(VOID_IOS_APP)
static void run_buffer_create(void *args)
{
    d3d_buffer *b = *(d3d_buffer **)args;
    s2r_buffer_create(b);
}
#else
""" + original_create + "#endif\n\n"
    resource = resource[:create_a] + ios_create + resource[create_b:]
    destroy_start = "static void run_buffer_destroy(void *args)"
    destroy_end = "static void buffer_destroy(void_com_object *o)"
    if resource.count(destroy_start) != 1 or resource.count(destroy_end) != 1:
        raise SystemExit("d3d9_resource.c: pinned run_buffer_destroy boundaries changed")
    destroy_a, destroy_b = resource.index(destroy_start), resource.index(destroy_end)
    original_destroy = resource[destroy_a:destroy_b]
    ios_destroy = """#if defined(VOID_IOS_APP)
static void run_buffer_destroy(void *args)
{
    d3d_buffer *b = *(d3d_buffer **)args;
    s2r_buffer_release(b);
    free(b);
}
#else
""" + original_destroy + "#endif\n\n"
    resource = resource[:destroy_a] + ios_destroy + resource[destroy_b:]

    upload_start = "static void run_buffer_upload(void *args)"
    upload_end = "/* Bytes the buffers sent (frame statistics):"
    if resource.count(upload_start) != 1 or resource.count(upload_end) != 1:
        raise SystemExit("d3d9_resource.c: pinned run_buffer_upload boundaries changed")
    upload_a, upload_b = resource.index(upload_start), resource.index(upload_end)
    original_upload = resource[upload_a:upload_b]
    ios_upload = """#if defined(VOID_IOS_APP)
static void run_buffer_upload(void *args)
{
    buffer_upload_args *a = (buffer_upload_args *)args;
    d3d_buffer *b = a->b;
    s2r_buffer_upload(b, a->lo, a->length, a->whole != 0, a->unsynchronized != 0,
        (const uint8_t *)(a + 1));
}
#else
""" + original_upload + "#endif\\n\\n"
    resource = resource[:upload_a] + ios_upload + resource[upload_b:]

    resource_path.write_text(resource, encoding="utf-8")
    changes.append("Disable GLES-only EGL persistent-buffer storage on the Vulkan-only iOS target")

    process_path = root / "android/render/s2r_process.c"
    process = process_path.read_text(encoding="utf-8")
    process = replace_once(process, "#include <EGL/egl.h>\n#include <EGL/eglext.h>",
        "/* iOS uses an EAGL ES 3 context for the Vulkan ProcessVertices compatibility path. */",
        "remove Android EGL headers from ProcessVertices context adapter")
    process_start = "static EGLDisplay own_display = EGL_NO_DISPLAY;"
    if process.count(process_start) != 1 or "eglGetCurrentContext()" not in process or "eglMakeCurrent(" not in process:
        raise SystemExit("s2r_process.c: pinned EGL context implementation changed")
    process = process[:process.index(process_start)] + """extern int void_ios_process_context_begin(void);
extern void void_ios_process_context_end(void);

int s2r_process_begin(void)
{
    return void_ios_process_context_begin();
}

void s2r_process_end(void)
{
    void_ios_process_context_end();
}
"""
    process_path.write_text(process, encoding="utf-8")
    changes.append("Replace Android EGL ProcessVertices context with native iOS EAGL wrapper")

    # ProcessVertices is used by preprocessing and portrait/preview rendering.
    # The iOS EAGL context has no drawable by default; a complete 1x1 FBO is
    # required for transform-feedback draws on devices that validate the
    # framebuffer even with GL_RASTERIZER_DISCARD enabled. Reuse its GL objects
    # across calls instead of generating/deleting them for every preview.
    shader_path = root / "android/host/d3d9_shader.c"
    shader = shader_path.read_text(encoding="utf-8")
    shader = replace_once(shader,
        "static void run_process_gl(process_args *a);",
        "extern int void_ios_process_objects(GLuint *vao, GLuint *tf, GLuint *buffer, GLuint *fbo);\nstatic void run_process_gl(process_args *a);",
        "declare persistent iOS ProcessVertices objects")
    shader = replace_once(shader,
        """    GLuint vao, tf, buffer;
    glGenVertexArrays(1, &vao); glBindVertexArray(vao);
    glGenTransformFeedbacks(1, &tf); glBindTransformFeedback(GL_TRANSFORM_FEEDBACK, tf);
    glGenBuffers(1, &buffer); glBindBuffer(GL_TRANSFORM_FEEDBACK_BUFFER, buffer);""",
        """    GLuint vao = 0, tf = 0, buffer = 0, fbo = 0;
    if (!void_ios_process_objects(&vao, &tf, &buffer, &fbo)) {
        free(floats); free(integers);
        a->result = D3DERR_INVALIDCALL;
        return;
    }
    glBindVertexArray(vao);
    glBindTransformFeedback(GL_TRANSFORM_FEEDBACK, tf);
    glBindBuffer(GL_TRANSFORM_FEEDBACK_BUFFER, buffer);""",
        "reuse persistent iOS transform-feedback objects")
    shader = replace_once(shader,
        "    glDeleteBuffers(1, &buffer); glDeleteTransformFeedbacks(1, &tf); glDeleteVertexArrays(1, &vao);",
        "    /* iOS ProcessVertices objects are retained by the private EAGL context. */",
        "retain iOS ProcessVertices objects between preview calls")

    shader = replace_once(shader,
        """        glEnable(GL_RASTERIZER_DISCARD);
        glBeginTransformFeedback(GL_POINTS); glDrawArrays(GL_POINTS, 0, (GLsizei)a->count); glEndTransformFeedback();""",
        """        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        GLenum pv_fbo_status = glCheckFramebufferStatus(GL_FRAMEBUFFER);
        if (pv_fbo_status != GL_FRAMEBUFFER_COMPLETE) {
            NSLog(@"[Sims2][pv] ProcessVertices incomplete FBO before draw: 0x%04x", pv_fbo_status);
            a->result = D3DERR_INVALIDCALL;
            goto restore;
        }
        glEnable(GL_RASTERIZER_DISCARD);
        glBeginTransformFeedback(GL_POINTS);
        GLenum pv_begin_error = glGetError();
        glDrawArrays(GL_POINTS, 0, (GLsizei)a->count);
        GLenum pv_draw_error = glGetError();
        glEndTransformFeedback();
        GLenum pv_end_error = glGetError();
        if (pv_begin_error != GL_NO_ERROR || pv_draw_error != GL_NO_ERROR ||
            pv_end_error != GL_NO_ERROR) {
            NSLog(@"[Sims2][pv] transform-feedback errors begin=0x%04x draw=0x%04x end=0x%04x count=%u",
                  pv_begin_error, pv_draw_error, pv_end_error, a->count);
            a->result = D3DERR_INVALIDCALL;
            goto restore;
        }""",
        "validate FBO and isolate transform-feedback GL errors")


    shader = replace_once(shader,
        """        const float *data = glMapBufferRange(GL_TRANSFORM_FEEDBACK_BUFFER, 0, (GLsizeiptr)bytes, GL_MAP_READ_BIT);
        if (data) {""",
        """        const float *data = glMapBufferRange(GL_TRANSFORM_FEEDBACK_BUFFER, 0, (GLsizeiptr)bytes, GL_MAP_READ_BIT);
        GLenum pv_map_error = glGetError();
        if (!data || pv_map_error != GL_NO_ERROR)
            void_log("[pv] transform-feedback map failed data=%p error=%X bytes=%zu", (void *)data, pv_map_error, bytes);
        if (data) {""",
        "diagnose transform-feedback readback map")
    shader = replace_once(shader,
        """            GLboolean valid = glUnmapBuffer(GL_TRANSFORM_FEEDBACK_BUFFER);
            GLenum error = glGetError();""",
        """            GLboolean valid = glUnmapBuffer(GL_TRANSFORM_FEEDBACK_BUFFER);
            GLenum error = glGetError();
            if (!valid || error != GL_NO_ERROR)
                void_log("[pv] transform-feedback unmap failed valid=%d error=%X", valid, error);""",
        "diagnose transform-feedback readback unmap")

    shader_path.write_text(shader, encoding="utf-8")
    changes.append("Give iOS ProcessVertices a complete offscreen framebuffer and reuse its VAO/transform-feedback/output-buffer objects")

    present_path = root / "android/render/s2r_present.c"
    present = present_path.read_text(encoding="utf-8")
    present = replace_once(present,
        """        enabled = profile && !strncmp(profile, "userdata-qa-", 12) && profile[12];""",
        """#if defined(VOID_IOS_APP)
        enabled = 1; /* Log slow iOS frames even when the data folder is not a QA profile. */
#else
        enabled = profile && !strncmp(profile, "userdata-qa-", 12) && profile[12];
#endif""",
        "enable detailed slow-frame breakdowns on iOS")
    present_path.write_text(present, encoding="utf-8")
    changes.append("Enable per-slow-frame game/render CPU, waits, draw, upload, shader-link and present diagnostics on iOS")

    thread_path = root / "android/host/d3d9_thread.c"
    thread = thread_path.read_text(encoding="utf-8")
    thread = replace_once(thread, '#include "d3d9_rt_cores.inc"',
        '#if !defined(VOID_IOS_APP)\n#include "d3d9_rt_cores.inc"\n#endif',
        "exclude Linux CPU-set topology helpers from iOS")
    affinity_start = "/* Drop the inherited guest mask after EGL setup so driver workers keep it. */"
    affinity_end = "void d3d_rt_apply_cores(void)"
    if thread.count(affinity_start) != 1 or thread.count(affinity_end) != 1:
        raise SystemExit("d3d9_thread.c: expected one render-thread CPU affinity block")
    a0, a1 = thread.index(affinity_start), thread.index(affinity_end)
    affinity = thread[a0:a1]
    if "static void leave_game_cores(void)" not in affinity:
        raise SystemExit("d3d9_thread.c: CPU affinity block changed")
    thread = thread[:a0] + "#if !defined(VOID_IOS_APP)\n" + affinity + "#else\nstatic void leave_game_cores(void) {}\n#endif\n\n" + thread[a1:]
    thread = replace_once(thread, "    atomic_store(&render_tid, (int)gettid());",
        "#if defined(VOID_IOS_APP)\n    atomic_store(&render_tid, 0);\n#else\n    atomic_store(&render_tid, (int)gettid());\n#endif",
        "remove Linux gettid dependency from iOS render thread")
    thread = replace_once(thread, '    pthread_setname_np(pthread_self(), "s2-render");',
        '#if defined(VOID_IOS_APP)\n    pthread_setname_np("s2-render");\n#else\n    pthread_setname_np(pthread_self(), "s2-render");\n#endif',
        "use Darwin pthread_setname_np ABI for iOS render thread")
    thread_path.write_text(thread, encoding="utf-8")
    changes.append("Replace Linux render-thread CPU affinity and gettid with Darwin scheduler behavior")

    present_path = root / "android/render/s2r_present.c"
    present = present_path.read_text(encoding="utf-8")
    present = replace_once(present,
        "        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &until, NULL) == EINTR) {}",
        """#if defined(VOID_IOS_APP)
        const uint64_t target_ns = (uint64_t)until.tv_sec * 1000000000ull + (uint64_t)until.tv_nsec;
        for (;;) {
            uint64_t current_ns = void_monotonic_ns();
            if (current_ns >= target_ns) break;
            uint64_t remaining_ns = target_ns - current_ns;
            struct timespec delay = {
                (time_t)(remaining_ns / 1000000000ull),
                (long)(remaining_ns % 1000000000ull)
            };
            if (!nanosleep(&delay, NULL)) break;
            if (errno != EINTR) break;
        }
#else
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &until, NULL) == EINTR) {}
#endif""",
        "replace Linux absolute clock_nanosleep with Darwin monotonic nanosleep loop")
    present_path.write_text(present, encoding="utf-8")
    changes.append("Use monotonic relative nanosleep pacing on iOS instead of Linux clock_nanosleep")

    device_path = root / "android/host/d3d9_device.c"
    device = device_path.read_text(encoding="utf-8")
    device = replace_once(device,
        "        if (d->frame == 2) void_perf_hint_start((int32_t)gettid(), (int32_t)d3d_rt_render_tid(), frame_budget_ns());",
        "#if !defined(VOID_IOS_APP)\n        if (d->frame == 2) void_perf_hint_start((int32_t)gettid(), (int32_t)d3d_rt_render_tid(), frame_budget_ns());\n#endif",
        "disable Android-only performance-hint thread ID call on iOS")
    device_path.write_text(device, encoding="utf-8")
    changes.append("Disable Android-only perf hint TID lookup in the shared D3D9 present path")

    d3d_header_path = root / "android/host/d3d9_internal.h"
    d3d_header = d3d_header_path.read_text(encoding="utf-8")
    d3d_header = replace_once(
        d3d_header,
        "#include <GLES3/gl32.h>\n#include <GLES2/gl2ext.h>",
        "#if defined(VOID_IOS_APP)\n#include <OpenGLES/ES3/gl.h>\n#include <OpenGLES/ES3/glext.h>\n#else\n#include <GLES3/gl32.h>\n#include <GLES2/gl2ext.h>\n#endif",
        "use Apple OpenGL ES 3 declarations for shared D3D9 types without building the GLES renderer",
    )
    d3d_header_path.write_text(d3d_header, encoding="utf-8")
    changes.append("Use Apple OpenGL ES 3 headers for legacy GL types in the shared D3D9 ABI")

    # Use the upstream S2TC cache on iOS. The converter and ETC2 encoder are
    # linked into the app; no Android .so is loaded at runtime.
    texcache_path = root / "android/host/d3d9_texcache.c"
    texcache = texcache_path.read_text(encoding="utf-8")
    typedef_anchor = """typedef int (*encode_fn)(int, const uint8_t *, uint32_t, uint32_t, uint8_t *);
typedef void (*decode_fn)(int, const uint8_t *, uint32_t, uint32_t, uint8_t *);
static encode_fn encoder;
static decode_fn decoder;"""
    typedef_replacement = typedef_anchor + """
#if defined(__APPLE__)
extern int s2texconv_encode_rgba(int, const uint8_t *, uint32_t, uint32_t, uint8_t *);
extern void s2texconv_decode_dxt(int, const uint8_t *, uint32_t, uint32_t, uint8_t *);
#endif"""
    texcache = replace_once(texcache, typedef_anchor, typedef_replacement,
        "declare statically linked Apple texture codec")
    load_anchor = """static int load_codec(void)
{
    static int tried;
    if (!tried) {
        tried = 1;
        void *lib = dlopen("libs2texconv.so", RTLD_NOW | RTLD_LOCAL);
        Dl_info self;
        if (!lib && dladdr((void *)d3d_texcache_encode, &self) && self.dli_fname) {
            /* A development library loaded from the app's files folder: its sibling. */
            char path[1024];
            snprintf(path, sizeof path, "%s", self.dli_fname);
            char *slash = strrchr(path, '/');
            if (slash) {
                snprintf(slash + 1, sizeof path - (size_t)(slash + 1 - path), "libs2texconv.so");
                lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
            }
        }
        if (lib) {
            encoder = (encode_fn)dlsym(lib, "s2texconv_encode_rgba");
            decoder = (decode_fn)dlsym(lib, "s2texconv_decode_dxt");
        }
        if (!encoder || !decoder) void_log("[texcache] libs2texconv.so encoder unavailable: %s", lib ? "symbols" : dlerror());
    }
    return encoder && decoder;
}"""
    load_replacement = """static int load_codec(void)
{
    static int tried;
    if (!tried) {
        tried = 1;
#if defined(__APPLE__)
        encoder = s2texconv_encode_rgba;
        decoder = s2texconv_decode_dxt;
#else
        void *lib = dlopen("libs2texconv.so", RTLD_NOW | RTLD_LOCAL);
        Dl_info self;
        if (!lib && dladdr((void *)d3d_texcache_encode, &self) && self.dli_fname) {
            /* A development library loaded from the app's files folder: its sibling. */
            char path[1024];
            snprintf(path, sizeof path, "%s", self.dli_fname);
            char *slash = strrchr(path, '/');
            if (slash) {
                snprintf(slash + 1, sizeof path - (size_t)(slash + 1 - path), "libs2texconv.so");
                lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
            }
        }
        if (lib) {
            encoder = (encode_fn)dlsym(lib, "s2texconv_encode_rgba");
            decoder = (decode_fn)dlsym(lib, "s2texconv_decode_dxt");
        }
        if (!encoder || !decoder) void_log("[texcache] libs2texconv.so encoder unavailable: %s", lib ? "symbols" : dlerror());
#endif
    }
    return encoder && decoder;
}"""
    texcache = replace_once(texcache, load_anchor, load_replacement,
        "use statically linked ETC2 codec on Apple and retain dlopen on Android")
    texcache_path.write_text(texcache, encoding="utf-8")
    changes.append("Enable the upstream S2TC cache on iOS with statically linked ETC2 codec and RGBA8 fallback for cache misses")

    REPORT.write_text(json.dumps({
        "upstream": "phys-winner/pc_decomp_ts2",
        "scope": "ephemeral CI checkout only; Android Vulkan WSI replaced by VK_EXT_metal_surface, with portability handling and native ETC2 cache/codec support",
        "changes": changes,
        "renderer_files": ["android/render/s2r_vulkan.c", "android/render/s2r_vkdriver.c", "android/render/s2r_process.c", "android/host/d3d9_shader.c", "android/host/d3d9_texcache.c"],
        "not_implemented": [
            "UIKit lifecycle and renderer-thread synchronization validation on a physical device",
            "VK_KHR_portability_subset capability/property and feature behavior validation on iOS hardware",
            "shared D3D9 frontend and shader library full source link",
            "iPhone 12 first-run ETC2 conversion time, cache hit rate, GPU upload performance and visual parity validation",
        "iPhone 12 ProcessVertices transform-feedback and Neighborhood-preview runtime validation",
        ],
    }, indent=2) + "\n")

if __name__ == "__main__":
    main()
