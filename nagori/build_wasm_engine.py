#!/usr/bin/env python3
"""Compile and diagnostic-link the pinned Sims 2 Legacy lift for Nagori/WebAssembly.

All lifted C, objects, and the resulting engine remain in the ephemeral CI workspace.
Only a sanitized report is intended for artifact upload.
"""
from __future__ import annotations
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

def run(cmd, cwd, check=True):
    p = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and p.returncode:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(map(str,cmd))}\n{p.stdout[-3000:]}\n{p.stderr[-5000:]}")
    return p

def main():
    root = Path(os.environ.get("UPSTREAM_ROOT", "upstream")).resolve()
    port = Path(os.environ.get("PORT_ROOT", ".")).resolve()
    out = root / "build/wasm32"
    obj_root = out / "obj"
    out.mkdir(parents=True, exist_ok=True)
    obj_root.mkdir(parents=True, exist_ok=True)

    os.environ.setdefault("ANDROID_NDK", "/tmp/ndk")
    os.environ.setdefault("LOCALAPPDATA", "/tmp")
    sys.path.insert(0, str(root / "tools"))
    import build_android as build

    # Preserve the upstream build's special resource-enumeration clone before
    # native override names are applied to the original generated translation units.
    build.render_builtins()
    native_enum = build.resource_enumeration_source(local_xmm=True)

    dispatch = build.GENERATED / "dispatch/recomp_dispatch.c"
    if not dispatch.is_file():
        from liftlib import emit_dispatch
        entries, headers = [], []
        for module in build.available_modules():
            directory = build.GENERATED / f"{module}-x86"
            entries += json.loads((directory / "functions.json").read_text())
            headers.append((directory / f"{module}_funcs.h").as_posix())
        dispatch.parent.mkdir(parents=True, exist_ok=True)
        emit_dispatch(dispatch, entries, headers)
        print(f"GENERATED_DISPATCH: {dispatch.relative_to(root)}", flush=True)

    # Apply the exact pinned NATIVE_OVERRIDES list to ephemeral lifted C.
    patcher = port / "nagori/patch_native_overrides.py"
    run([sys.executable, str(patcher), "--root", str(root)], cwd=port)
    # Apply the renderer-specific WebGL 2 / GLES 3.0 adaptation before compiling.
    renderer_patcher = port / "nagori/patch_wasm_renderer.py"
    run([sys.executable, str(renderer_patcher), "--root", str(root)], cwd=port)

    generated = list(build.generated_sources())
    host = [p for p in build.host_sources()
            if p.name not in {"memory.c", "android_main.c", "castaway_resolver.c"}]
    render = [p for p in sorted(build.RENDER_DIR.glob("*.c"))
              if p.name not in {"s2r_vulkan.c", "s2r_vkdriver.c"}]
    mojo = [root / build.MOJO_DIR / name for name in build.MOJO_SOURCES]
    # Upstream compiles this generated register/dispatch clone with GENERATED_FLAGS,
    # not ordinary host flags. Keep it in the generated category for the same ABI macros.
    if native_enum is not None:
        generated.append(native_enum)
    extra = [
        root / "nagori/wasm_guest_memory.c",
        root / "nagori/wasm_guest_heap.c",
        root / "nagori/wasm_android_shims.c",
        root / "nagori/wasm_gl_compat.c",
        root / "nagori/wasm_egl_shim.c",
        root / "nagori/wasm_main.c",
        root / "nagori/wasmfs_bridge.c",
    ]

    sources = []
    for category, paths in (("generated", generated), ("host", host), ("render", render),
                            ("mojo", mojo), ("extra", extra)):
        for source in paths:
            source = Path(source).resolve()
            if not source.is_file():
                raise SystemExit(f"MISSING_SOURCE: {source}")
            sources.append((category, source))
    if not sources:
        raise SystemExit("NO_WASM_LINK_SOURCES")

    opt_level = os.environ.get("NAGORI_OPT_LEVEL", "0")
    if opt_level not in {"0", "1", "2", "3", "s", "z"}:
        raise SystemExit(f"INVALID_NAGORI_OPT_LEVEL: {opt_level}")
    strict_link = os.environ.get("NAGORI_STRICT_LINK", "0") == "1"
    common = [
        f"-O{opt_level}", "-g0", "-fno-strict-aliasing", "-fwrapv", "-fno-strict-overflow",
        "-fvisibility=hidden", "-fPIC", "-ffp-contract=off", "-fno-math-errno",
        "-ffunction-sections", "-fdata-sections", "-fno-builtin", "-msimd128",
        "-pthread", "-Wno-everything", "-sUSE_ZLIB=1",
        "-include", str(port / "nagori/wasm_posix_compat.h"),
    ]
    includes = [
        "-I" + str(root),
        "-I" + str(root / "android/runtime"),
        "-I" + str(root / "android/host"),
        "-I" + str(root / "android/render"),
        "-I" + str(root / "android/launcher/native"),
        "-I" + str(root / "reference/mojoshader"),
        "-I" + str(build.RENDER_GEN),
        "-I" + str(root / "nagori"),
        "-I" + str(root / "nagori/include"),
    ]
    generated_flags = common + includes + ["-DRECOMP_GENERATED_CODE"]
    host_flags = common + includes + [
        "-std=gnu11", "-D_FILE_OFFSET_BITS=64", "-DRECOMP_TRACE",
        "-DVOID_MEM_DIAG_IMPL",
    ]
    render_flags = common + includes + ["-DGL_GLEXT_PROTOTYPES=1", "-D_FILE_OFFSET_BITS=64"]
    mojo_flags = common + includes + [
        "-DMOJOSHADER_FLIP_RENDERTARGET", "-DMOJOSHADER_DEPTH_CLIPPING",
        "-DSUPPORT_PROFILE_HLSL=0", "-DSUPPORT_PROFILE_ARB1=0",
        "-DSUPPORT_PROFILE_ARB1_NV=0", "-DSUPPORT_PROFILE_METAL=0",
        "-DSUPPORT_PROFILE_SPIRV=0", "-DSUPPORT_PROFILE_GLSPIRV=0",
        "-DSUPPORT_PROFILE_GLSL120=0",
    ]
    extra_flags = common + includes + ["-std=gnu11", "-D_FILE_OFFSET_BITS=64", "-DVOID_MEM_DIAG_IMPL"]

    jobs = []
    for category, source in sources:
        if category == "generated":
            flags = generated_flags + ["-I" + str(source.parent)]
        elif category == "host":
            flags = host_flags + (["-DVOID_ANDROID_APP"] if source.name == "main.c" else [])
        elif category == "render":
            flags = render_flags
        elif category == "mojo":
            flags = mojo_flags
        else:
            flags = extra_flags
        rel = source.relative_to(root) if source.is_relative_to(root) else Path("port") / source.name
        obj = obj_root / category / rel.with_suffix(".o")
        obj.parent.mkdir(parents=True, exist_ok=True)
        jobs.append((source, obj, flags))

    start = time.time()
    failures = []
    compiled = 0
    object_bytes = 0
    def compile_one(job):
        source, obj, flags = job
        cmd = ["emcc", *flags, "-c", str(source), "-o", str(obj)]
        p = subprocess.run(cmd, cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode or not obj.is_file() or obj.stat().st_size == 0:
            return (False, source, p.returncode, p.stderr[-3500:] or p.stdout[-3500:])
        return (True, source, 0, obj.stat().st_size)

    print(f"BUILD_SOURCES: generated={len(generated)} host={len(host)} render={len(render)} mojo={len(mojo)} extra={len(extra)} total={len(jobs)}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(compile_one, job) for job in jobs]
        for index, future in enumerate(concurrent.futures.as_completed(futures), 1):
            ok, source, code, detail = future.result()
            if ok:
                compiled += 1
                object_bytes += detail
            else:
                error_lines = [line for line in detail.splitlines()
                               if "fatal error:" in line or " error:" in line]
                safe_errors = [line.replace(str(root), "<UPSTREAM>").replace(str(port), "<PORT>")[:700]
                               for line in error_lines[:12]]
                failures.append({"source": str(source.relative_to(root)) if source.is_relative_to(root) else source.name,
                                 "exit_code": code, "error_line_count": len(error_lines),
                                 "errors": safe_errors})
                print(f"COMPILE_FAIL: {source} exit={code} error_lines={len(error_lines)}", flush=True)
            if index % 25 == 0 or index == len(jobs):
                print(f"COMPILE_PROGRESS: {index}/{len(jobs)} passed={compiled} failed={len(failures)}", flush=True)
    if failures:
        report = {
            "status": "COMPILE_FAILED", "compiled": compiled, "failed": len(failures),
            "source_count": len(jobs), "object_bytes": object_bytes,
            "failures": failures[:100],
        }
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        raise SystemExit(f"WASM SOURCE COMPILE FAILED: {len(failures)}")

    objects = sorted(obj for _, obj, _ in jobs)
    # Map duplicate definitions and unresolved references to exact object owners.
    # This is diagnostic only: it lets the next audit distinguish an actual
    # missing host implementation from an API pulled in by an unrelated object.
    nm_tool = shutil.which("llvm-nm") or shutil.which("emnm")
    duplicate_owners = {}
    undefined_owners = {}
    if nm_tool:
        for obj in objects:
            nm = subprocess.run([nm_tool, "--defined-only", str(obj)], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            for line in nm.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 2 and fields[-2] in {"T", "D", "B", "R", "S", "W"}:
                    symbol = fields[-1]
                    duplicate_owners.setdefault(symbol, []).append(str(obj.relative_to(root)))
            nm = subprocess.run([nm_tool, "--undefined-only", str(obj)], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            for line in nm.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 2 and fields[-2] == "U":
                    symbol = fields[-1]
                    undefined_owners.setdefault(symbol, []).append(str(obj.relative_to(root)))
        duplicate_owners = {name: owners for name, owners in duplicate_owners.items()
                            if len(owners) > 1}
    link = [
        "emcc", *map(str, objects), f"-O{opt_level}", "-pthread", "-msimd128",
        "-sUSE_ZLIB=1", "-sFULL_ES3=1", "-sWASMFS", "-sFORCE_FILESYSTEM",
        "-sMIN_WEBGL_VERSION=2", "-sMAX_WEBGL_VERSION=2",
        "-sPROXY_TO_PTHREAD=1", "-sOFFSCREENCANVAS_SUPPORT=1", "-sOFFSCREEN_FRAMEBUFFER=1",
        "-sPTHREAD_POOL_SIZE=8", "-sALLOW_MEMORY_GROWTH=1",
        "-sINITIAL_MEMORY=268435456", "-sMAXIMUM_MEMORY=2147483648",
        "-sSTACK_SIZE=67108864", "-sDEFAULT_PTHREAD_STACK_SIZE=8388608",
        "-sWASM_BIGINT=1", "-sENVIRONMENT=web,worker",
        "-sGL_ENABLE_GET_PROC_ADDRESS=1", "-sGL_WORKAROUND_SAFARI_GETCONTEXT_BUG=1",
        "-sEXPORTED_RUNTIME_METHODS=ccall,cwrap,FS,ENV,callMain,stringToUTF8,lengthBytesUTF8,PThread",
        "-sEXPORTED_FUNCTIONS=_main,_wasmfs_create_jsimpl_backend,_wasmfs_create_file,_ufront_wasmfs_register,_ufront_wasmfs_set_pending,_malloc,_free,_close",
        "--post-js", str(root / "nagori/wasmfs_main_post.js"),
        "-sINVOKE_RUN=0", "-sEXIT_RUNTIME=0",
        f"-sERROR_ON_UNDEFINED_SYMBOLS={1 if strict_link else 0}", "-sASSERTIONS=1",
        "-Wl,--gc-sections", "-Wno-error=pthreads-mem-growth",
        "-o", str(out / "sims2_recomp.js"),
    ]
    linked = run(link, cwd=root, check=False)
    (out / "link.stdout.txt").write_text(linked.stdout)
    (out / "link.stderr.txt").write_text(linked.stderr)
    unresolved = sorted(set(
        line.split("undefined symbol:",1)[1].strip().split()[0].strip("'\"")
        for line in (linked.stdout + "\n" + linked.stderr).splitlines()
        if "undefined symbol:" in line
    ))
    wasm = out / "sims2_recomp.wasm"
    js = out / "sims2_recomp.js"
    if linked.returncode == 0 and js.is_file():
        generated_js = js.read_text(errors="replace")
        if not ("PThread" in generated_js and
                ('Module["PThread"]' in generated_js or "Module.PThread" in generated_js)):
            raise SystemExit("PTHREAD_EXPORT_GATE_FAILED: linked glue does not expose Module.PThread")
        print("PASS: generated Emscripten glue exports Module.PThread", flush=True)
    # Keep linker diagnostics, but never include source excerpts or generated C.
    diagnostic_lines = []
    for line in (linked.stdout + "\\n" + linked.stderr).splitlines():
        low = line.lower()
        if any(token in low for token in ("error:", "wasm-ld:", "undefined symbol:", "duplicate symbol",
                                          "duplicate definition", "undefined reference", "fatal error:")):
            clean = line.replace(str(root), "<UPSTREAM>")
            clean = clean.replace(str(port), "<PORT>")
            diagnostic_lines.append(clean[:700])
    report = {
        "status": "LINKED_WITH_UNRESOLVED" if linked.returncode == 0 and unresolved else
                  "LINKED" if linked.returncode == 0 else "LINK_FAILED",
        "upstream_commit": "3bebe11e1067af564a3e43e3b943a6a8ed82413b",
        "compiled": compiled, "source_count": len(jobs), "object_bytes": object_bytes,
        "link_exit_code": linked.returncode,
        "optimization_level": opt_level,
        "strict_undefined_symbol_gate": strict_link,
        "wasm_bytes": wasm.stat().st_size if wasm.exists() else 0,
        "js_bytes": js.stat().st_size if js.exists() else 0,
        "undefined_symbol_count": len(unresolved),
        "undefined_symbols": unresolved[:500],
        "undefined_symbol_owners": {
            symbol: undefined_owners.get(symbol, []) for symbol in unresolved
        },
        "duplicate_symbol_owners": {
            name: duplicate_owners.get(name, []) for name in
            ("void_audio_pause_state", "void_install_fault_handlers", "void_android_frame_presented")
        },
        "link_diagnostics": diagnostic_lines[:120],
        "elapsed_seconds": round(time.time()-start,2),
        "private_game_binaries_uploaded": False,
        "generated_game_c_uploaded": False,
        "object_files_uploaded": False,
        "engine_binary_uploaded": False,
        "note": ("Strict undefined-symbol link gate; no Nagori launch or gameplay is claimed." if strict_link else "Diagnostic link only. Undefined symbols are allowed for this gate; no Nagori launch or gameplay is claimed.")
    }
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    if linked.returncode:
        raise SystemExit("WASM LINK FAILED")

if __name__ == "__main__":
    main()
