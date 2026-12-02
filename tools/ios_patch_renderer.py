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
        """#if defined(VOID_IOS_APP)
    if (void_ios_frame_presented) void_ios_frame_presented();
#else
    if (void_android_frame_presented) void_android_frame_presented();
#endif""", "route first-present notification through iOS bridge")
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

    core_path = root / "android/render/s2r_core.c"
    core = core_path.read_text(encoding="utf-8")
    core = replace_once(core,
        "static int selected = S2R_BACKEND_GLES;   /* native OpenGL ES until JNI chooses GLES or Vulkan */",
        """#if defined(VOID_IOS_APP)
static int selected = S2R_BACKEND_VULKAN;
#else
static int selected = S2R_BACKEND_GLES;   /* native OpenGL ES until JNI chooses GLES or Vulkan */
#endif""",
        "select Vulkan by default on iOS")
    core = replace_once(core,
        """static int s2r_native_backend(int backend)
{
    return backend == S2R_BACKEND_VULKAN ? S2R_BACKEND_VULKAN : S2R_BACKEND_GLES;
}""",
        """static int s2r_native_backend(int backend)
{
#if defined(VOID_IOS_APP)
    (void)backend;
    return S2R_BACKEND_VULKAN;
#else
    return backend == S2R_BACKEND_VULKAN ? S2R_BACKEND_VULKAN : S2R_BACKEND_GLES;
#endif
}""",
        "force Vulkan for all iOS renderer selections")
    property_start = "/* debug.s2.renderer=gles|vulkan|vulkan-turnip|vulkan-panvk"
    property_end = "\\nint s2r_init(d3d_device *mirror)"
    if core.count(property_start) != 1 or core.count(property_end) != 1:
        raise SystemExit("s2r_core.c: Android property override boundaries changed")
    p0, p1 = core.index(property_start), core.index(property_end)
    property_block = core[p0:p1]
    core = core[:p0] + "#if !defined(VOID_IOS_APP)\\n" + property_block + "#endif\\n" + core[p1:]
    core = replace_once(core, "    selected = property_override(selected);",
        "#if defined(VOID_IOS_APP)\\n    selected = S2R_BACKEND_VULKAN;\\n#else\\n    selected = property_override(selected);\\n#endif",
        "bypass Android renderer property on iOS")
    core = replace_once(core,
        "    device.be = selected == S2R_BACKEND_VULKAN ? &s2r_vulkan_backend : &s2r_gles_backend;",
        "#if defined(VOID_IOS_APP)\\n    device.be = &s2r_vulkan_backend;\\n#else\\n    device.be = selected == S2R_BACKEND_VULKAN ? &s2r_vulkan_backend : &s2r_gles_backend;\\n#endif",
        "link only the Vulkan backend on iOS")
    core_path.write_text(core, encoding="utf-8")
    changes.append("Force the iOS renderer to Vulkan and compile out the Android GLES backend selection")

    REPORT.write_text(json.dumps({
        "upstream": "phys-winner/pc_decomp_ts2",
        "scope": "ephemeral CI checkout only; Android Vulkan WSI replaced by VK_EXT_metal_surface, with portability extension handling",
        "changes": changes,
        "renderer_files": ["android/render/s2r_vulkan.c", "android/render/s2r_vkdriver.c", "android/render/s2r_process.c"],
        "not_implemented": [
            "UIKit lifecycle and renderer-thread synchronization validation on a physical device",
            "VK_KHR_portability_subset capability/property and feature behavior validation on iOS hardware",
            "shared D3D9 frontend and shader library full source link",
        ],
    }, indent=2) + "\n")

if __name__ == "__main__":
    main()
