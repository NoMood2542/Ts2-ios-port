#include <GLES3/gl3.h>
#include <emscripten/html5.h>
#include <stdint.h>
#include <stdio.h>
#include <limits.h>

typedef void (GL_APIENTRYP nagori_color_mask_i_ext_fn)(GLuint, GLboolean, GLboolean, GLboolean, GLboolean);
static nagori_color_mask_i_ext_fn color_mask_i_ext;
static int color_mask_i_checked;

void wasm_glColorMaski(GLuint buffer, GLboolean red, GLboolean green, GLboolean blue, GLboolean alpha)
{
    if (!color_mask_i_checked) {
        color_mask_i_checked = 1;
        color_mask_i_ext = (nagori_color_mask_i_ext_fn)emscripten_webgl_get_proc_address("glColorMaskiEXT");
    }
    if (color_mask_i_ext) {
        color_mask_i_ext(buffer, red, green, blue, alpha);
        return;
    }
    if (buffer == 0) {
        glColorMask(red, green, blue, alpha);
        return;
    }
    if ((!red || !green || !blue || !alpha)) {
        static int warned;
        if (!warned++) fprintf(stderr, "[nagori] WebGL EXT_draw_buffers_indexed unavailable; non-default MRT color mask cannot be represented\n");
    }
}

typedef struct nagori_attrib_state {
    GLuint index;
    GLint size, type, normalized, stride, buffer;
    void *pointer;
    intptr_t adjusted;
} nagori_attrib_state;

static int gl_type_bytes(GLint type)
{
    switch ((GLenum)type) {
    case GL_BYTE: case GL_UNSIGNED_BYTE: return 1;
    case GL_SHORT: case GL_UNSIGNED_SHORT: case GL_HALF_FLOAT: return 2;
    case GL_INT: case GL_UNSIGNED_INT: case GL_FLOAT: return 4;
    default: return 0;
    }
}

/* WebGL 2 has no base-vertex draw entry point. Rebase enabled per-vertex
 * attribute pointers for the duration of the draw; instance-rate attributes
 * are untouched. Invalid negative offsets fail closed instead of wrapping. */
static int prepare_base_vertex(GLint basevertex, nagori_attrib_state *saved,
                               GLint *saved_count, GLint *old_array_buffer)
{
    GLint max_attribs = 0;
    *saved_count = 0;
    glGetIntegerv(GL_MAX_VERTEX_ATTRIBS, &max_attribs);
    glGetIntegerv(GL_ARRAY_BUFFER_BINDING, old_array_buffer);
    if (max_attribs < 0 || max_attribs > 64) max_attribs = 64;

    for (GLint i = 0; i < max_attribs; ++i) {
        GLint enabled = 0, divisor = 0, buffer = 0, size = 0, type = 0, normalized = 0, stride = 0;
        void *pointer = NULL;
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_ENABLED, &enabled);
        if (!enabled) continue;
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_DIVISOR, &divisor);
        if (divisor) continue;
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_BUFFER_BINDING, &buffer);
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_SIZE, &size);
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_TYPE, &type);
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_NORMALIZED, &normalized);
        glGetVertexAttribiv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_STRIDE, &stride);
        glGetVertexAttribPointerv((GLuint)i, GL_VERTEX_ATTRIB_ARRAY_POINTER, &pointer);
        int bytes = gl_type_bytes(type);
        if (!buffer || size < 1 || !bytes) return 0;
        int64_t step = stride ? stride : (int64_t)size * bytes;
        int64_t adjusted = (int64_t)(intptr_t)pointer + (int64_t)basevertex * step;
        if (adjusted < 0 || adjusted > INTPTR_MAX) return 0;
        nagori_attrib_state *s = &saved[(*saved_count)++];
        s->index = (GLuint)i; s->size = size; s->type = type; s->normalized = normalized;
        s->stride = stride; s->buffer = buffer; s->pointer = pointer; s->adjusted = (intptr_t)adjusted;
    }
    return 1;
}

static void restore_base_vertex(nagori_attrib_state *saved, GLint count, GLint old_array_buffer)
{
    for (GLint i = 0; i < count; ++i) {
        nagori_attrib_state *s = &saved[i];
        glBindBuffer(GL_ARRAY_BUFFER, (GLuint)s->buffer);
        glVertexAttribPointer(s->index, s->size, (GLenum)s->type, (GLboolean)s->normalized,
                              s->stride, s->pointer);
    }
    glBindBuffer(GL_ARRAY_BUFFER, (GLuint)old_array_buffer);
}

void wasm_glDrawElementsBaseVertex(GLenum mode, GLsizei count, GLenum type, const void *indices, GLint basevertex)
{
    if (!basevertex) { glDrawElements(mode, count, type, indices); return; }
    nagori_attrib_state saved[64]; GLint saved_count = 0, old_array_buffer = 0;
    if (!prepare_base_vertex(basevertex, saved, &saved_count, &old_array_buffer)) {
        fprintf(stderr, "[nagori] base-vertex draw rejected: attribute offset would be invalid (base=%d)\n", basevertex);
        return;
    }
    for (GLint i = 0; i < saved_count; ++i) {
        nagori_attrib_state *s = &saved[i];
        glBindBuffer(GL_ARRAY_BUFFER, (GLuint)s->buffer);
        glVertexAttribPointer(s->index, s->size, (GLenum)s->type, (GLboolean)s->normalized,
                              s->stride, (const void *)s->adjusted);
    }
    glDrawElements(mode, count, type, indices);
    restore_base_vertex(saved, saved_count, old_array_buffer);
}

void wasm_glDrawElementsInstancedBaseVertex(GLenum mode, GLsizei count, GLenum type, const void *indices,
                                            GLsizei instancecount, GLint basevertex)
{
    if (!basevertex) { glDrawElementsInstanced(mode, count, type, indices, instancecount); return; }
    nagori_attrib_state saved[64]; GLint saved_count = 0, old_array_buffer = 0;
    if (!prepare_base_vertex(basevertex, saved, &saved_count, &old_array_buffer)) {
        fprintf(stderr, "[nagori] instanced base-vertex draw rejected: attribute offset would be invalid (base=%d)\n", basevertex);
        return;
    }
    for (GLint i = 0; i < saved_count; ++i) {
        nagori_attrib_state *s = &saved[i];
        glBindBuffer(GL_ARRAY_BUFFER, (GLuint)s->buffer);
        glVertexAttribPointer(s->index, s->size, (GLenum)s->type, (GLboolean)s->normalized,
                              s->stride, (const void *)s->adjusted);
    }
    glDrawElementsInstanced(mode, count, type, indices, instancecount);
    restore_base_vertex(saved, saved_count, old_array_buffer);
}
