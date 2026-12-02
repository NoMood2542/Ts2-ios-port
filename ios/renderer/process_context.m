#import <Foundation/Foundation.h>
#import <OpenGLES/EAGL.h>
#import <OpenGLES/ES3/gl.h>
#include <pthread.h>

/*
 * ProcessVertices uses GLES 3 transform feedback while the main renderer is
 * Vulkan/MoltenVK. EAGL supplies the small offscreen context iOS needs for
 * this compatibility operation; it is created lazily on the render thread.
 */
static pthread_mutex_t g_process_context_lock = PTHREAD_MUTEX_INITIALIZER;
static __strong EAGLContext *g_process_context;
static __thread int g_process_context_owned;

int void_ios_process_context_begin(void)
{
    if ([EAGLContext currentContext]) return 1;

    /* Serialize use: an EAGLContext may be current on only one thread at a time. */
    pthread_mutex_lock(&g_process_context_lock);
    if (!g_process_context) {
        g_process_context = [[EAGLContext alloc] initWithAPI:kEAGLRenderingAPIOpenGLES3];
    }
    EAGLContext *context = g_process_context;
    if (!context || ![EAGLContext setCurrentContext:context]) {
        pthread_mutex_unlock(&g_process_context_lock);
        return 0;
    }
    g_process_context_owned = 1;
    return 1;
}

void void_ios_process_context_end(void)
{
    if (!g_process_context_owned) return;
    g_process_context_owned = 0;
    [EAGLContext setCurrentContext:nil];
    pthread_mutex_unlock(&g_process_context_lock);
}
