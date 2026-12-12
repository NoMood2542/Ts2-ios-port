#!/usr/bin/env python3
"""Apply narrowly scoped Emscripten compatibility guards to the pinned Sims 2 source."""
from pathlib import Path
import argparse

def replace_once(path: Path, old: str, new: str, label: str) -> None:
    source = path.read_text(encoding="utf-8")
    if new in source:
        print(f"ALREADY_PATCHED: {label}")
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"PATCH_REFUSED: {label}: expected one anchor, found {count}")
    path.write_text(source.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"PATCHED: {label}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    root = Path(ap.parse_args().root)

    core = root / "android/host/core.c"
    native_bt = """typedef struct { uintptr_t pcs[48]; int count; } bt_state;

static _Unwind_Reason_Code bt_step(struct _Unwind_Context *context, void *arg)
{
    bt_state *s = (bt_state *)arg;
    uintptr_t pc = _Unwind_GetIP(context);
    if (pc && s->count < 48) s->pcs[s->count++] = pc;
    return s->count < 48 ? _URC_NO_REASON : _URC_END_OF_STACK;
}

void void_backtrace(const char *why)
{
    bt_state s;
    s.count = 0;
    _Unwind_Backtrace(bt_step, &s);
    Dl_info info;
    uintptr_t base = 0;
    if (dladdr((void *)void_backtrace, &info)) base = (uintptr_t)info.dli_fbase;
    char line[1024];
    size_t n = 0;
    for (int i = 0; i < s.count && n < sizeof line - 24; ++i)
        n += (size_t)snprintf(line + n, sizeof line - n, " 0x%lx", (unsigned long)(s.pcs[i] - base));
    void_log("[bt] %s:%s", why ? why : "", line);
}"""
    wasm_bt = """#ifndef __EMSCRIPTEN__
""" + native_bt + """
#else
void void_backtrace(const char *why)
{
    void_log("[bt] %s: native unwind/backtrace is unavailable in WebAssembly", why ? why : "");
}
#endif"""
    replace_once(core, native_bt, wasm_bt, "omit native unwinder from WebAssembly")

    renderer_core = root / "android/render/s2r_core.c"
    replace_once(renderer_core, "    if (vk_kind >= 0) s2r_set_vk_kind(vk_kind);",
                 "#ifndef __EMSCRIPTEN__\n    if (vk_kind >= 0) s2r_set_vk_kind(vk_kind);\n#endif",
                 "omit Vulkan selector call from WebAssembly")

    for path in (root / "android/host/d3d9_gl.c", root / "android/render/s2r_process.c"):
        replace_once(path, "#include <EGL/egl.h>",
                     "#include <EGL/egl.h>\n#ifdef __EMSCRIPTEN__\n#include \"wasm_egl_shim.h\"\n#endif",
                     f"route {path.name} pbuffer calls through EGL shim")

    for path in (root / "android/host/d3d9_gl.c", root / "android/render/s2r_gles.c"):
        replace_once(path, "#include <EGL/eglext.h>",
                     "#include <EGL/eglext.h>\n#ifdef __EMSCRIPTEN__\n#include \"wasm_gl_compat.h\"\n#endif",
                     f"route {path.name} unsupported GLES calls through WebGL compatibility")

    resource = root / "android/host/d3d9_resource.c"
    replace_once(resource, "#include <EGL/egl.h>",
                 "#include <EGL/egl.h>\n#ifdef __EMSCRIPTEN__\n#include \"wasm_gl_compat.h\"\n#endif",
                 "route resource barriers through WebGL compatibility")
    replace_once(resource, """static void buffer_storage_init(void)
{
    if (atomic_load_explicit(&buffer_persistent, memory_order_relaxed) >= 0) return;""",
                 """static void buffer_storage_init(void)
{
#ifdef __EMSCRIPTEN__
    atomic_store_explicit(&buffer_subdata, 0, memory_order_relaxed);
    atomic_store_explicit(&buffer_persistent, 0, memory_order_relaxed);
    return;
#endif
    if (atomic_load_explicit(&buffer_persistent, memory_order_relaxed) >= 0) return;""",
                 "disable unsupported persistent buffer storage in WebAssembly")

    gles = root / "android/render/s2r_gles.c"
    replace_once(gles,
                 '    G.buffer_storage = has_ext("GL_EXT_buffer_storage") ? (s2r_buffer_storage_fn)eglGetProcAddress("glBufferStorageEXT") : NULL;',
                 '#ifdef __EMSCRIPTEN__\n    G.buffer_storage = NULL;\n#else\n    G.buffer_storage = has_ext("GL_EXT_buffer_storage") ? (s2r_buffer_storage_fn)eglGetProcAddress("glBufferStorageEXT") : NULL;\n#endif',
                 "disable persistent GLES mapping on WebGL 2")

if __name__ == "__main__":
    main()
