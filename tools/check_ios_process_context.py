#!/usr/bin/env python3
"""Static regression gate for iOS ProcessVertices context and FBO ownership."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
context = (ROOT / "ios/renderer/process_context.m").read_text(encoding="utf-8")
shader = (ROOT / "upstream/android/host/d3d9_shader.c").read_text(encoding="utf-8")
present = (ROOT / "upstream/android/render/s2r_present.c").read_text(encoding="utf-8")
build = (ROOT / "tools/codemagic_full_engine_build.sh").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit("FAIL: " + message)


for token in (
    "glGenFramebuffers", "glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, 1, 1)",
    "glFramebufferRenderbuffer", "glCheckFramebufferStatus(GL_FRAMEBUFFER)",
    "GL_FRAMEBUFFER_COMPLETE", "g_process_vao", "g_process_tf", "g_process_buffer",
    "g_process_context_depth", "g_process_previous_context",
    "pthread_mutex_lock(&g_process_context_lock)",
    "pthread_mutex_unlock(&g_process_context_lock)",
    "CFRetain((__bridge CFTypeRef)previous)", "CFRelease(g_process_previous_context)",
    "[EAGLContext setCurrentContext:previous]",
    "process_drain_stale_errors();",
):
    require(token in context, "EAGL ProcessVertices context is missing " + token)

require("g_process_context_owned" not in context,
        "legacy boolean ownership flag remains")
require("if (--g_process_context_depth > 0) return;" in context,
        "nested context_end does not defer restoration until outermost return")

start = shader.find("static void run_process_gl(process_args *a)\n{")
end = shader.find("\nvoid d3d_buffer_flush", start)
require(start >= 0 and end > start, "could not isolate upstream run_process_gl")
body = shader[start:end]
require("void_ios_process_objects(&vao, &tf, &buffer, &fbo)" in body,
        "ProcessVertices does not use persistent iOS GL objects and FBO")
require("NSLog(" not in body,\n        "Objective-C logging leaked into generated C source")\nrequire("glBindFramebuffer(GL_FRAMEBUFFER, fbo);" in body,
        "FBO is not explicitly rebound immediately before transform feedback")
require("pv_fbo_status" in body and "pv_begin_error" in body and
        "pv_draw_error" in body and "pv_end_error" in body and
        "pv_map_error" in body and "transform-feedback unmap failed" in body,
        "FBO/transform-feedback stage diagnostics are incomplete")
for token in ("glGenVertexArrays", "glGenTransformFeedbacks", "glGenBuffers",
              "glDeleteBuffers(1, &buffer)", "glDeleteTransformFeedbacks(1, &tf)",
              "glDeleteVertexArrays(1, &vao)"):
    require(token not in body, "per-call ProcessVertices object churn remains: " + token)

require("#if defined(VOID_IOS_APP)\n        enabled = 1;" in present,
        "detailed slow-frame diagnostics are not enabled for iOS")
require("check_ios_process_context.py" in build,
        "full-engine build does not run the ProcessVertices regression gate")
print("PASS: ProcessVertices context nesting/restoration, FBO binding, GL-stage diagnostics, persistent objects, and slow-frame diagnostics are wired")
