#import <Foundation/Foundation.h>
#import <OpenGLES/EAGL.h>
#import <OpenGLES/ES3/gl.h>
#include <pthread.h>

/*
 * ProcessVertices uses GLES 3 transform feedback while the main renderer is
 * Vulkan/MoltenVK. EAGL supplies a private offscreen context for this
 * compatibility operation. A complete 1x1 FBO is required even though the
 * draw uses GL_RASTERIZER_DISCARD: an EAGL context without drawable storage
 * can otherwise raise GL_INVALID_FRAMEBUFFER_OPERATION (0x0506).
 *
 * The context, framebuffer, VAO, transform-feedback object and output buffer
 * are persistent. ProcessVertices can run repeatedly while the Neighborhood
 * preview/portrait path prepares character geometry; recreating GL objects
 * for every call adds avoidable driver work.
 */
static pthread_mutex_t g_process_context_lock = PTHREAD_MUTEX_INITIALIZER;
static __strong EAGLContext *g_process_context;
static __thread int g_process_context_owned;
static GLuint g_process_fbo;
static GLuint g_process_color;
static GLuint g_process_vao;
static GLuint g_process_tf;
static GLuint g_process_buffer;
static int g_process_objects_ready;
static int g_process_setup_failed;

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
    NSLog(@"[Sims2][pv] EAGL transform-feedback context ready (complete 1x1 FBO; reusable VAO/TF/buffer)");
    return 1;
}

int void_ios_process_context_begin(void)
{
    EAGLContext *current = [EAGLContext currentContext];
    if (current) {
        if (current != g_process_context || !process_context_setup()) return 0;
        g_process_context_owned = 1;
        return 1;
    }

    pthread_mutex_lock(&g_process_context_lock);
    if (!g_process_context) {
        g_process_context = [[EAGLContext alloc] initWithAPI:kEAGLRenderingAPIOpenGLES3];
    }
    if (!g_process_context || ![EAGLContext setCurrentContext:g_process_context] ||
        !process_context_setup()) {
        [EAGLContext setCurrentContext:nil];
        pthread_mutex_unlock(&g_process_context_lock);
        return 0;
    }
    g_process_context_owned = 1;
    return 1;
}

int void_ios_process_objects(GLuint *vao, GLuint *tf, GLuint *buffer)
{
    if (!g_process_context_owned || !g_process_objects_ready ||
        !vao || !tf || !buffer) return 0;
    *vao = g_process_vao;
    *tf = g_process_tf;
    *buffer = g_process_buffer;
    return 1;
}

void void_ios_process_context_end(void)
{
    if (!g_process_context_owned) return;
    g_process_context_owned = 0;
    [EAGLContext setCurrentContext:nil];
    pthread_mutex_unlock(&g_process_context_lock);
}
