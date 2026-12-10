# Nagori 4.9.4 iOS IPA: static REA findings

Audit date: 2026-12-09  
Scope: read-only analysis of the user-provided `NGR 4.9.4.ipa` archive on Desktop. ZIP entries, Info.plist, Mach-O headers/load commands/symbol tables, and selected resource names were inspected in memory. No archive contents were extracted to disk, modified, or uploaded. This report contains metadata, hashes, and symbol names only; it does not contain app binaries or game assets.

Labels:
- **VERIFIED** — directly observed/computed from the IPA.
- **NOT FOUND** — absent from the searched archive/resource set.
- **UNVERIFIED** — cannot be established from this encrypted IPA or from metadata alone.

## Summary

- **VERIFIED:** The IPA is a 251,098,648-byte ZIP with SHA-256 `902c8c7a7c5092f44358f093266a94aae3d45412f4e455f6588029664618dccb`. It contains 2,906 ZIP entries, 266,141,560 uncompressed bytes.
- **VERIFIED:** The app is `com.01lab.nagori`, version 4.9.4, ARM64, iPhone/iPad, and requires iOS 17.6 or later. Build metadata reports iOS SDK 26.0.
- **VERIFIED:** The 173,917,136-byte main Mach-O executable is marked with `LC_ENCRYPTION_INFO_64 cryptid=1`; its main code range is encrypted in this artifact. The plaintext symbol table and load commands are still inspectable, but direct disassembly/decompilation of the encrypted range is **UNVERIFIED/unavailable from this IPA**.
- **VERIFIED:** The IPA bundles `PVlibDolphin-ios.framework` (bundle ID `org.dolphin-emu`) with visible PowerPC/Wii/Dolphin and `Metal::Gfx` backend symbols.
- **Conclusion from the symbols:** That Dolphin Metal backend is evidence for the bundled Dolphin/GameCube/Wii graphics path. It is **not evidence** that the backend understands the Sims 2 Nagori D3D9 stream. The main app may separately implement a D3D9 consumer, but that code is inside the encrypted executable and remains **UNVERIFIED**.
- **NOT FOUND:** No HTML, JavaScript, WASM, or WebKit bridge source assets were found in the IPA bundle. The Info.plist declares the inter-app scheme `nagori`; it does not declare a `bridge` scheme. A WebKit custom scheme can be registered programmatically, so this does not prove a `bridge://` handler is absent.
- **VERIFIED:** No app binary was uploaded to GitHub. The report records checksums only.

## Input artifact and inventory

User-visible source: `Desktop\NGR 4.9.4.ipa` (the public report intentionally omits the local Windows account path). On disk it was located under the user's OneDrive Desktop.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| IPA archive | 251,098,648 | `902c8c7a7c5092f44358f093266a94aae3d45412f4e455f6588029664618dccb` |
| Main app executable, `Payload/Nagori.app/Nagori` | 173,917,136 | `9487ca502472d9a1a8b563c9b2103db0298011ef14b624de9330004ce4534c45` |
| Dolphin framework executable, `Payload/Nagori.app/Frameworks/PVlibDolphin-ios.framework/PVlibDolphin-ios` | 29,408,048 | `6654e4513c59df5fae9804075c1ffe65d06d5c321fbb8174c733d564c53037ce` |
| Widget executable, `Payload/Nagori.app/PlugIns/NGRWidget.appex/NGRWidget` | 272,928 | `d31292ac987e3c9a3052fca91235db2c3d94cbd7b40b77ffa430d4480439f09a` |
| `default.metallib` | 52,140 | `81dfb7a085d2b9351da6d30a219554c9c3cca49b95b2be898b71e6b08472b6c6` |
| `Sys/Shaders/acidmetal.glsl` | 227 | `e9400469ebbd1419e20c79880671e42e086d42d5c7214fb3094cb1625e9372c5` |

The main bundle contains 2,766 files. Selected extension counts: 5 plists, 35 localized strings files, 95 text files, 62 JSON files, and one metallib. It contains zero `.html`, `.htm`, `.js`, `.mjs`, and `.wasm` files. The resource tree includes Dolphin-style `Sys/` data and shader resources.

## Bundle metadata

From `Payload/Nagori.app/Info.plist`:

~~~text
CFBundleIdentifier = com.01lab.nagori
CFBundleExecutable = Nagori
CFBundleShortVersionString = 4.9.4
MinimumOSVersion = 17.6
UIDeviceFamily = [1, 2]
UIRequiredDeviceCapabilities = [arm64]
DTPlatformVersion = 26.0
DTSDKName = iphoneos26.0
CFBundleURLSchemes = [nagori]
WKAppBoundDomains = absent
~~~

**Interpretation:** `nagori://` is the declared app URL/deep-link scheme. `bridge://` is a separate potential in-app WebKit scheme and would normally be registered in native code at runtime, not necessarily listed in Info.plist. Its registration cannot be confirmed from this plist.

The main executable's relevant linked libraries include:

~~~text
@rpath/PVlibDolphin-ios.framework/PVlibDolphin-ios
/System/Library/Frameworks/OpenGLES.framework/OpenGLES
/System/Library/Frameworks/Metal.framework/Metal
/System/Library/Frameworks/MetalKit.framework/MetalKit
/System/Library/Frameworks/WebKit.framework/WebKit
~~~

These dependencies show that the host app links WebKit and native graphics frameworks. They do not identify which renderer handles a particular port or protocol.

## Mach-O facts

### Main app executable

- **VERIFIED:** ARM64 (`cpu_type=0x0100000c`), `MH_EXECUTE`, 88 load commands.
- **VERIFIED:** `LC_BUILD_VERSION` platform iOS, minimum 17.6 (`0x110600`), SDK 26.0 (`0x1a0000`).
- **VERIFIED:** `LC_ENCRYPTION_INFO_64`: `cryptoff=16384`, `cryptsize=165838848`, `cryptid=1`.
- **VERIFIED:** Mach-O symbol table contains 3,841 entries/names inspected. Relevant visible names include:
  - `__Z22StaticRecompFindModule...`
  - `__Z24StaticRecompAttachModule...`
  - `__ZNK16StaticRecompCore14IsModuleActiveEv`
  - `_staticrecomp_register_module`
  - `__ZN6Config27GFX_SHADER_COMPILER_THREADSE`
  - `__ZN6Config30GFX_SHADER_PRECOMPILER_THREADSE`
  - `_OBJC_CLASS_$_WKWebView`, `_OBJC_CLASS_$_WKWebViewConfiguration`
  - `_OBJC_CLASS_$_CAMetalLayer`
  - `_glDrawArrays`, `_glDrawElements`
- **NOT FOUND in visible main-app symbol names searched:** names matching `D3D9`, `DRAW_STREAM`, `g3_rec`, `WKURLSchemeHandler`, or `WKURLSchemeTask`.
- This is **not proof those features are absent**: symbols may be stripped, obfuscated, or hidden in the encrypted range / loaded components.

### PVlibDolphin iOS framework

- **VERIFIED:** Bundle ID `org.dolphin-emu.PVlibDolphin-ios`; executable is `PVlibDolphin-ios`.
- **VERIFIED:** ARM64 `MH_DYLIB`, minimum iOS 17.0; `LC_ENCRYPTION_INFO_64 cryptid=1`.
- Visible symbols identify Dolphin-specific domains, including `PowerPC`, `Wii`, `WiimoteEmu`, `VideoBackendBase`, `StaticRecompCore`, and a `Metal::Gfx` backend.
- Relevant visible `Metal::Gfx` symbols include `Draw`, `DrawIndexed`, `SetPipeline`, `SetTexture`, `SetViewport`, `CreateTexture`, `CreatePipeline`, `SetFramebuffer`, `CreateFramebuffer`, `CreateShaderFromMSL`, `CreateShaderFromBinary`, `CreateShaderFromSource`, `DispatchComputeShader`, `CreateNativeVertexFormat`, and `PresentBackbuffer`.
- Exact symbol-name scan: **0** matches for `D3D9`, `DRAW_STREAM`, and `g3_rec` in the framework's symbol names.
- **Interpretation, high confidence:** The bundle ID plus PowerPC/Wii/Dolphin symbols place this Metal backend in the Dolphin emulator domain. Generic methods named `Draw`, `SetTexture`, or `PresentBackbuffer` do not establish an external D3D9 stream API.

## Plaintext resource scan

The read-only scan covered small textual resources (`.plist`, `.strings`, `.txt`, `.json`, `.xml`, `.html`, `.js`, and `.entitlements`). It found **zero** resource-file matches for:

~~~text
NAGORI_D3D
bridge://h/draw
DRAW_STREAM
WKURLSchemeHandler
WKScriptMessageHandler
~~~

- **NOT FOUND:** packaged WebKit page source, port WASM, or bridge handler source.
- **VERIFIED:** `default.metallib` and `Sys/Shaders/acidmetal.glsl` exist.
- **UNVERIFIED:** whether `default.metallib` contains app UI/compositor shaders, a port renderer, or both. Its filename and size do not establish its caller or purpose.
- The absence of `bridge` in Info.plist or loose files does not rule out native code that registers the handler programmatically.

## What this means for the Sims 2 port

### Verified

- The separate Sims 2 port package selects `draw=app`, `NAGORI_D3D=1`, `NAGORI_D3D_APP=1`, and posts opaque draw/readback buffers through `bridge://h/draw`.
- Nagori 4.9.4 links WebKit, OpenGLES, Metal, and MetalKit.
- Nagori 4.9.4 bundles a Dolphin Metal graphics backend for its Dolphin runtime.
- The principal app executable is encrypted in this IPA and its stream consumer cannot be inspected directly from the artifact.

### Not established

- Whether Nagori 4.9.4 actually implements a D3D9-to-Metal or D3D9-to-OpenGLES consumer for this Sims 2 stream.
- Whether its custom-scheme handler uses `WKURLSchemeHandler`, `WKScriptMessageHandler`, or another transport.
- Whether `PVlibDolphin-ios` is called only for Dolphin games or is also used for generic host presentation.
- What shaders are stored in `default.metallib` and who loads them.
- Whether the actual iOS app provides the required shared-memory/thread behavior and 1 GiB memory budget for this package.

The IPA is useful for identifying the host's platform/runtime pieces, but the Dolphin Metal backend is not a substitute for the missing D3D9 stream specification or a confirmed Nagori D3D9 consumer.

## Advisor cross-check

A high-level review in the user's Gemini Enterprise session reached the same architectural distinction: `PVlibDolphin-ios` / `Metal::Gfx` indicates Dolphin's GameCube/Wii graphics backend, not evidence of a Sims 2 `NAGORI_D3D` stream consumer. This is secondary analysis only; the primary evidence in this report is the plist, Mach-O metadata, linked libraries, and visible symbol names. The reviewer also confirmed that `bridge://` not appearing in Info.plist is inconclusive because WebKit custom schemes can be registered at runtime.

## Raw output excerpts

~~~text
ZIP_ENTRIES 2906
TOTAL_UNCOMPRESSED_BYTES 266141560
TOTAL_COMPRESSED_BYTES 250537944
...
CFBundleIdentifier = com.01lab.nagori
CFBundleShortVersionString = 4.9.4
MinimumOSVersion = 17.6
UIDeviceFamily = [1, 2]
UIRequiredDeviceCapabilities = [arm64]
DTPlatformVersion = 26.0
DTSDKName = iphoneos26.0
CFBundleURLSchemes = [nagori]
~~~

Main executable parser output:

~~~text
MACHO cpu=arm64(0x0100000c) filetype=MH_EXECUTE ncmds=88
LC_BUILD_VERSION platform=2 minos=0x110600 sdk=0x1a0000
LC_ENCRYPTION_INFO_64 cryptoff=16384 cryptsize=165838848 cryptid=1
~~~

Resource scan output:

~~~text
APP_BUNDLE_FILE_COUNT 2766
SELECTED_EXTENSION_COUNTS {'.plist': 5, '.strings': 35, '.txt': 95, '.metallib': 1, '.json': 62}
...
MAIN_INFO_PLIST_URL_TYPES [{'CFBundleURLName': 'com.01lab.nagori', 'CFBundleURLSchemes': ['nagori']}]
PLIST_KEY WKAppBoundDomains None
PLIST_KEY MinimumOSVersion '17.6'
PLAIN_TEXT_MATCH_FILE_COUNT 0
~~~

The full ZIP entry listing was intentionally not committed: it mostly enumerates bundled emulator/game resources. No IPA or extracted binary was uploaded.


## Follow-up static REA: IPA framework Metal symbols and Nagori GPU hook (2026-12-10)

### IPA archive and FairPlay boundaries

- **VERIFIED:** IPA path: `C:\\Users\\kitsa\\OneDrive\\Desktop\\NGR 4.9.4.ipa`; archive size 251,098,648 bytes; SHA-256 `902c8c7a7c5092f44358f093266a94aae3d45412f4e455f6588029664618dccb`. Read with Python's ZIP reader; no member was extracted to disk.
- **VERIFIED:** The archive has 2,906 members and one embedded framework path: `Payload/Nagori.app/Frameworks/PVlibDolphin-ios.framework`. The two largest code members are the app main executable (173,917,136 bytes) and `PVlibDolphin-ios` (29,408,048 bytes).
- **VERIFIED:** The main app executable is ARM64 Mach-O, `MH_EXECUTE`, SHA-256 `9487ca502472d9a1a8b563c9b2103db0298011ef14b624de9330004ce4534c45`, with FairPlay `cryptid=1` and encrypted range file offsets 16,384–165,855,232.
- **VERIFIED:** The app's `__TEXT,__cstring`, `__TEXT,__objc_classname`, and `__TEXT,__objc_methname` sections fall inside that encrypted range. Therefore a raw string scan of these bytes is **not useful evidence** about absent bridge or renderer names. No attempt was made to decrypt or bypass FairPlay.

### PVlibDolphin iOS framework

- **VERIFIED:** IPA member: `Payload/Nagori.app/Frameworks/PVlibDolphin-ios.framework/PVlibDolphin-ios`; 29,408,048 bytes; SHA-256 `6654e4513c59df5fae9804075c1ffe65d06d5c321fbb8174c733d564c53037ce`.
- **VERIFIED:** It is an ARM64 `MH_DYLIB` Mach-O with FairPlay `cryptid=1`, encrypted range file offsets 32,768–19,660,800. Its visible symbol table has 205,012 entries; symbol names are available outside the encrypted code, but implementation bodies remain encrypted.
- **VERIFIED:** The symbol table includes Dolphin-style Metal renderer symbols such as `Metal::Gfx::PresentBackbuffer`, `Metal::Gfx::CreateShaderFromMSL`, `Metal::StateTracker::BeginRenderPass`, `Metal::StateTracker::SetTexture`, and `Metal::StateTracker::FlushEncoders`. The symbol-name scan found 334 matches for `Metal`/renderer terms.
- **VERIFIED:** Two app-named global variables appear as defined symbols in `__DATA,__common`: `PPCAnalyst::g_nagori_no_follow` at value `0x1e7ce08`, and `Fifo::g_nagori_gpu_jobs_hook` at value `0x206f3f8`. Their names are present in the visible symbol table, not as readable function bodies.
- **UNVERIFIED:** What `g_nagori_gpu_jobs_hook` changes, what consumes it, and whether it has any relationship to the Sims 2 D3D9 stream. The framework is FairPlay-encrypted, and no public source hit for these exact names was found in the scoped searches.
- **VERIFIED (symbol-table scope):** The main app executable's visible symbol table has 3,841 entries and no names matching `nagori`, `gpu_jobs_hook`, `PPCAnalyst`, `Fifo`, `D3D9`, `Direct3D`, `DRAW_STREAM`, `g3_rec`, or `nd3d`. Thus there is no direct reference to these hook globals in its recorded symbol names. This does not rule out runtime lookup or an indirect call from encrypted code.
- **NOT FOUND (scoped to visible symbol names and raw byte strings):** `D3D9`, `Direct3D`, `DRAW_STREAM`, `g3_rec`, `nd3d`, `bridge://h/draw`, and `WKURLSchemeHandler` in the framework scans. This is not a proof of absence inside encrypted code.
- **VERIFIED:** The IPA also contains `Payload/Nagori.app/default.metallib`, 52,140 bytes, SHA-256 `81dfb7a085d2b9351da6d30a219554c9c3cca49b95b2be898b71e6b08472b6c6`, with Metal library magic `4d 54 4c 42` (`MTLB`). This confirms a compiled Metal library is packaged; it does not show that this library consumes Nagori's D3D9 stream.

Raw in-memory IPA and Mach-O output:

~~~text
ZIP_MEMBERS=2906
FRAMEWORK_PATHS=Payload/Nagori.app/Frameworks/PVlibDolphin-ios.framework
MAIN_BYTES=173917136
MAIN_SHA256=9487ca502472d9a1a8b563c9b2103db0298011ef14b624de9330004ce4534c45
MAIN_MAGIC=0xfeedfacf CPUTYPE=16777228 FILETYPE=2
MAIN_ENCRYPTION cryptoff=16384 cryptsize=165838848 cryptid=1
MAIN_SECTIONS __TEXT,__cstring fileoff=163800192 size=768524
MAIN_SECTIONS __TEXT,__objc_classname fileoff=164568716 size=483
MAIN_SECTIONS __TEXT,__objc_methname fileoff=165090420 size=37459
FRAMEWORK_BYTES=29408048
FRAMEWORK_SHA256=6654e4513c59df5fae9804075c1ffe65d06d5c321fbb8174c733d564c53037ce
FRAMEWORK_MAGIC=0xfeedfacf CPUTYPE=16777228 FILETYPE=6
FRAMEWORK_ENCRYPTION cryptoff=32768 cryptsize=19628032 cryptid=1
FRAMEWORK_SYMBOLS=205012
DEFINED_SYMBOL PPCAnalyst::g_nagori_no_follow section=__DATA,__common value=0x1e7ce08
DEFINED_SYMBOL Fifo::g_nagori_gpu_jobs_hook section=__DATA,__common value=0x206f3f8
DEFAULT_METALLIB_BYTES=52140 SHA256=81dfb7a085d2b9351da6d30a219554c9c3cca49b95b2be898b71e6b08472b6c6 MAGIC=4d 54 4c 42
~~~

**Assessment:** The IPA contains a real Metal backend inside the Dolphin framework, and the symbol table exposes a Nagori-named GPU-job hook. The available evidence does not connect that hook to Sims 2, D3D9, or `bridge://h/draw`. Both executable code images are FairPlay-encrypted, so native consumer logic remains **UNVERIFIED**.


Main executable symbol-table cross-check:

~~~text
MAIN_SYMBOL_COUNT=3841 MATCH_COUNT=0
FILTER=nagori|gpu_jobs_hook|PPCAnalyst|Fifo|Dolphin|Metal::Gfx|D3D9|Direct3D|DRAW_STREAM|g3_rec|nd3d|WKURLScheme
~~~
