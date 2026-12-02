/* iOS compatibility boundary for the retired d3d9_gl.c fallback.
 *
 * iOS uses the native Vulkan backend only. These symbols remain in shared
 * D3D9 frontend objects because upstream keeps its GLES fallback ABI; this
 * shim deliberately does not implement that renderer. Device creation must
 * succeed through s2r_vulkan_backend before gameplay can proceed.
 */
#include "d3d9_internal.h"

#if !defined(VOID_IOS_APP)
#error "d3d9_gl_compat.c is only for the iOS Vulkan-only build"
#endif

d3d_gl_limits_t d3d_gl_limits = {0};

int d3d_gl_init(void) { return 0; }
void d3d_gl_bind_targets(d3d_device *dev) { (void)dev; }
void d3d_gl_state_forget(void) {}
void d3d_gl_apply_state(d3d_device *dev) { (void)dev; }
void d3d_gl_forget_texture(GLuint tex) { (void)tex; }
void d3d_gl_forget_buffer(GLuint buffer) { (void)buffer; }
void d3d_gl_upload_unit(void) { glActiveTexture(GL_TEXTURE0 + 31); }
void d3d_gl_use_program(GLuint program) { glUseProgram(program); }
void d3d_gl_delete_program(GLuint program) { glDeleteProgram(program); }

int d3d_gl_draw(d3d_device *dev, uint32_t primitive, uint32_t start_vertex,
    uint32_t vertex_count, uint32_t prim_count, int indexed, uint32_t base_vertex,
    uint32_t start_index, uint32_t min_index, const void *up_vertices,
    uint32_t up_stride, const void *up_indices, int up_index32)
{
    (void)dev; (void)primitive; (void)start_vertex; (void)vertex_count;
    (void)prim_count; (void)indexed; (void)base_vertex; (void)start_index;
    (void)min_index; (void)up_vertices; (void)up_stride; (void)up_indices;
    (void)up_index32;
    return 0;
}

void d3d_gl_clear(d3d_device *dev, uint32_t count, const uint32_t *rects,
    uint32_t flags, uint32_t color, float z, uint32_t stencil)
{
    (void)dev; (void)count; (void)rects; (void)flags; (void)color; (void)z; (void)stencil;
}
void d3d_gl_blit(d3d_surface *src, const uint32_t *src_rect,
    d3d_surface *dst, const uint32_t *dst_rect, uint32_t filter)
{
    (void)src; (void)src_rect; (void)dst; (void)dst_rect; (void)filter;
}
void d3d_gl_read_surface(d3d_surface *src, uint32_t dst_mem, uint32_t dst_pitch)
{
    (void)src; (void)dst_mem; (void)dst_pitch;
}
void d3d_gl_fill(d3d_surface *dst, const uint32_t *rect, uint32_t color)
{
    (void)dst; (void)rect; (void)color;
}
int d3d_gl_read_rgba(d3d_surface *surface, const uint32_t *rect, float *out)
{
    (void)surface; (void)rect; (void)out;
    return 0;
}
void d3d_gl_upload_scaled(d3d_surface *surface, uint32_t x, uint32_t y,
    uint32_t width, uint32_t height, GLenum format, GLenum type, const void *data)
{
    (void)surface; (void)x; (void)y; (void)width; (void)height;
    (void)format; (void)type; (void)data;
}
void d3d_gl_dump_frame(d3d_device *dev, const char *path)
{
    (void)dev; (void)path;
}
void d3d_gl_present(d3d_device *dev, uint64_t game_cpu_ns, uint64_t game_wait_ns,
    uint64_t syncs, uint64_t rt_wait_ns)
{
    (void)dev; (void)game_cpu_ns; (void)game_wait_ns; (void)syncs; (void)rt_wait_ns;
}
