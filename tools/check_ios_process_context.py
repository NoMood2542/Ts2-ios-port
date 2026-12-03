#!/usr/bin/env python3
"""Regression gate for iOS ProcessVertices FBO correctness and object reuse."""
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
):
    require(token in context, "EAGL ProcessVertices context is missing " + token)

start = shader.find("static void run_process_gl(process_args *a)\n{")
end = shader.find("\nvoid d3d_buffer_flush", start)
require(start >= 0 and end > start, "could not isolate upstream run_process_gl")
body = shader[start:end]
require("void_ios_process_objects(&vao, &tf, &buffer)" in body,
        "ProcessVertices does not use persistent iOS GL objects")
for token in ("glGenVertexArrays", "glGenTransformFeedbacks", "glGenBuffers",
              "glDeleteBuffers(1, &buffer)", "glDeleteTransformFeedbacks(1, &tf)",
              "glDeleteVertexArrays(1, &vao)"):
    require(token not in body, "per-call ProcessVertices object churn remains: " + token)

require("#if defined(VOID_IOS_APP)\n        enabled = 1;" in present,
        "detailed slow-frame diagnostics are not enabled for iOS")
require("check_ios_process_context.py" in build,
        "full-engine build does not run the ProcessVertices regression gate")
print("PASS: iOS ProcessVertices has a complete 1x1 FBO, persistent GL objects, and slow-frame diagnostics")
