# Nagori WASM Feasibility Audit — Sims 2 Legacy

**Status:** SOURCE AUDIT COMPLETE; WASM BUILD NOT RUN  
**Audited upstream:** `phys-winner/pc_decomp_ts2` at `3bebe11e1067af564a3e43e3b943a6a8ed82413b`  
**Target package reference:** the previously audited Mac Golden Reference Nagori package (not a Legacy-compatible engine).  
**Scope:** determine whether the existing Android/Linux recompilation host can be retargeted to Nagori WASM without assuming undocumented Nagori APIs.

## Executive decision

The upstream source contains a substantial, already-lifted Sims 2 Legacy engine, but its current host is **not a portable WASM host**. A direct `emcc` flag substitution is not a viable port plan.

The main blockers are:

1. **Guest address space:** the runtime assumes a contiguous 4 GiB guest VA window at a fixed native pointer base.
2. **Virtual memory semantics:** the host uses `mmap`, `mprotect`, `munmap`, page-fault handling and host signals to emulate Win32 memory.
3. **Renderer boundary:** the Android implementation owns an EGL/GLES or Vulkan context and a native render thread. Nagori's package path uses a host draw bridge; compatibility with that bridge has not been established.
4. **Threading:** the host has multiple pthreads, condition variables, atomics and waits. Browser pthreads require SharedArrayBuffer and cross-origin isolation; the Nagori import/runtime's support for those requirements is unknown.
5. **Filesystem:** the host resolves Windows paths over POSIX directories and expects ordinary synchronous file operations. The 12.16 GiB Legacy install cannot be assumed to fit inside browser-managed storage or a Nagori package.
6. **Native assumptions:** signal/fault recovery, CPU affinity, Android/JNI/EGL APIs and Linux process interfaces need explicit replacements or compile-time exclusion.

**Recommendation:** preserve the lifted game code and build a small, isolated WASM host prototype. Do not attempt to compile the complete Android host as the first experiment. Do not produce or label a ZIP as playable until the WASM engine, Nagori host contract and on-device launch are verified.

## Source evidence

### A. Address translation is native-pointer based

In `android/runtime/recomp_types.h`:

- `VOID_GUEST_BASE` is `0x2000000000ull` for the ARM64/native desktop model.
- `VOID_GUEST_SPAN` is `0x100000000ull` (4 GiB).
- `ADDR(va)` is `(uintptr_t)(uint32_t)(va) + (uintptr_t)VOID_GUEST_BASE`.
- `GPTR(va)` casts that address to a host pointer; `GVA(p)` reverses it.

This cannot be carried over literally to wasm32: a 32-bit WebAssembly linear-memory index cannot represent the native base pointer plus a 4 GiB guest window. A WASM implementation needs a new guest-address translation layer and a defined layout for guest bytes, host heap, stack, static data and runtime metadata. Memory64 is not assumed because Nagori's WASM runtime support has not been verified.

### B. Win32 virtual memory emulation depends on OS VM primitives

In `android/host/memory.c`:

- `void_guest_reserve()` reserves a fixed contiguous 4 GiB native mapping with `mmap(... PROT_NONE ...)`.
- `reserve_exact()`, `commit_range()` and protection paths use `mmap`, `mprotect` and `munmap`-style behavior.
- The host tracks per-page reserve/commit/protection state and relies on host page size.
- `void_fault_guest()` translates native fault addresses back to guest VAs.

In `android/host/core.c`, the runtime installs native fault handlers. WASM linear memory does not provide an equivalent way for this host code to reserve arbitrary guest VAs and dynamically change OS page protections. The replacement must explicitly emulate Win32 allocation/protection semantics inside a WASM memory arena; it cannot depend on SIGSEGV-driven lazy page commitment.

### C. Current renderer is a native graphics backend

The Android build script selects `android/host` and `android/render` sources. The host's `d3d9_gl.c` initializes EGL and a GLES context. `android/render/s2r_gles.c` uses EGL, Android Native Window and GLES entry points. The renderer thread in `android/host/d3d9_thread.c` records D3D calls into a ring and replays them on a separate host thread.

That is not the same interface as the Mac Golden Reference's Nagori app-draw bridge. The current audit has not obtained an authoritative Nagori draw-stream contract or verified that this upstream D3D9 renderer can feed it. Therefore the renderer must be treated as a separate port target, not as a solved compile issue.

### D. Threading has deployment constraints

The host uses pthreads, mutexes, condition variables and atomics for guest threads and render/audio workers. Emscripten can implement pthreads using SharedArrayBuffer and Web Workers, but browser deployment requires cross-origin isolation (COOP/COEP). Blocking waits on the browser main thread can also deadlock or freeze the page.

Nagori's package import mechanism and runtime have not been verified to provide the required isolation headers, SharedArrayBuffer, worker creation and lifecycle. A no-pthreads build is a possible separate experiment, but the guest/render/audio concurrency assumptions must first be tested; it is not automatically equivalent.

### E. Filesystem is POSIX-path based, not a Nagori package provider

`android/host/files.c` resolves Windows paths into mounted host directories using POSIX directory and file APIs. `android/host/main.c` initializes the game root, userdata root, overlays, registry and shader folders before loading the EP9 image.

The user's audited Legacy install contains 16 required packs and approximately 12.16 GiB; SP3 is absent. The builder deliberately preserves all files under each present pack. There is no verified Nagori API yet for streaming this directory tree into the WASM engine without copying it into browser storage or embedding it in the ZIP. This needs a host filesystem contract and an explicit storage plan.

## Portability matrix

| Subsystem | Current upstream | WASM/Nagori status | Required work |
|---|---|---|---|
| Lifted Sims2/ijl15 C | Generated C from x86 recompilation | Likely reusable; not compiled in this target | Compile smoke test, resolve ABI/compiler assumptions |
| Guest address translation | Fixed native 4 GiB pointer window | Incompatible as-is | New guest arena and pointer translation |
| Win32 VM | mmap/mprotect/page faults | Incompatible as-is | Explicit page metadata and bounds/protection checks |
| Win32 HLE imports | Host C runtime + OS services | Partially reusable | Audit each imported API and replace unsupported OS calls |
| Threads | Native pthreads, condvars, render/audio workers | Conditional | Prove Nagori workers + SharedArrayBuffer or design single-threaded scheduling |
| D3D9 renderer | EGL/GLES/Vulkan native | Not Nagori bridge-compatible by evidence available | Implement a renderer adapter against a verified Host contract |
| Audio | Native audio backends | Unverified | Identify Nagori audio API and adapt callback/clock semantics |
| Filesystem | Synchronous POSIX mounts over Windows paths | Unverified | Define external data provider, file handles, async behavior and persistent userdata |
| Input/window | Android activity/window APIs | Incompatible as-is | Nagori input, lifecycle, orientation and viewport adapter |
| Packaging | Android APK/runtime ZIP | Separate target | Engine manifest + verified Nagori package contract |

## Recommended proof sequence (no speculative bulk rewrite)

### Gate 1 — Compile-only portability probe

Create a dedicated `wasm32-emscripten` target that compiles only:
- generated Sims2 and ijl15 translation units;
- the neutral register/recomp runtime;
- a minimal test entry point.

Do not include Android host, EGL renderer, Vulkan, JNI, signal handlers or current `memory.c` in this first target. The probe must report the first unsupported compiler/ABI assumptions and link unresolved symbols. This only proves lifted-code portability; it does **not** prove the game can boot.

### Gate 2 — Guest-memory micro-harness

Implement a small WASM guest-memory arena and test:
- guest VA to WASM offset translation;
- fixed image claims at EP9 and ijl15 guest bases;
- reserve/commit/decommit/release;
- read/write protection metadata;
- bounds checks and overlapping allocations;
- guest heap allocation and file-backed image loading.

Compare the test cases with the existing native VM tests. Do not claim equivalence until the same cases pass.

### Gate 3 — Minimal boot without graphics

Port the Win32 HLE services needed to load the EP9 PE image, initialize imports, create the simulated registry/filesystem and reach the game entry point. Use a stub renderer and stub audio only for this diagnostic. Record every unsupported import and filesystem call.

### Gate 4 — Nagori Host integration

Obtain or experimentally verify the exact Nagori contract for:
- package entry point and version;
- data-root mounting / file streaming;
- draw command submission and readback;
- frame acknowledgement and backpressure;
- input, audio and lifecycle;
- worker/shared-memory support.

Only then implement the renderer and I/O adapters.

### Gate 5 — Real-device acceptance

Build the ZIP with the validated engine manifest, import it into the user's Nagori installation, and verify boot, neighborhood load, 3D scene, audio, input, save/reload and repeated launches. A successful CI build or WASM validation alone is not playable-device proof.

## Explicit non-claims

- No Legacy-compatible WASM engine has been built by this audit.
- No Nagori Host contract has been independently verified.
- No playable Legacy ZIP has been produced.
- The Mac Golden Reference package is not a substitute for the Legacy engine.
- The 12.16 GiB game input validation only proves the local game files pass the builder's input checks.

## References

- Upstream source: `phys-winner/pc_decomp_ts2`, audited commit `3bebe11e1067af564a3e43e3b943a6a8ed82413b`.
- Emscripten pthread requirements: https://emscripten.org/docs/porting/pthreads.html
- Emscripten memory settings / MAXIMUM_MEMORY: https://emscripten.org/docs/tools_reference/settings_reference.html
- Chrome guidance on WASM workers, COOP/COEP and runtime testing: https://developer.chrome.com/docs/modern-web-guidance/guides/wasm/cpp-on-the-web

## Gate 1 follow-up — exact build-pipeline blockers

A second source pass inspected the pinned upstream tools/lift_sims2.py, tools/build_android.py, android/runtime/recomp_types.h, tools/liftlib.py, port.example.json and .gitignore.

### 1. Generated C is a local build product

- tools/lift_sims2.py reads the hash-pinned PE images from original/Sims2EP9.exe and original/ijl15.dll, as configured by the ignored local port.json.
- It validates each input SHA-256 against the Legacy pins before generating generated/sims2-x86/, generated/ijl15-x86/, and generated/dispatch/.
- Each generated module's report.json enumerates the C translation units; tools/build_android.py:generated_sources() uses those reports to select the files.
- The upstream .gitignore excludes original game binaries and generated/build outputs. Those files are not present in the audited public Git tree. This is intentional and must remain so; do not commit the Legacy EXE, DLL, lifted C, or game data into this repository.

### 2. Existing --compile-only is not a WASM target

The upstream Android builder's --compile-only flag suppresses host and renderer source loops, but it still uses its hard-coded Android NDK target and Android-specific compiler flags. It is not an Emscripten build mode and cannot be reused by changing only the compiler executable.

### 3. Current runtime header rejects wasm32 before compilation

At the audited commit, android/runtime/recomp_types.h has an architecture guard that errors unless the target is ARM32/ARM64 (or its explicit Linux x86-64 desktop-test mode). It also defines the ARM64 guest base as 0x2000000000 and a 4 GiB span. A wasm32 compiler therefore cannot consume this header unchanged.

A compile-only probe may use a separate temporary WASM compatibility header to test generated C syntax and compiler assumptions, but it must not be represented as a working guest-memory implementation. The probe must not fake __arm__ or __aarch64__ globally, because that would select target-specific compiler/system-header paths and conceal ABI errors. The temporary header must be explicit, versioned, and restricted to this compile experiment.

### 4. Reproducible Gate 1 input contract

Before the first meaningful Emscripten run, the local source workspace must contain:
- the pinned Legacy EP9 executable and ijl15.dll with the exact hashes already recorded in the input audit;
- a valid local port.json mapping those images to original/;
- generated Sims2 and ijl15 module directories, each with a non-empty report.json, source list and generated headers;
- the merged dispatch source and both module headers.

The probe should then compile every translation unit named by the two reports plus the dispatch translation unit, using a temporary WASM-only runtime-header shim and a separate output directory. It must emit a machine-readable manifest containing source count, per-source compiler result, diagnostics, compiler version, exact upstream commit, image hashes, shim hash, and unresolved-symbol inventory (from the resulting object files). No link-to-playable-engine claim is permitted.

**Gate 1 status: BLOCKED — source selection and target-header incompatibility are now identified; no Emscripten compile has yet been run.** The next implementation task is a narrowly scoped local probe script and its test fixture. It must not require uploading the user's full game installation or committing any game-derived artifacts to GitHub.
