#ifndef NAGORI_WASM_GL_COMPAT_H
#define NAGORI_WASM_GL_COMPAT_H
#ifdef __EMSCRIPTEN__
#include <GLES3/gl3.h>
void wasm_glColorMaski(GLuint, GLboolean, GLboolean, GLboolean, GLboolean);
void wasm_glDrawElementsBaseVertex(GLenum, GLsizei, GLenum, const void *, GLint);
void wasm_glDrawElementsInstancedBaseVertex(GLenum, GLsizei, GLenum, const void *, GLsizei, GLint);
#define glMemoryBarrier(bits) ((void)(bits))
#define glColorMaski wasm_glColorMaski
#define glDrawElementsBaseVertex wasm_glDrawElementsBaseVertex
#define glDrawElementsInstancedBaseVertex wasm_glDrawElementsInstancedBaseVertex
#endif
#endif
