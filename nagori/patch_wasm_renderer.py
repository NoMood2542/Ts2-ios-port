#!/usr/bin/env python3
"""Adapt the pinned Android EGL renderer to Emscripten's single WebGL surface."""
from pathlib import Path
import argparse

def replace_once(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"ALREADY_PATCHED: {label}")
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"PATCH_REFUSED: {label}: expected one anchor, found {count}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    print(f"PATCHED: {label}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    root = Path(ap.parse_args().root)
    core = root / "android/render/s2r_core.c"
    replace_once(core, "#include <jni.h>", "#ifndef __EMSCRIPTEN__\n#include <jni.h>\n#endif", "omit Android JNI include")
    replace_once(core, "JNIEXPORT void JNICALL Java_org_sims2_port_GameActivity_nativeRenderer(",
                 "#ifndef __EMSCRIPTEN__\nJNIEXPORT void JNICALL Java_org_sims2_port_GameActivity_nativeRenderer(", "guard Android renderer JNI")
    replace_once(core, "/* The app's private cache folder (empty before nativeRenderer): the GLES program binaries go there too. */",
                 "#endif\n/* The app's private cache folder (empty before nativeRenderer): the GLES program binaries go there too. */", "close renderer JNI guard")
    replace_once(core, "selected = property_override(selected);",
                 "selected = property_override(selected);\\n#ifdef __EMSCRIPTEN__\\n    selected = S2R_BACKEND_GLES;\\n#endif",
                 "force GLES backend selection for Emscripten")
    replace_once(core,
                 "device.be = selected == S2R_BACKEND_VULKAN ? &s2r_vulkan_backend : &s2r_gles_backend;",
                 "#ifdef __EMSCRIPTEN__\\n    device.be = &s2r_gles_backend;\\n#else\\n    device.be = selected == S2R_BACKEND_VULKAN ? &s2r_vulkan_backend : &s2r_gles_backend;\\n#endif",
                 "remove excluded Vulkan backend reference from Emscripten")

    active_jni = """JNIEXPORT jint JNICALL Java_org_sims2_port_GameActivity_nativeRendererActive(JNIEnv *env, jclass type)
{
    (void)env; (void)type;
    if (!g_d3d_device || !active) return -1;
    if (device.backend_kind == S2R_BACKEND_VULKAN) {
        int driver = s2r_vk_active_driver();
        return driver == S2R_VK_TURNIP ? 3 : driver == S2R_VK_PANVK ? 4 : 2;
    }
    return 1;
}"""
    replace_once(core, active_jni, "#ifndef __EMSCRIPTEN__\n" + active_jni + "\n#endif", "guard Android active-renderer JNI")

    gles = root / "android/render/s2r_gles.c"
    replace_once(gles, "#include <EGL/egl.h>",
                 "#include <EGL/egl.h>\n#ifdef __EMSCRIPTEN__\n#include \"wasm_egl_shim.h\"\n#endif",
                 "route EGL calls through direct WebGL context shim")
    old_make = """static int make_surface(void)
{
    uint32_t serial = 0;
    if (G.surface != EGL_NO_SURFACE) {
        eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context);
        eglDestroySurface(G.display, G.surface);
        G.surface = EGL_NO_SURFACE;
    }
    if (G.window) { ANativeWindow_release(G.window); G.window = NULL; }
    ANativeWindow *window = (ANativeWindow *)void_android_window_acquire(&serial);
    G.window_serial = serial;
    if (window) {
        G.window = window;
        G.surface = eglCreateWindowSurface(G.display, G.config, (EGLNativeWindowType)window, NULL);
        if (G.surface == EGL_NO_SURFACE || !eglMakeCurrent(G.display, G.surface, G.surface, G.context)) {
            EGLint error = eglGetError();
            if (error == EGL_CONTEXT_LOST) s2r_renderer_lost("eglMakeCurrent: EGL_CONTEXT_LOST (0x300E)");
            LOGGL("window surface failed %04X", error);
            s2r_fail_note("OpenGL ES: %s failed (EGL error 0x%04X)", G.surface == EGL_NO_SURFACE ? "eglCreateWindowSurface" : "eglMakeCurrent", error);
            if (G.surface != EGL_NO_SURFACE) eglDestroySurface(G.display, G.surface);
            G.surface = EGL_NO_SURFACE;
            eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context);
        } else LOGGL("presenting into window %ux%u (serial %u)", ANativeWindow_getWidth(window), ANativeWindow_getHeight(window), serial);
        G.swap_applied = -1;
    } else eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context);
    void_android_window_ack(serial);
    G.cur_fbo = (GLuint)-1;
    return G.surface != EGL_NO_SURFACE;
}"""
    new_make = """static int make_surface(void)
{
#ifdef __EMSCRIPTEN__
    if (G.surface != EGL_NO_SURFACE) eglDestroySurface(G.display, G.surface);
    G.pbuffer = EGL_NO_SURFACE;
    G.surface = eglCreateWindowSurface(G.display, G.config, (EGLNativeWindowType)0, NULL);
    if (G.surface == EGL_NO_SURFACE || !eglMakeCurrent(G.display, G.surface, G.surface, G.context)) {
        EGLint error = eglGetError();
        s2r_fail_note("WebGL: default canvas surface/current failed (EGL error 0x%04X)", error);
        if (G.surface != EGL_NO_SURFACE) eglDestroySurface(G.display, G.surface);
        G.surface = EGL_NO_SURFACE;
    }
    G.swap_applied = -1;
    G.cur_fbo = (GLuint)-1;
    return G.surface != EGL_NO_SURFACE;
#else
    uint32_t serial = 0;
    if (G.surface != EGL_NO_SURFACE) {
        eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context);
        eglDestroySurface(G.display, G.surface);
        G.surface = EGL_NO_SURFACE;
    }
    if (G.window) { ANativeWindow_release(G.window); G.window = NULL; }
    ANativeWindow *window = (ANativeWindow *)void_android_window_acquire(&serial);
    G.window_serial = serial;
    if (window) {
        G.window = window;
        G.surface = eglCreateWindowSurface(G.display, G.config, (EGLNativeWindowType)window, NULL);
        if (G.surface == EGL_NO_SURFACE || !eglMakeCurrent(G.display, G.surface, G.surface, G.context)) {
            EGLint error = eglGetError();
            if (error == EGL_CONTEXT_LOST) s2r_renderer_lost("eglMakeCurrent: EGL_CONTEXT_LOST (0x300E)");
            LOGGL("window surface failed %04X", error);
            s2r_fail_note("OpenGL ES: %s failed (EGL error 0x%04X)", G.surface == EGL_NO_SURFACE ? "eglCreateWindowSurface" : "eglMakeCurrent", error);
            if (G.surface != EGL_NO_SURFACE) eglDestroySurface(G.display, G.surface);
            G.surface = EGL_NO_SURFACE;
            eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context);
        } else LOGGL("presenting into window %ux%u (serial %u)", ANativeWindow_getWidth(window), ANativeWindow_getHeight(window), serial);
        G.swap_applied = -1;
    } else eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context);
    void_android_window_ack(serial);
    G.cur_fbo = (GLuint)-1;
    return G.surface != EGL_NO_SURFACE;
#endif
}"""
    replace_once(gles, old_make, new_make, "use Emscripten default EGL canvas surface")

    old_current = """static int window_still_current(void)
{
    uint32_t serial = 0;
    void *current = void_android_window_current(&serial, 0);
    if (current) ANativeWindow_release((ANativeWindow *)current);
    return current && G.window && serial == G.window_serial;
}"""
    new_current = """static int window_still_current(void)
{
#ifdef __EMSCRIPTEN__
    return G.surface != EGL_NO_SURFACE;
#else
    uint32_t serial = 0;
    void *current = void_android_window_current(&serial, 0);
    if (current) ANativeWindow_release((ANativeWindow *)current);
    return current && G.window && serial == G.window_serial;
#endif
}"""
    replace_once(gles, old_current, new_current, "remove Android surface tracking")

    old_follow = """static void follow_window(void)
{
    uint32_t serial = 0;
    void *current = void_android_window_current(&serial, 0);   /* an acquired reference */
    int changed = serial != G.window_serial || (current != NULL) != (G.window != NULL);
    if (current) ANativeWindow_release((ANativeWindow *)current);
    if (changed) make_surface();
}"""
    new_follow = """static void follow_window(void)
{
#ifndef __EMSCRIPTEN__
    uint32_t serial = 0;
    void *current = void_android_window_current(&serial, 0);   /* an acquired reference */
    int changed = serial != G.window_serial || (current != NULL) != (G.window != NULL);
    if (current) ANativeWindow_release((ANativeWindow *)current);
    if (changed) make_surface();
#endif
}"""
    replace_once(gles, old_follow, new_follow, "disable Android window replacement tracking")

    replace_once(gles, """#ifdef VOID_DESKTOP_TEST
        EGL_PBUFFER_BIT,
#else
        EGL_WINDOW_BIT | EGL_PBUFFER_BIT,
#endif""",
        """#if defined(__EMSCRIPTEN__)
        EGL_WINDOW_BIT,
#elif defined(VOID_DESKTOP_TEST)
        EGL_PBUFFER_BIT,
#else
        EGL_WINDOW_BIT | EGL_PBUFFER_BIT,
#endif""", "select WebGL window surface config")

    old_ctx = """    for (int minor = !strcmp(gles_cap, "3.1") ? 1 : 2; minor >= 1 && !G.context; --minor) {
        const EGLint ctx[] = { EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, minor, EGL_NONE };
        G.context = eglCreateContext(G.display, G.config, EGL_NO_CONTEXT, ctx);
        if (G.context) G.gles_minor = minor;
    }"""
    new_ctx = """#ifdef __EMSCRIPTEN__
    const EGLint ctx[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE };
    G.context = eglCreateContext(G.display, G.config, EGL_NO_CONTEXT, ctx);
    G.gles_minor = 0;
#else
    for (int minor = !strcmp(gles_cap, "3.1") ? 1 : 2; minor >= 1 && !G.context; --minor) {
        const EGLint ctx[] = { EGL_CONTEXT_MAJOR_VERSION, 3, EGL_CONTEXT_MINOR_VERSION, minor, EGL_NONE };
        G.context = eglCreateContext(G.display, G.config, EGL_NO_CONTEXT, ctx);
        if (G.context) G.gles_minor = minor;
    }
#endif"""
    replace_once(gles, old_ctx, new_ctx, "request WebGL 2 GLES 3 context")

    old_pb = """    int pbuffer_width = 16, pbuffer_height = 16;
#ifdef VOID_DESKTOP_TEST
    s2_physical_size(&pbuffer_width, &pbuffer_height);
#endif
    const EGLint pb[] = { EGL_WIDTH, pbuffer_width, EGL_HEIGHT, pbuffer_height, EGL_NONE };
    G.pbuffer = eglCreatePbufferSurface(G.display, G.config, pb);
    G.surface = EGL_NO_SURFACE;
    if (G.pbuffer == EGL_NO_SURFACE || !eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context)) {
        s2r_fail_note("OpenGL ES: pbuffer/current failed (EGL error 0x%04X)", eglGetError());
        return 0;
    }
    G.thread = gettid();
    uint32_t serial = 0;
    void *first = void_android_window_current(&serial, 1);   /* waits for the first window */
    if (first) ANativeWindow_release((ANativeWindow *)first);
    /* The first window's surface: without it nothing can be shown (a window gone again meanwhile is no failure). */
    if (!make_surface() && window_still_current()) return 0;"""
    new_pb = """#ifdef __EMSCRIPTEN__
    G.pbuffer = EGL_NO_SURFACE;
    G.surface = EGL_NO_SURFACE;
    G.thread = gettid();
    if (!make_surface()) return 0;
#else
    int pbuffer_width = 16, pbuffer_height = 16;
#ifdef VOID_DESKTOP_TEST
    s2_physical_size(&pbuffer_width, &pbuffer_height);
#endif
    const EGLint pb[] = { EGL_WIDTH, pbuffer_width, EGL_HEIGHT, pbuffer_height, EGL_NONE };
    G.pbuffer = eglCreatePbufferSurface(G.display, G.config, pb);
    G.surface = EGL_NO_SURFACE;
    if (G.pbuffer == EGL_NO_SURFACE || !eglMakeCurrent(G.display, G.pbuffer, G.pbuffer, G.context)) {
        s2r_fail_note("OpenGL ES: pbuffer/current failed (EGL error 0x%04X)", eglGetError());
        return 0;
    }
    G.thread = gettid();
    uint32_t serial = 0;
    void *first = void_android_window_current(&serial, 1);   /* waits for the first window */
    if (first) ANativeWindow_release((ANativeWindow *)first);
    /* The first window's surface: without it nothing can be shown (a window gone again meanwhile is no failure). */
    if (!make_surface() && window_still_current()) return 0;
#endif"""
    replace_once(gles, old_pb, new_pb, "skip unsupported Emscripten pbuffer setup")

    link_start = "static int linkers_ready(void)\n{"
    link_end = "    return L.state > 0;\n}"
    text = gles.read_text(encoding="utf-8")
    if "Emscripten uses the single EGL context" not in text:
        a = text.find(link_start)
        b = text.find(link_end, a)
        if a < 0 or b < 0:
            raise SystemExit("PATCH_REFUSED: linker setup anchors changed")
        b += len(link_end)
        original = text[a:b]
        body = original[len(link_start):]
        body = body[:body.rfind(link_end)] if link_end in body else body
        replacement = link_start + """
#ifdef __EMSCRIPTEN__
    /* Emscripten EGL supports one context/surface and no pbuffers. */
    return 0;
#else
""" + body + """
#endif
}"""
        gles.write_text(text[:a] + replacement + text[b:], encoding="utf-8", newline="\n")
        print("PATCHED: Emscripten uses the single EGL context")
    else:
        print("ALREADY_PATCHED: Emscripten single EGL context")

if __name__ == "__main__":
    main()
