#include "wasm_egl_shim.h"
#include <emscripten/html5.h>
#include <emscripten.h>
#include <stdint.h>

EM_JS(void, nagori_send_frame, (), {
    if (typeof ENVIRONMENT_IS_PTHREAD === "undefined" || !ENVIRONMENT_IS_PTHREAD) return;
    try {
        var canvas = Module.canvas;
        if (!canvas || typeof canvas.transferToImageBitmap !== "function") return;
        var bitmap = canvas.transferToImageBitmap();
        if (bitmap) self.postMessage({nagoriFrame: bitmap}, [bitmap]);
    } catch (error) {
        self.postMessage({nagoriFrameError: String(error && error.message || error)});
    }
});

static EMSCRIPTEN_WEBGL_CONTEXT_HANDLE webgl_context;
static int webgl_context_failed;
static __thread EGLContext current_egl_context;

EGLContext wasm_eglGetCurrentContext(void) { return current_egl_context; }

EGLDisplay wasm_eglGetDisplay(EGLNativeDisplayType native_display) {
    (void)native_display;
    return (EGLDisplay)(uintptr_t)1;
}
EGLBoolean wasm_eglInitialize(EGLDisplay display,EGLint *major,EGLint *minor) {
    (void)display;
    if(major) *major=1;
    if(minor) *minor=4;
    return EGL_TRUE;
}
EGLBoolean wasm_eglChooseConfig(EGLDisplay display,const EGLint *attributes,
                                EGLConfig *configs,EGLint size,EGLint *count) {
    (void)display; (void)attributes;
    if(configs && size>0) configs[0]=(EGLConfig)(uintptr_t)1;
    if(count) *count=1;
    return EGL_TRUE;
}
EGLContext wasm_eglCreateContext(EGLDisplay display,EGLConfig config,
                                 EGLContext share,const EGLint *attributes) {
    (void)display; (void)config; (void)share; (void)attributes;
    if(webgl_context) return (EGLContext)(uintptr_t)webgl_context;
    EmscriptenWebGLContextAttributes attr;
    emscripten_webgl_init_context_attributes(&attr);
    attr.majorVersion=2;
    attr.minorVersion=0;
    attr.alpha=1;
    attr.depth=1;
    attr.stencil=1;
    attr.antialias=0;
    attr.enableExtensionsByDefault=1;
    attr.explicitSwapControl=1;
    attr.proxyContextToMainThread=EMSCRIPTEN_WEBGL_CONTEXT_PROXY_DISALLOW;
    webgl_context=emscripten_webgl_create_context("#canvas",&attr);
    if(webgl_context<=0) {
        webgl_context_failed=1;
        webgl_context=0;
        return EGL_NO_CONTEXT;
    }
    return (EGLContext)(uintptr_t)webgl_context;
}
EGLSurface wasm_eglCreateWindowSurface(EGLDisplay display,EGLConfig config,
                                       EGLNativeWindowType window,const EGLint *attributes) {
    (void)display; (void)config; (void)window; (void)attributes;
    return (EGLSurface)(uintptr_t)1;
}
EGLSurface wasm_eglCreatePbufferSurface(EGLDisplay display,EGLConfig config,const EGLint *attributes) {
    (void)display; (void)config; (void)attributes;
    return EGL_NO_SURFACE;
}
EGLBoolean wasm_eglMakeCurrent(EGLDisplay display,EGLSurface draw,EGLSurface read,EGLContext context) {
    (void)display; (void)draw; (void)read;
    if(context==EGL_NO_CONTEXT) { current_egl_context=EGL_NO_CONTEXT; return EGL_TRUE; }
    EMSCRIPTEN_WEBGL_CONTEXT_HANDLE handle=(EMSCRIPTEN_WEBGL_CONTEXT_HANDLE)(uintptr_t)context;
    if(emscripten_webgl_make_context_current(handle)!=EMSCRIPTEN_RESULT_SUCCESS) return EGL_FALSE;
    current_egl_context=context;
    return EGL_TRUE;
}
EGLBoolean wasm_eglSwapBuffers(EGLDisplay display,EGLSurface surface) {
    (void)display; (void)surface;
    if(emscripten_webgl_commit_frame()!=EMSCRIPTEN_RESULT_SUCCESS) return EGL_FALSE;
    nagori_send_frame();
    return EGL_TRUE;
}
EGLBoolean wasm_eglQuerySurface(EGLDisplay display,EGLSurface surface,EGLint attribute,EGLint *value) {
    (void)display; (void)surface;
    if(!value) return EGL_FALSE;
    int width=1024,height=768;
    if(emscripten_get_canvas_element_size("#canvas",&width,&height)!=EMSCRIPTEN_RESULT_SUCCESS) {
        width=1024; height=768;
    }
    if(attribute==EGL_WIDTH) *value=width;
    else if(attribute==EGL_HEIGHT) *value=height;
    else *value=0;
    return EGL_TRUE;
}
EGLBoolean wasm_eglDestroySurface(EGLDisplay display,EGLSurface surface) {
    (void)display; (void)surface;
    return EGL_TRUE;
}
EGLBoolean wasm_eglDestroyContext(EGLDisplay display,EGLContext context) {
    (void)display;
    if(context!=EGL_NO_CONTEXT && webgl_context) {
        emscripten_webgl_destroy_context(webgl_context);
        webgl_context=0;
        current_egl_context=EGL_NO_CONTEXT;
    }
    return EGL_TRUE;
}
EGLBoolean wasm_eglTerminate(EGLDisplay display) { (void)display; return EGL_TRUE; }
EGLint wasm_eglGetError(void) { return webgl_context_failed ? EGL_BAD_ALLOC : EGL_SUCCESS; }
__eglMustCastToProperFunctionPointerType wasm_eglGetProcAddress(const char *name) {
    return (__eglMustCastToProperFunctionPointerType)emscripten_webgl_get_proc_address(name);
}
EGLBoolean wasm_eglSwapInterval(EGLDisplay display,EGLint interval) {
    (void)display; (void)interval;
    return EGL_TRUE;
}
