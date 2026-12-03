#!/usr/bin/env python3
"""Build iOS ARM64 objects for the pinned native D3D9/Vulkan frontend and MojoShader.

This is a compile/archive gate only. It does not link the Sims 2 engine or the
private generated game corpus.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream"
OUT = ROOT / "build/ios-renderer-objects"
REPORT = ROOT / "ios-renderer-object-report.json"

D3D9_SOURCES = [
    "android/host/d3d9_atc.c",
    "android/host/d3d9_device.c",
    "android/host/d3d9_ff.c",
    "android/host/d3d9_filter.c",
    "android/host/d3d9_format.c",
    "android/host/d3d9_resource.c",
    "android/host/d3d9_shader.c",
    "android/host/d3d9_texcache.c",
    "android/host/d3d9_texel.c",
    "android/host/d3d9_thread.c",
]

RENDER_SOURCES = [
    "android/render/s2r_core.c",
    "android/render/s2r_draw.c",
    "android/render/s2r_ff.c",
    "android/render/s2r_filter.c",
    "android/render/s2r_format.c",
    "android/render/s2r_present.c",
    "android/render/s2r_process.c",
    "android/render/s2r_shaderlib.c",
    "android/render/s2r_texcache.c",
    "android/render/s2r_translate.c",
    "android/render/s2r_uifilter.c",
    "android/render/s2r_vkdriver.c",
    "android/render/s2r_vulkan.c",
]

HOST_EXTRA_SOURCES = [
    "android/host/audio.c",
]

# Build the upstream ETC2-only texture converter into the iOS engine. ETC2 is
# supported by the A14 GPU; omitting ASTC keeps first-run conversion smaller.
TEXTURE_CONVERTER_SOURCES = [
    "android/texconv/s2texconv.cpp",
    "reference/etcpak/ProcessRGB.cpp",
    "reference/etcpak/Tables.cpp",
    "reference/etcpak/Dither.cpp",
    "reference/etcpak/Decode.cpp",
]

IOS_COMPAT_SOURCES = [
    "ios/renderer/d3d9_gl_compat.c",
    "ios/renderer/d3d9_native_shared.c",
    "ios/renderer/texture_cache_bridge.c",
]

MOJO_SOURCES = [
    "mojoshader.c",
    "mojoshader_common.c",
    "mojoshader_assembler.c",
    "mojoshader_preprocessor.c",
    "mojoshader_lexer.c",
    "profiles/mojoshader_profile_common.c",
    "profiles/mojoshader_profile_glsl.c",
    "profiles/mojoshader_profile_d3d.c",
    "profiles/mojoshader_profile_bytecode.c",
]


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run(command: list[str]) -> str:
    p = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError("command failed: " + " ".join(command) + "\n" + p.stdout[-12000:])
    return p.stdout


def main() -> int:
    sdk = run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"]).strip()
    include_root = ROOT / "MoltenVK/Package/Release/MoltenVK/include"
    generated = UPSTREAM / "build/arm64/gen"
    generated.mkdir(parents=True, exist_ok=True)

    # Use the exact upstream built-in shader generator, not a hand-written include.
    import sys
    sys.path.insert(0, str(UPSTREAM / "tools"))
    import build_android
    build_android.render_builtins()

    common = [
        "xcrun", "--sdk", "iphoneos", "clang",
        "-target", "arm64-apple-ios16.0", "-isysroot", sdk,
        "-ffixed-x18", "-DVOID_IOS_APP=1", "-DVOID_GUEST_SEGMENTED=0", "-DGLES_SILENCE_DEPRECATION=1",
        "-DRECOMP_TRACE", "-std=gnu11", "-O2", "-fPIC",
        "-fvisibility=hidden", "-fno-strict-aliasing", "-fwrapv",
        "-ffp-contract=off", "-fno-math-errno", "-ffunction-sections",
        "-fdata-sections", "-Wall", "-Wno-unused-function",
        "-Wno-unused-variable", "-Wno-deprecated-declarations",
    ]
    includes = [
        UPSTREAM / "android/host",
        UPSTREAM / "android/runtime",
        UPSTREAM / "android/render",
        UPSTREAM / "android/launcher/native",
        UPSTREAM / "reference/mojoshader",
        UPSTREAM / "reference/dlmalloc",
        UPSTREAM / "reference/astcenc/Source",
        UPSTREAM / "reference/etcpak",
        UPSTREAM / "android/texconv",
        UPSTREAM / "build/arm64/gen",
        ROOT / "ios/renderer",
        ROOT / "ios/compat",
        include_root,
    ]
    flags = common[:]
    cxx_flags = common[:]
    cxx_flags[cxx_flags.index("clang")] = "clang++"
    cxx_flags.remove("-std=gnu11")
    cxx_flags += ["-std=c++17", "-DS2TC_NO_ASTC=1"]
    for path in includes:
        flags += ["-I", str(path)]
        cxx_flags += ["-I", str(path)]

    OUT.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []
    object_paths: list[Path] = []

    source_rows = [(UPSTREAM / relative, relative)
                   for relative in D3D9_SOURCES + HOST_EXTRA_SOURCES + RENDER_SOURCES + TEXTURE_CONVERTER_SOURCES]
    source_rows += [(ROOT / relative, relative) for relative in IOS_COMPAT_SOURCES]
    for source, relative in source_rows:
        if not source.is_file():
            raise SystemExit(f"required source missing: {relative}")
        obj = OUT / "objects" / (relative.replace("/", "__") + ".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        compile_flags = cxx_flags if source.suffix == ".cpp" else flags
        if relative.startswith("reference/etcpak/"):
            compile_flags = compile_flags + ["-DBCDEC_STATIC", "-DBCDEC_IMPLEMENTATION"]
        run(compile_flags + ["-c", str(source), "-o", str(obj)])
        results.append({
            "source": relative,
            "object": obj.relative_to(ROOT).as_posix(),
            "bytes": obj.stat().st_size,
            "sha256": digest(obj),
            "result": "PASS",
        })
        object_paths.append(obj)
        print(f"PASS: object {relative}", flush=True)

    # Preserve the compiled frontend as a real iOS ARM64 archive so the next
    # stage can inspect its complete linker boundary instead of treating a
    # directory of loose .o files as an integrated renderer.
    frontend_archive = OUT / "libS2RendererFrontend.a"
    run(["xcrun", "--sdk", "iphoneos", "libtool", "-static", "-o",
         str(frontend_archive), *[str(p) for p in object_paths]])
    frontend_defined = run(["xcrun", "nm", "-gU", str(frontend_archive)])
    # Darwin nm -u prints only symbol names (without the U type column).
    # Use -g instead so undefined entries retain their explicit U type.
    frontend_symbol_table = run(["xcrun", "nm", "-g", str(frontend_archive)])
    undefined_symbols = sorted({
        parts[-1] for line in frontend_symbol_table.splitlines()
        if len(parts := line.split()) >= 2 and parts[-2] == "U"
    })
    if not undefined_symbols:
        raise SystemExit(
            "renderer archive unexpectedly has no unresolved global symbols; "
            "refusing to publish an empty/invalid linker inventory"
        )
    defined_symbol_count = sum(
        1 for line in frontend_defined.splitlines() if line.split()
    )
    print(
        f"PASS: frontend archive {frontend_archive.stat().st_size} bytes; "
        f"{len(undefined_symbols)} unique undefined symbols for link audit",
        flush=True,
    )

    mojo_root = UPSTREAM / "reference/mojoshader"
    mojo_flags = common[:]
    mojo_flags.remove("-DVOID_IOS_APP=1")
    mojo_flags += [
        "-O2", "-DMOJOSHADER_FLIP_RENDERTARGET", "-DMOJOSHADER_DEPTH_CLIPPING",
        "-DSUPPORT_PROFILE_HLSL=0", "-DSUPPORT_PROFILE_ARB1=0",
        "-DSUPPORT_PROFILE_ARB1_NV=0", "-DSUPPORT_PROFILE_METAL=0",
        "-DSUPPORT_PROFILE_SPIRV=0", "-DSUPPORT_PROFILE_GLSPIRV=0",
        "-DSUPPORT_PROFILE_GLSL120=0", "-I", str(mojo_root),
        "-I", str(UPSTREAM / "android/runtime"),
    ]
    mojo_objects: list[Path] = []
    for relative in MOJO_SOURCES:
        source = mojo_root / relative
        if not source.is_file():
            raise SystemExit(f"required MojoShader source missing: {relative}")
        obj = OUT / "mojoshader-objects" / (relative.replace("/", "__") + ".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        run(mojo_flags + ["-c", str(source), "-o", str(obj)])
        mojo_objects.append(obj)
        results.append({
            "source": "reference/mojoshader/" + relative,
            "object": obj.relative_to(ROOT).as_posix(),
            "bytes": obj.stat().st_size,
            "sha256": digest(obj),
            "result": "PASS",
        })
        print(f"PASS: MojoShader {relative}", flush=True)

    archive = OUT / "libS2MojoShader.a"
    run(["xcrun", "--sdk", "iphoneos", "libtool", "-static", "-o", str(archive),
         *[str(p) for p in mojo_objects]])
    symbols = run(["nm", "-gU", str(archive)])
    for symbol in ("MOJOSHADER_parse", "MOJOSHADER_freeParseData"):
        if symbol not in symbols:
            raise SystemExit(f"MojoShader archive is missing exported symbol {symbol}")

    report = {
        "upstream_commit": "3bebe11e1067af564a3e43e3b943a6a8ed82413b",
        "target": "arm64-apple-ios16.0",
        "scope": "native D3D9/Vulkan frontend object compilation, frontend static archive, undefined-symbol inventory, and MojoShader static archive; no game corpus or final engine link",
        "renderer_frontend_archive": frontend_archive.relative_to(ROOT).as_posix(),
        "renderer_frontend_archive_bytes": frontend_archive.stat().st_size,
        "renderer_frontend_archive_sha256": digest(frontend_archive),
        "renderer_frontend_defined_symbol_count": defined_symbol_count,
        "renderer_frontend_unique_undefined_symbol_count": len(undefined_symbols),
        "renderer_frontend_undefined_symbols": undefined_symbols,
        "d3d9_object_count": len(D3D9_SOURCES),
        "host_extra_object_count": len(HOST_EXTRA_SOURCES),
        "renderer_object_count": len(RENDER_SOURCES),
        "texture_converter_object_count": len(TEXTURE_CONVERTER_SOURCES) + 1,
        "texture_converter": "ETC2-only upstream s2texconv with statically linked etcpak",
        "mojoshader_object_count": len(MOJO_SOURCES),
        "mojoshader_archive": archive.relative_to(ROOT).as_posix(),
        "mojoshader_archive_bytes": archive.stat().st_size,
        "mojoshader_archive_sha256": digest(archive),
        "objects": results,
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(results)} iOS ARM64 objects; MojoShader archive {archive.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
