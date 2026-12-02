/* Platform-neutral D3D9 helpers shared by the native Vulkan renderer.
 *
 * These routines lived in d3d9_gl.c because the Android build's legacy GLES
 * backend owned them. The iOS target omits that EGL renderer, but the Vulkan
 * backend still needs the render-scale bookkeeping and the GLES ProcessVertices
 * compatibility path (through its private EAGL context).
 */
#include "d3d9_internal.h"
#include "sims2_settings.h"
#include <limits.h>

#define MAX_SCALED 256

static float applied_scale;
static void *scaled[MAX_SCALED];
static int scaled_is_texture[MAX_SCALED];
static int scaled_count;

float d3d_screen_scale(uint32_t backbuffer_width)
{
    int sw = 0, sh = 0, gw = 0, gh = 0;
    s2_physical_size(&sw, &sh);
    s2_game_resolution(&gw, &gh);
    if (backbuffer_width) gw = (int)backbuffer_width;
    float k = (float)sw / (float)(gw > 0 ? gw : sw)
        * (float)s2_render_scale() / 100.0f;
    uint32_t limit = d3d_gl_limits.max_texture ? d3d_gl_limits.max_texture : 8192;
    if (limit > 8192) limit = 8192;
    if (gw > 0 && (float)gw * k > (float)limit) k = (float)limit / (float)gw;
    return k;
}

uint32_t d3d_scaled_size(uint32_t size, float scale)
{
    if (scale == 1.0f) return size;
    uint32_t value = (uint32_t)((float)size * scale + 0.5f);
    return value ? value : 1;
}

void d3d_scaled_add(d3d_surface *surface, d3d_texture *texture)
{
    if (!surface && !texture) return;
    if (scaled_count >= MAX_SCALED) {
        void_log("[ios] more than %d screen-sized targets", MAX_SCALED);
        return;
    }
    scaled_is_texture[scaled_count] = texture != NULL;
    scaled[scaled_count++] = texture ? (void *)texture : (void *)surface;
    if (applied_scale == 0.0f)
        applied_scale = texture ? texture->scale : surface->scale;
}

void d3d_scaled_remove(void *object)
{
    for (int i = 0; i < scaled_count; ++i) {
        if (scaled[i] != object) continue;
        scaled[i] = scaled[--scaled_count];
        scaled_is_texture[i] = scaled_is_texture[scaled_count];
        return;
    }
}

int d3d_scaled_retarget(float scale)
{
    if (!scaled_count || scale == applied_scale) {
        applied_scale = scale;
        return 0;
    }
    for (int i = 0; i < scaled_count; ++i) {
        if (scaled_is_texture[i]) {
            d3d_texture *texture = (d3d_texture *)scaled[i];
            texture->scale = scale;
            d3d_texture_storage(texture);
        } else {
            d3d_surface *surface = (d3d_surface *)scaled[i];
            surface->scale = scale;
            d3d_surface_storage(surface);
        }
    }
    applied_scale = scale;
    return scaled_count;
}

float d3d_scaled_applied(void) { return applied_scale; }

/* ProcessVertices runs in the private EAGL context on iOS while the primary
 * renderer is Vulkan. It reads the guest-side shadow copy, not Vulkan buffers. */
typedef struct { GLint size; GLenum type; GLboolean norm; } attr_format;
static const attr_format attr_formats[] = {
    {1, GL_FLOAT, GL_FALSE}, {2, GL_FLOAT, GL_FALSE}, {3, GL_FLOAT, GL_FALSE}, {4, GL_FLOAT, GL_FALSE},
    {4, GL_UNSIGNED_BYTE, GL_TRUE}, {4, GL_UNSIGNED_BYTE, GL_FALSE}, {2, GL_SHORT, GL_FALSE}, {4, GL_SHORT, GL_FALSE},
    {4, GL_UNSIGNED_BYTE, GL_TRUE}, {2, GL_SHORT, GL_TRUE}, {4, GL_SHORT, GL_TRUE}, {2, GL_UNSIGNED_SHORT, GL_TRUE},
    {4, GL_UNSIGNED_SHORT, GL_TRUE}, {4, GL_UNSIGNED_INT_2_10_10_10_REV, GL_FALSE}, {4, GL_INT_2_10_10_10_REV, GL_TRUE},
    {2, GL_HALF_FLOAT, GL_FALSE}, {4, GL_HALF_FLOAT, GL_FALSE},
};

static const d3d_vertex_element *find_element(d3d_device *device, int usage, int index)
{
    d3d_decl *decl = (d3d_decl *)device->st.decl;
    if (!decl) return NULL;
    for (int i = 0; i < decl->count; ++i) {
        const d3d_vertex_element *element = &decl->elements[i];
        if (element->usage == usage && element->usage_index == index && element->type < 17)
            return element;
    }
    if (usage == 0) {
        for (int i = 0; i < decl->count; ++i) {
            const d3d_vertex_element *element = &decl->elements[i];
            if (element->usage == 9 && element->usage_index == index) return element;
        }
    }
    return NULL;
}

static GLuint process_temp[16];
static int process_temp_count;

void d3d_process_inputs_done(void)
{
    if (process_temp_count) glDeleteBuffers((GLsizei)process_temp_count, process_temp);
    process_temp_count = 0;
}

int d3d_process_inputs(d3d_device *device, const MOJOSHADER_parseData *parsed,
    uint32_t first, uint32_t count, int bind)
{
    static const uint8_t bytes[] = {4,8,12,16,4,4,4,8,4,4,8,4,8,4,4,4,8};
    if (!device || !parsed || parsed->attribute_count > 16) return 0;
    for (int i = 0; i < parsed->attribute_count; ++i) {
        const MOJOSHADER_attribute *attribute = &parsed->attributes[i];
        const d3d_vertex_element *element = find_element(device, attribute->usage, attribute->index);
        d3d_buffer *buffer = element && element->stream < 16
            ? (d3d_buffer *)device->st.streams[element->stream] : NULL;
        if (!element || !buffer || element->method || element->type >= 17) return 0;
        uint32_t stride = device->st.stream_stride[element->stream];
        if (!stride && count > 1) return 0;
        uint64_t offset = (uint64_t)device->st.stream_offset[element->stream]
            + element->offset + (uint64_t)first * stride;
        uint64_t end = offset + (count ? (uint64_t)(count - 1) * stride + bytes[element->type] : 0);
        if (end > buffer->size || stride > INT32_MAX) return 0;
        if (bind) {
            const attr_format *format = &attr_formats[element->type];
            if (s2r_on()) {
                if (!buffer->shadow || process_temp_count >= 16) return 0;
                GLuint temporary;
                glGenBuffers(1, &temporary);
                process_temp[process_temp_count++] = temporary;
                glBindBuffer(GL_ARRAY_BUFFER, temporary);
                glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)(end - offset),
                    GPTR(buffer->shadow + (uint32_t)offset), GL_STREAM_DRAW);
                offset = 0;
            } else {
                glBindBuffer(GL_ARRAY_BUFFER, buffer->gl);
            }
            glVertexAttribPointer((GLuint)i, format->size, format->type, format->norm,
                (GLsizei)stride, (const void *)(uintptr_t)offset);
            glEnableVertexAttribArray((GLuint)i);
        }
    }
    return 1;
}

/* Optional GLES frame-trace controls are disabled on the Vulkan-only iOS path. */
int d3d_trace_active(void) { return 0; }
void d3d_request_trace(int frames) { (void)frames; }
void d3d_request_frame_dump(void) {}
