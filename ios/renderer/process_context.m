#import <Foundation/Foundation.h>
#import <OpenGLES/EAGL.h>
#import <OpenGLES/ES3/gl.h>
#import <CoreFoundation/CoreFoundation.h>
#include <pthread.h>

static pthread_mutex_t g_process_context_lock = PTHREAD_MUTEX_INITIALIZER;
static __strong EAGLContext *g_process_context;
static __thread int g_process_context_depth;
static __thread CFTypeRef g_process_previous_context;
static GLuint g_process_fbo;
static GLuint g_process_color;
static GLuint g_process_vao;
static GLuint g_process_tf;
static GLuint g_process_buffer;
static int g_process_objects_ready;
static int g_process_setup_failed;

static void process_drain_stale_errors(void)
{
    unsigned int count = 0;
    GLenum error;
    while ((error = glGetError()) != GL_NO_ERROR && count < 32) {
        NSLog(@"[Sims2][pv] discarded stale EAGL error before ProcessVertices: 0x%04x", error);
        ++count;
    }
    if (count == 32)
        NSLog(@"[Sims2][pv] stale GL error drain reached safety limit");
}

static int process_context_setup(void)
{
    if (g_process_objects_ready) {
        glBindFramebuffer(GL_FRAMEBUFFER, g_process_fbo);
        return glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
    }
    if (g_process_setup_failed) return 0;

    glGenFramebuffers(1, &g_process_fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, g_process_fbo);
    glGenRenderbuffers(1, &g_process_color);
    glBindRenderbuffer(GL_RENDERBUFFER, g_process_color);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, 1, 1);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                              GL_RENDERBUFFER, g_process_color);
    GLenum framebuffer_status = glCheckFramebufferStatus(GL_FRAMEBUFFER);

    glGenVertexArrays(1, &g_process_vao);
    glGenTransformFeedbacks(1, &g_process_tf);
    glGenBuffers(1, &g_process_buffer);
    GLenum error = glGetError();

    if (framebuffer_status != GL_FRAMEBUFFER_COMPLETE || error != GL_NO_ERROR ||
        !g_process_fbo || !g_process_color || !g_process_vao ||
        !g_process_tf || !g_process_buffer) {
        NSLog(@"[Sims2][pv] EAGL ProcessVertices setup failed: FBO=0x%04x GL=0x%04x objects=%u/%u/%u/%u/%u",
              framebuffer_status, error, g_process_fbo, g_process_color,
              g_process_vao, g_process_tf, g_process_buffer);
        if (g_process_buffer) glDeleteBuffers(1, &g_process_buffer);
        if (g_process_tf) glDeleteTransformFeedbacks(1, &g_process_tf);
        if (g_process_vao) glDeleteVertexArrays(1, &g_process_vao);
        if (g_process_color) glDeleteRenderbuffers(1, &g_process_color);
        if (g_process_fbo) glDeleteFramebuffers(1, &g_process_fbo);
        g_process_buffer = g_process_tf = g_process_vao = 0;
        g_process_color = g_process_fbo = 0;
        g_process_setup_failed = 1;
        return 0;
    }

    g_process_objects_ready = 1;
    NSLog(@"[Sims2][pv] EAGL transform-feedback context ready (complete 1x1 FBO; persistent objects)");
    return 1;
}

int void_ios_process_context_begin(void)
{
    if (g_process_context_depth > 0) {
        if ([EAGLContext currentContext] != g_process_context) {
            NSLog(@"[Sims2][pv] nested ProcessVertices lost its private EAGL context");
            return 0;
        }
        glBindFramebuffer(GL_FRAMEBUFFER, g_process_fbo);
        if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
            return 0;
        ++g_process_context_depth;
        return 1;
    }

    pthread_mutex_lock(&g_process_context_lock);
    EAGLContext *previous = [EAGLContext currentContext];
    g_process_previous_context = previous ? CFRetain((__bridge CFTypeRef)previous) : NULL;

    if (!g_process_context)
        g_process_context = [[EAGLContext alloc] initWithAPI:kEAGLRenderingAPIOpenGLES3];

    if (!g_process_context || ![EAGLContext setCurrentContext:g_process_context]) {
        NSLog(@"[Sims2][pv] failed to make private EAGL context current");
        if (g_process_previous_context) {
            [EAGLContext setCurrentContext:(__bridge EAGLContext *)g_process_previous_context];
            CFRelease(g_process_previous_context);
            g_process_previous_context = NULL;
        }
        pthread_mutex_unlock(&g_process_context_lock);
        return 0;
    }

    process_drain_stale_errors();
    if (!process_context_setup()) {
        NSLog(@"[Sims2][pv] private EAGL setup failed; restoring previous context");
        if (![EAGLContext setCurrentContext:previous]) {
            NSLog(@"[Sims2][pv] failed to restore prior context after setup failure; clearing current context");
            [EAGLContext setCurrentContext:nil];
        }
        if (g_process_previous_context) {
            CFRelease(g_process_previous_context);
            g_process_previous_context = NULL;
        }
        pthread_mutex_unlock(&g_process_context_lock);
        return 0;
    }

    g_process_context_depth = 1;
    return 1;
}

int void_ios_process_objects(GLuint *vao, GLuint *tf, GLuint *buffer, GLuint *fbo)
{
    if (g_process_context_depth <= 0 || !g_process_objects_ready ||
        !vao || !tf || !buffer || !fbo) return 0;
    *vao = g_process_vao;
    *tf = g_process_tf;
    *buffer = g_process_buffer;
    *fbo = g_process_fbo;
    return 1;
}

void void_ios_process_context_end(void)
{
    if (g_process_context_depth <= 0) {
        NSLog(@"[Sims2][pv] unmatched ProcessVertices context_end");
        return;
    }
    if (--g_process_context_depth > 0) return;

    EAGLContext *previous = g_process_previous_context
        ? (__bridge EAGLContext *)g_process_previous_context : nil;
    if (![EAGLContext setCurrentContext:previous]) {
        NSLog(@"[Sims2][pv] failed to restore previous EAGL context; clearing current context");
        [EAGLContext setCurrentContext:nil];
    }
    if (g_process_previous_context) {
        CFRelease(g_process_previous_context);
        g_process_previous_context = NULL;
    }
    pthread_mutex_unlock(&g_process_context_lock);
}
