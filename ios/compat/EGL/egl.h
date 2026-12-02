#ifndef S2_IOS_EGL_SHIM_H
#define S2_IOS_EGL_SHIM_H
/* Compile-time EGL compatibility only. The iOS target uses EAGL for the
 * temporary ProcessVertices context and Vulkan/Metal for presentation.
 * These stubs deliberately fail display/context creation so the Android
 * GLES window renderer cannot accidentally be selected on iOS. */
#include <stddef.h>
#include <stdint.h>
typedef void *EGLDisplay;
typedef void *EGLContext;
typedef void *EGLSurface;
typedef void *EGLConfig;
typedef void *EGLNativeDisplayType;
typedef void *EGLNativeWindowType;
typedef int32_t EGLint;
typedef uint32_t EGLenum;
typedef uint32_t EGLBoolean;
#define EGL_FALSE 0
#define EGL_TRUE 1
#define EGL_NONE 0x3038
#define EGL_DEFAULT_DISPLAY ((EGLNativeDisplayType)0)
#define EGL_NO_DISPLAY ((EGLDisplay)0)
#define EGL_NO_CONTEXT ((EGLContext)0)
#define EGL_NO_SURFACE ((EGLSurface)0)
#define EGL_BAD_DISPLAY 0x3008
#define EGL_RED_SIZE 0x3024
#define EGL_GREEN_SIZE 0x3023
#define EGL_BLUE_SIZE 0x3022
#define EGL_ALPHA_SIZE 0x3021
#define EGL_DEPTH_SIZE 0x3025
#define EGL_STENCIL_SIZE 0x3026
#define EGL_SURFACE_TYPE 0x3033
#define EGL_PBUFFER_BIT 0x0001
#define EGL_WINDOW_BIT 0x0004
#define EGL_RENDERABLE_TYPE 0x3040
#define EGL_CONTEXT_CLIENT_VERSION 0x3098
#define EGL_WIDTH 0x3057
#define EGL_HEIGHT 0x3056
#define EGL_SAMPLES 0x3031
#define EGL_SAMPLE_BUFFERS 0x3032
static inline EGLDisplay eglGetDisplay(EGLNativeDisplayType display)
{ (void)display; return EGL_NO_DISPLAY; }
static inline EGLBoolean eglInitialize(EGLDisplay display, EGLint *major, EGLint *minor)
{ (void)display; if (major) *major = 0; if (minor) *minor = 0; return EGL_FALSE; }
static inline EGLBoolean eglChooseConfig(EGLDisplay display, const EGLint *attrs, EGLConfig *configs, EGLint size, EGLint *count)
{ (void)display; (void)attrs; (void)configs; (void)size; if (count) *count = 0; return EGL_FALSE; }
static inline EGLContext eglCreateContext(EGLDisplay display, EGLConfig config, EGLContext share, const EGLint *attrs)
{ (void)display; (void)config; (void)share; (void)attrs; return EGL_NO_CONTEXT; }
static inline EGLSurface eglCreatePbufferSurface(EGLDisplay display, EGLConfig config, const EGLint *attrs)
{ (void)display; (void)config; (void)attrs; return EGL_NO_SURFACE; }
static inline EGLSurface eglCreateWindowSurface(EGLDisplay display, EGLConfig config, EGLNativeWindowType window, const EGLint *attrs)
{ (void)display; (void)config; (void)window; (void)attrs; return EGL_NO_SURFACE; }
static inline EGLBoolean eglMakeCurrent(EGLDisplay display, EGLSurface draw, EGLSurface read, EGLContext context)
{ (void)display; (void)draw; (void)read; (void)context; return EGL_FALSE; }
static inline EGLBoolean eglDestroySurface(EGLDisplay display, EGLSurface surface)
{ (void)display; (void)surface; return EGL_TRUE; }
static inline EGLBoolean eglDestroyContext(EGLDisplay display, EGLContext context)
{ (void)display; (void)context; return EGL_TRUE; }
static inline EGLBoolean eglTerminate(EGLDisplay display)
{ (void)display; return EGL_TRUE; }
static inline EGLBoolean eglSwapInterval(EGLDisplay display, EGLint interval)
{ (void)display; (void)interval; return EGL_FALSE; }
static inline EGLBoolean eglSwapBuffers(EGLDisplay display, EGLSurface surface)
{ (void)display; (void)surface; return EGL_FALSE; }
static inline EGLBoolean eglQuerySurface(EGLDisplay display, EGLSurface surface, EGLint attribute, EGLint *value)
{ (void)display; (void)surface; (void)attribute; if (value) *value = 0; return EGL_FALSE; }
static inline EGLBoolean eglGetConfigAttrib(EGLDisplay display, EGLConfig config, EGLint attribute, EGLint *value)
{ (void)display; (void)config; (void)attribute; if (value) *value = 0; return EGL_FALSE; }
static inline EGLint eglGetError(void) { return EGL_BAD_DISPLAY; }
static inline void *eglGetProcAddress(const char *name) { (void)name; return NULL; }
#endif
