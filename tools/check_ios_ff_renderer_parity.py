#!/usr/bin/env python3
"""Host-compile the actual native and legacy fixed-function key builders.

This adapts upstream check_ff_missing_texture.py to macOS/Linux CI: it extracts
production functions from the patched pinned checkout and runs the C fixture
with the host clang, without depending on the Windows-only audio_probe helper.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path("upstream")


def function(source: str, name: str) -> str:
    match = re.search(
        r"^(?:static inline |static )?[^\\n]*\\b" + re.escape(name) + r"\\([^\\n]*\\)\\n\\{",
        source,
        re.M,
    )
    if not match:
        raise SystemExit(f"could not extract production function {name}")
    end = source.find("\\n}\\n", match.start())
    if end < 0:
        raise SystemExit(f"could not find end of production function {name}")
    return source[match.start():end + 3]


def main() -> int:
    native_path = ROOT / "android/render/s2r_ff.c"
    legacy_path = ROOT / "android/host/d3d9_ff.c"
    header_path = ROOT / "android/host/d3d9_internal.h"
    shader_path = ROOT / "android/render/shaders/ff.frag"
    native = native_path.read_text(encoding="utf-8")
    legacy = legacy_path.read_text(encoding="utf-8")
    header = header_path.read_text(encoding="utf-8")
    shader = shader_path.read_text(encoding="utf-8")

    if "d3d_ff_stage_enabled(t, d->dev->st.textures[s] != NULL)" not in native:
        raise SystemExit("native Vulkan key builder is missing the patched stage predicate")
    if "d3d_ff_stage_enabled(t, d->st.textures[s] != NULL)" not in legacy:
        raise SystemExit("legacy key builder is missing the patched stage predicate")
    for expression in (
        "a1.rgb * a2.rgb + vec3(a1.a)",
        "(vec3(1.0) - a1.rgb) * a2.rgb + vec3(a1.a)",
    ):
        if expression not in shader:
            raise SystemExit("native fixed-function shader is missing corrected COLOROP expression: " + expression)

    type_start = native.index("typedef struct ff_pstage {")
    type_end = native.index("_Static_assert", type_start)
    types = native[type_start:type_end]
    legacy_type_match = re.search(r"typedef struct\\s*\\{[^}]*\\}\\s*ff_fkey;", legacy)
    if not legacy_type_match:
        raise SystemExit("could not extract legacy ff_fkey type")

    host = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
enum { S2R_TEX_CUBE=1,S2R_TEX_3D=2,SAMPLER_2D=0,SAMPLER_CUBE=1,SAMPLER_3D=2,
       D3DRTYPE_CUBETEXTURE=5,D3DRTYPE_VOLUMETEXTURE=4 };
typedef struct { uint32_t rtype; } d3d_texture;
typedef struct { uint32_t rs[256],tss[8][33];void *textures[20]; } d3d_state;
typedef struct { d3d_state st; } d3d_device;
typedef struct { int kind; } s2r_image;
typedef struct { d3d_device *dev; } s2r_device;
static s2r_image image;
static int storage=1;
static s2r_image *s2r_stage_image(s2r_device *d,unsigned s) {
    return storage&&d->dev->st.textures[s]?&image:NULL;
}
'''
    cases = r'''
static d3d_device device;
static s2r_device renderer={&device};
static d3d_texture texture;
static void reset(void) {
    memset(&device,0,sizeof device);
    storage=1;
    for(unsigned s=0;s<8;++s) device.st.tss[s][1]=1;
}
static int stages(unsigned expected) {
    ff_pkey n;ff_fkey l;
    native_pixel_key(&renderer,&n,0,0,0);
    legacy_pixel_key(&device,&l,3,0);
    if(!n.valid||n.stages!=expected||l.stage_count!=expected) {
        printf("FAIL expected %u stages, native %u legacy %u\\n",expected,n.stages,l.stage_count);
        return 0;
    }
    return 1;
}
int main(void) {
    /* op, arg0, arg1, arg2, alpha arg1, bound, expected stages */
    const unsigned cases[][7]={
        {4,1,2,1,2,0,0},{4,1,2,1,2,1,1},
        {2,1,0,2,2,0,1},{2,1,2,0,0,0,0},
        {3,1,2,0,2,0,1},{3,1,0,2,0,0,0},
        {4,1,0,1,2,0,1},{4,2,0,1,2,0,1},
        {25,2,0,1,0,0,0},{26,2,0,1,0,0,0},
        {17,2,0,2,2,0,1},{17,1,2,0,0,0,0},
        {22,2,2,2,2,0,1},{23,2,2,2,2,0,1},
        {4,1,18,1,0,0,0},{4,1,34,1,0,0,0},{4,1,50,1,0,0,0},
        {1,1,0,1,2,1,0}
    };
    for(unsigned i=0;i<sizeof cases/sizeof cases[0];++i) {
        reset();const unsigned *c=cases[i];uint32_t *t=device.st.tss[0];
        t[1]=c[0];t[26]=c[1];t[2]=c[2];t[3]=c[3];t[4]=2;t[5]=c[4];
        device.st.textures[0]=c[5]?&texture:NULL;
        if(!stages(c[6])) { printf("case %u\\n",i);return 1; }
    }
    reset();
    for(unsigned s=0;s<3;++s) {
        device.st.tss[s][1]=4;device.st.tss[s][2]=2;device.st.tss[s][3]=1;
        device.st.textures[s]=&texture;
    }
    for(unsigned i=0;i<100;++i) {
        device.st.textures[1]=NULL;if(!stages(1))return 2;
        device.st.textures[1]=&texture;if(!stages(3))return 3;
    }
    /* A bound resource without backend storage is not a D3D9 NULL binding. */
    storage=0;if(!stages(3))return 4;
    puts("PASS actual native/legacy FF keys: active color args, alpha-only, modifiers, third arg, cascade and rebinding");
    return 0;
}
'''
    source = (
        host + types + legacy_type_match.group(0) + "\\n" +
        function(header, "d3d_ff_stage_enabled") + "\\n#define pixel_key native_pixel_key\\n" +
        function(native, "pixel_key") + "\\n#undef pixel_key\\n#define pixel_key legacy_pixel_key\\n" +
        function(legacy, "pixel_key") + "\\n#undef pixel_key\\n" + cases
    )
    clang = shutil.which("clang") or shutil.which("cc")
    if not clang:
        raise SystemExit("host clang/cc is required for the fixed-function regression gate")
    with tempfile.TemporaryDirectory(prefix="ios-ff-parity-") as tmp:
        c_path = Path(tmp) / "probe.c"
        exe_path = Path(tmp) / "probe"
        c_path.write_text(source, encoding="utf-8")
        compiled = subprocess.run(
            [clang, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", str(c_path), "-o", str(exe_path)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        if compiled.returncode:
            raise SystemExit("fixed-function regression compile failed:\\n" + compiled.stdout[-12000:])
        tested = subprocess.run([str(exe_path)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if tested.returncode:
            raise SystemExit("fixed-function regression failed:\\n" + tested.stdout[-12000:])
        print(tested.stdout.strip())
    print("PASS native ff.frag COLOROP 19/21 source assertions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
