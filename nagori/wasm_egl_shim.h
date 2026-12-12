#ifndef NAGORI_WASM_EGL_SHIM_H
#define NAGORI_WASM_EGL_SHIM_H
#include <EGL/egl.h>
#ifdef __EMSCRIPTEN__
EGLDisplay wasm_eglGetDisplay(EGLNativeDisplayType);\nEGLContext wasm_eglGetCurrentContext(void);
EGLBoolean wasm_eglInitialize(EGLDisplay,EGLint*,EGLint*);
EGLBoolean wasm_eglChooseConfig(EGLDisplay,const EGLint*,EGLConfig*,EGLint,EGLint*);
EGLContext wasm_eglCreateContext(EGLDisplay,EGLConfig,EGLContext,const EGLint*);
EGLSurface wasm_eglCreateWindowSurface(EGLDisplay,EGLConfig,EGLNativeWindowType,const EGLint*);
EGLSurface wasm_eglCreatePbufferSurface(EGLDisplay,EGLConfig,const EGLint*);
EGLBoolean wasm_eglMakeCurrent(EGLDisplay,EGLSurface,EGLSurface,EGLContext);
EGLBoolean wasm_eglSwapBuffers(EGLDisplay,EGLSurface);
EGLBoolean wasm_eglQuerySurface(EGLDisplay,EGLSurface,EGLint,EGLint*);
EGLBoolean wasm_eglDestroySurface(EGLDisplay,EGLSurface);
EGLBoolean wasm_eglDestroyContext(EGLDisplay,EGLContext);
EGLBoolean wasm_eglTerminate(EGLDisplay);
EGLint wasm_eglGetError(void);
__eglMustCastToProperFunctionPointerType wasm_eglGetProcAddress(const char*);
EGLBoolean wasm_eglSwapInterval(EGLDisplay,EGLint);
#define eglGetDisplay wasm_eglGetDisplay\n#define eglGetCurrentContext wasm_eglGetCurrentContext
#define eglInitialize wasm_eglInitialize
#define eglChooseConfig wasm_eglChooseConfig
#define eglCreateContext wasm_eglCreateContext
#define eglCreateWindowSurface wasm_eglCreateWindowSurface
#define eglCreatePbufferSurface wasm_eglCreatePbufferSurface
#define eglMakeCurrent wasm_eglMakeCurrent
#define eglSwapBuffers wasm_eglSwapBuffers
#define eglQuerySurface wasm_eglQuerySurface
#define eglDestroySurface wasm_eglDestroySurface
#define eglDestroyContext wasm_eglDestroyContext
#define eglTerminate wasm_eglTerminate
#define eglGetError wasm_eglGetError
#define eglGetProcAddress wasm_eglGetProcAddress
#define eglSwapInterval wasm_eglSwapInterval
#endif
#endif
