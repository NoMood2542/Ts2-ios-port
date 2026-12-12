#include <emscripten.h>
#include <stdint.h>
#include <stdlib.h>

EM_JS(void, ufront_register_backend_js, (uintptr_t backend), {
    if (!Module.UE || !Module.UE.fs || !Module.UE.fs.backend)
        throw new Error("Nagori WasmFS backend table is not initialized");
    wasmFS$backends[backend] = Module.UE.fs.backend;
});

EM_JS(void, ufront_set_pending_js, (const char *path), {
    if (!Module.UE || !Module.UE.fs || !Module.UE.fs.backend)
        throw new Error("Nagori WasmFS backend table is not initialized");
    Module.UE.fs.backend.pendingPath = path ? UTF8ToString(path) : null;
});

EMSCRIPTEN_KEEPALIVE void ufront_wasmfs_register(uintptr_t backend) {
    ufront_register_backend_js(backend);
}

EMSCRIPTEN_KEEPALIVE void ufront_wasmfs_set_pending(const char *path) {
    ufront_set_pending_js(path);
}
