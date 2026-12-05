#!/usr/bin/env python3
"""Apply the narrowly-scoped upstream fixed-function renderer parity corrections.

The build keeps its reproducible 0.4-dev executable/runtime pin. This overlay
ports only the reviewed 0.4.1-dev renderer fixes into the ephemeral checkout.
It is idempotent and fails closed if upstream source anchors drift.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("upstream")
REPORT = Path("ios-ff-renderer-parity-patch-report.json")
PINNED_SHA = "3bebe11e1067af564a3e43e3b943a6a8ed82413b"
REFERENCE_SHA = "7721ffd150492ee2b8126e9c7ff0e85763afaf42"


def replace_once(source: str, old: str, new: str, label: str) -> tuple[str, bool]:
    count = source.count(old)
    if count == 0 and new in source:
        return source, False
    if count != 1:
        raise SystemExit(f"{label}: expected one old anchor (or already patched), found {count}")
    return source.replace(old, new, 1), True


def write(path: Path, source: str) -> None:
    path.write_text(source, encoding="utf-8", newline="\n")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    actual_sha = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    if actual_sha != PINNED_SHA:
        raise SystemExit(f"renderer parity overlay expects upstream {PINNED_SHA}, got {actual_sha}")

    header_path = ROOT / "android/host/d3d9_internal.h"
    legacy_path = ROOT / "android/host/d3d9_ff.c"
    native_path = ROOT / "android/render/s2r_ff.c"
    shader_path = ROOT / "android/render/shaders/ff.frag"

    for path in (header_path, legacy_path, native_path, shader_path):
        if not path.is_file():
            raise SystemExit(f"required renderer source missing: {path}")

    changes: list[str] = []
    header = header_path.read_text(encoding="utf-8")
    helper = """/* d3d9_ff.c */
int d3d_ff_bind(d3d_device *dev, int *attr_count, int *usage, int *index, uint32_t *stage_mask);"""
    helper_new = """/* A missing texture ends the cascade only when an active COLOROP argument reads it. */
static inline int d3d_ff_stage_enabled(const uint32_t *t, int texture_bound)
{
    if (t[1] == 1) return 0;
    if (texture_bound) return 1;
    unsigned args = t[1] == 2 || t[1] == 17 ? 2u : t[1] == 3 ? 4u :
        t[1] == 22 || t[1] == 23 ? 0u : t[1] == 25 || t[1] == 26 ? 7u : 6u;
    return !(((args & 1u) && (t[26] & 15u) == 2u) ||
             ((args & 2u) && (t[2] & 15u) == 2u) ||
             ((args & 4u) && (t[3] & 15u) == 2u));
}

int d3d_ff_bind(d3d_device *dev, int *attr_count, int *usage, int *index, uint32_t *stage_mask);"""
    header, changed = replace_once(header, helper, helper_new, "install shared D3D9 texture-stage rule")
    if changed: changes.append("shared missing-texture stage predicate")
    write(header_path, header)

    legacy = legacy_path.read_text(encoding="utf-8")
    legacy, changed = replace_once(
        legacy,
        "        if (t[1] == 1) break;                                      /* COLOROP DISABLE ends the cascade */",
        "        if (!d3d_ff_stage_enabled(t, d->st.textures[s] != NULL)) break;",
        "legacy D3D9 fixed-function stage cascade",
    )
    if changed: changes.append("legacy D3D9 fixed-function stage cascade")
    color_old_19 = '    case 19: snprintf(out, cap, "vec4((%s * %s).rgb, (%s).a + (%s).a)", a1, a2, a1, a2); break; /* MODULATECOLOR_ADDALPHA */'
    color_new_19 = '    /* COLOROP only: +Arg1.alpha is in RGB. Stage alpha stays the ALPHAOP result. */\n    case 19: snprintf(out, cap, "vec4((%s).rgb * (%s).rgb + vec3((%s).a), 0.0)", a1, a2, a1); break; /* MODULATECOLOR_ADDALPHA */'
    legacy, changed = replace_once(legacy, color_old_19, color_new_19, "legacy COLOROP 19 semantics")
    if changed: changes.append("legacy COLOROP 19 semantics")
    color_old_21 = '    case 21: snprintf(out, cap, "vec4(((vec4(1.0) - %s) * %s).rgb, (%s).a + (%s).a)", a1, a2, a1, a2); break;'
    color_new_21 = '    case 21: snprintf(out, cap, "vec4((vec3(1.0) - (%s).rgb) * (%s).rgb + vec3((%s).a), 0.0)", a1, a2, a1); break;'
    legacy, changed = replace_once(legacy, color_old_21, color_new_21, "legacy COLOROP 21 semantics")
    if changed: changes.append("legacy COLOROP 21 semantics")
    write(legacy_path, legacy)

    native = native_path.read_text(encoding="utf-8")
    native, changed = replace_once(
        native,
        "        if (t[1] == 1) break;",
        "        if (!d3d_ff_stage_enabled(t, d->dev->st.textures[s] != NULL)) break;",
        "native Vulkan fixed-function stage cascade",
    )
    if changed: changes.append("native Vulkan fixed-function stage cascade")
    write(native_path, native)

    shader = shader_path.read_text(encoding="utf-8")
    shader, changed = replace_once(
        shader,
        "    if (op == 19) return vec4((a1 * a2).rgb, a1.a + a2.a);",
        "    /* COLOROP only. RGB gets +Arg1.alpha; ff_stage keeps ALPHAOP in .a. */\n"
        "    if (op == 19) return vec4(a1.rgb * a2.rgb + vec3(a1.a), 0.0);",
        "native shader COLOROP 19 semantics",
    )
    if changed: changes.append("native shader COLOROP 19 semantics")
    shader, changed = replace_once(
        shader,
        "    if (op == 21) return vec4(((vec4(1.0) - a1) * a2).rgb, a1.a + a2.a);",
        "    if (op == 21) return vec4((vec3(1.0) - a1.rgb) * a2.rgb + vec3(a1.a), 0.0);",
        "native shader COLOROP 21 semantics",
    )
    if changed: changes.append("native shader COLOROP 21 semantics")
    write(shader_path, shader)

    # Fail closed: all three production paths must now use the shared rule,
    # and the native SPIR-V source must contain the corrected color operations.
    assert header.count("static inline int d3d_ff_stage_enabled") == 1
    assert legacy.count("d3d_ff_stage_enabled(t, d->st.textures[s] != NULL)") == 1
    assert native.count("d3d_ff_stage_enabled(t, d->dev->st.textures[s] != NULL)") == 1
    assert shader.count("a1.rgb * a2.rgb + vec3(a1.a)") == 1
    assert shader.count("(vec3(1.0) - a1.rgb) * a2.rgb + vec3(a1.a)") == 1

    report = {
        "upstream_base": PINNED_SHA,
        "overlay_reference": "0.4.1-dev renderer corrections",
        "reference_commit": REFERENCE_SHA,
        "scope": "fixed-function missing-texture cascade and COLOROP 19/21 semantics",
        "changed": changes,
        "source_sha256": {
            str(p.relative_to(ROOT)): digest(p)
            for p in (header_path, legacy_path, native_path, shader_path)
        },
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PASS: fixed-function renderer parity overlay: " + ", ".join(changes or ["already applied"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
