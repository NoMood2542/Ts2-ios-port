# Nagori Mac port: WASM and D3D9 host-bridge audit

Audit date: 2026-12-09  
Inspected directory: `E:\สำเนาของ sims2-mac.port.short-20-en`  
Method: read-only inspection in place. The gzip payload was decompressed in memory for hashing and WebAssembly compile-only metadata; no files were written or changed, and no package binaries were uploaded here.

Status labels:
- **VERIFIED** — directly observed in the extracted directory or computed from its bytes.
- **NOT FOUND** — absent from the inspected directory under the stated search.
- **UNVERIFIED** — not established by this inspection or requires target-device/runtime evidence.

## Findings at a glance

- **VERIFIED:** The package is configured for Nagori's native app renderer: `NAGORI_D3D=1`, `NAGORI_D3D_APP=1`, `NAGORI_WASM_GZ=1`, and `draw: app`.
- **VERIFIED:** The extracted tree contains `sims2_recomp.wasm.gz` (22,753,645 bytes). Its in-memory decompression is a valid WebAssembly module of 115,107,797 bytes.
- **VERIFIED:** The standalone `sims2_recomp.wasm` is **not present at the inspected path on this re-check**. Its decompressed content hash matches the hash recorded for the user-extracted copy in an earlier inspection; see provenance note below.
- **VERIFIED:** The page forwards WASM-produced `nagoriDraw` and `nagoriRead` messages to `bridge://h/draw`. Rendering is handed off to the native Nagori app through that custom URL scheme.
- **NOT FOUND:** No D3D9 renderer source, native `bridge://h/draw` handler source, or DRAW_STREAM specification was present in the extracted tree. The page comments reference `Vendor/xbox/macho/d3d/nd3d_dev.c`, but that source file is absent here.
- **VERIFIED:** Static WASM disassembly recorded in the prior inspection identifies HEAD/METH/CALL record construction on the output path. The records' complete wire layout and native consumer behavior remain **UNVERIFIED**; follow-up static work recovers the interface tags and D3D9 method-slot mapping.
- **Implication:** This package does not provide evidence of a portable, standalone iOS renderer. A faithful iOS path needs the native stream consumer or a separately implemented renderer, and the custom-scheme/threaded-memory path still needs an actual WKWebView/iOS device test.

## Files, sizes, and SHA-256

All paths below are from the inspected E: drive tree. Hashes are lowercase hexadecimal SHA-256.

| Status | Full path | Bytes | SHA-256 |
|---|---|---:|---|
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\port.json` | 1,035 | `edc382d015d792556c73f9fbbb79a5cadfb56bc0812e83b14561d6fbb4519849` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\index.html` | 200,272 | `dd28b1d2608a42eae029a48c2045b59c803a329115384429ae965086b7a4f637` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.js` | 86,046 | `f62bd17a1686e30279203e20340c64068161c9d3280575798558f003902bd2f7` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.wasm.gz` | 22,753,645 | `adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\shrek2-glue.js` | 73,858 | `49803fd83ba217163e565f32b71ba45694725887887cd53a6b9db6cde96834e7` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\nopfs-page.js` | 39,601 | `32b619d29fb7903adca9507cb1b29288e75a602ae3aa16c43e6073cf054ad80b` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\ufront-audio.js` | 7,013 | `8be6d788e15010762885ee420dc2ee6ce3d480c74e0c7dc22049fa054066e5b7` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\Sims2\index.txt` | 86,823 | `85041dcabbc51a729a8d5fdb07d179c2f64be096f4db56777e2b8c62207b6bd8` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\Sims2\The Sims 2.app\Contents\MacOS\The Sims 2` | 30,028,172 | `567b3be52bff57f873b16b9ef47619ceb3631a9628f4c920e597731e6266c814` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\Sims2\The Sims 2.app\Contents\Resources\FishSwimVertexShaderMaterial.bin` | 792 | `5eceb094895b8954eeb56eaf264ecff8b81f28ca780b7d3a7bb23ebf837ae4f1` |
| VERIFIED | `E:\สำเนาของ sims2-mac.port.short-20-en\Sims2\The Sims 2.app\Contents\Resources\gatherfragments.bin` | 266,048 | `8514b1963f2ba3872a91a4fcd0ec1a4ef9409f7e36771b69391bedcdee025c6a` |

**Standalone WASM provenance:** An earlier direct-file inspection of the user-extracted `sims2_recomp.wasm` recorded 115,107,797 bytes and SHA-256 `4db803654e86d0864abac38dfff775482249c40285891eb629c51e2a48eb58c2`. On the current re-check, that file does not exist at the path above. Decompressing the present `.wasm.gz` in memory produced exactly 115,107,797 bytes and the same SHA-256, so the payload identity is verified from the gzip; a standalone file is **NOT FOUND** at the inspected path now.

## Extracted-tree and source search

- **VERIFIED:** Directory exists; recursive inventory reported 1,299 files.
- **VERIFIED:** Seven top-level files: the six text/runtime files listed above plus `sims2_recomp.wasm.gz`. A `Sims2` directory contains the Mac app bundle and game runtime data.
- **NOT FOUND:** `sims2_recomp.wasm` at the inspected root path on the current re-check.
- **NOT FOUND:** Files with source/library extensions `.c, .h, .cc, .cpp, .m, .mm, .metal, .swift, .rs, .dll, .dylib, .framework, .a` (candidate count: 0).
- **NOT FOUND:** Filenames matching `DRAW_STREAM`, `D3D9`, `renderer`, `bridge`, or `nd3d_dev` (candidate count: 0).
- **NOT FOUND:** `DRAW_STREAM.md`, `docs/ports/DRAW_STREAM.md`, `tools/sims2/g3/rec/FORMAT.md`, and `Vendor/xbox/macho/d3d/nd3d_dev.c` in this extracted tree.
- **VERIFIED:** The Mac app executable is present as an extensionless 30,028,172-byte binary. It was hashed, not disassembled in this audit. The adjacent shader-named binary resources were hashed, not decoded.
- This public report deliberately contains no game binaries, shader payloads, save data, or package contents—only paths, sizes, hashes, excerpts, and analysis.

## Raw command output excerpts

PowerShell inventory and candidate scan:

~~~text
ROOT_EXISTS=True
FILE_COUNT=1299
RAW_WASM_EXISTS=False
FILE_EXTENSIONS_CANDIDATE_COUNT=0
RENDERER_NAME_CANDIDATE_COUNT=0
~~~

PowerShell size/hash output for top-level runtime files:

~~~text
1035|edc382d015d792556c73f9fbbb79a5cadfb56bc0812e83b14561d6fbb4519849|E:\สำเนาของ sims2-mac.port.short-20-en\port.json
200272|dd28b1d2608a42eae029a48c2045b59c803a329115384429ae965086b7a4f637|E:\สำเนาของ sims2-mac.port.short-20-en\index.html
86046|f62bd17a1686e30279203e20340c64068161c9d3280575798558f003902bd2f7|E:\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.js
73858|49803fd83ba217163e565f32b71ba45694725887887cd53a6b9db6cde96834e7|E:\สำเนาของ sims2-mac.port.short-20-en\shrek2-glue.js
39601|32b619d29fb7903adca9507cb1b29288e75a602ae3aa16c43e6073cf054ad80b|E:\สำเนาของ sims2-mac.port.short-20-en\nopfs-page.js
7013|8be6d788e15010762885ee420dc2ee6ce3d480c74e0c7dc22049fa054066e5b7|E:\สำเนาของ sims2-mac.port.short-20-en\ufront-audio.js
22753645|adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746|E:\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.wasm.gz
~~~

Raw Node compile-only and gzip verification output:

~~~text
GZIP_BYTES 22753645 SHA256 adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746
IN_MEMORY_DECOMPRESSED_BYTES 115107797 SHA256 4db803654e86d0864abac38dfff775482249c40285891eb629c51e2a48eb58c2
RAW_WASM_PATH_EXISTS false
DIRECT_WASM_COMPILE_ONLY valid=true imports=81 exports=80
IMPORTS total=81 functions=80 memories=1 modules={"env":76,"wasi_snapshot_preview1":5}
~~~

The `|path` rows above are captured PowerShell output; backslashes are path separators, not escaped characters. The full package listing was not committed because it mostly enumerates game assets and user-data-like files, not renderer evidence.

## Verified source excerpts

### Package configuration — port.json

~~~json
  "NAGORI_D3D": "1",
  "NAGORI_D3D_APP": "1",
  "NAGORI_WIDE": "1",
  "NAGORI_LANG": "en",
  "NAGORI_WASM_GZ": "1"
...
 "draw": "app",
 "minAppVersion": "4.9.2"
~~~

Observed at `port.json:28-33,56-57`.

### App detection and no-WebGL decision — index.html

~~~js
const inApp = (() => { try { return !!webkit.messageHandlers.xbox; } catch (e) { return false; } })();
const appDraw = inApp && env.NAGORI_D3D === '1' && env.NAGORI_D3D_APP === '1';
...
const noGL = env.NAGORI_D3D === '1' && (appDraw || env.NAGORI_D3D_GL === '0') && env.NAGORI_D3D_GL !== '1' && !(+env.NAGORI_D3D_ASK > 0);
~~~

Observed at `index.html:330-342`. During startup, `index.html:2169` sets `ENV.NAGORI_D3D_APP = appDraw ? '1' : '0'`. The WASM imports below contain no WebGL/OpenGL/D3D draw API; the only GL/canvas-related imports are the Emscripten canvas-size getters/setters. Thus a plain-browser graphics path is **NOT VERIFIED** and the configured app path explicitly depends on the native host.

### Page-to-host bridge — index.html

~~~js
function bridge(url, init, ms, as, lose) {
  ...
  const p = lose ? new Promise(() => {}) : fetch(url, ac ? Object.assign({signal: ac.signal}, init) : init)
    .then(r => as === 'text' ? r.text() : r.arrayBuffer());
  ...
}
function postDraw(body, addr) {
  ...
  bridge('bridge://h/draw', {method: 'POST', body}, ms, 'buf', standLose('draw')).then(() => {
    ...
    drawAck(addr, drawBroken ? 2 : 0);
  }, e => {
    ...
    drawAck(addr, 2);
  });
}
~~~

Observed at `index.html:378-392,421-436`. Worker messages are routed at `index.html:1977-1978`:

~~~js
if (d.nagoriDraw) { postDraw(d.nagoriDraw, d.ack); appShown(); return; }
if (d.nagoriRead) { postRead(d); return; }
~~~

Readback response bytes are copied into the shared WASM buffer before the waiting game thread is notified (`index.html:443-453`):

~~~js
if (bytes) new Uint8Array(buf, d.dst, d.len).set(bytes);
Atomics.store(i32, d.word >> 2, v);
Atomics.notify(i32, d.word >> 2);
~~~

**Important distinction:** `index.html:262-264` contains a separate `noticeFrame(kind)` path used for a page/app notice. That synthetic notice payload is not the game-produced DRAW_STREAM. The real stream path is the worker's `nagoriDraw` ArrayBuffer forwarded by `postDraw`.

### WASM-to-worker buffer copy — sims2_recomp.js

This generated runtime file is minified onto one line (86,046 bytes). The exact relevant ASM_CONSTS snippets are:

~~~js
34668080:($0,$1,$2,$3,$4,$5,$6)=>{var b=HEAPU8.slice($0,$0+$1);postMessage({nagoriRead:b.buffer,word:$2,seqWord:$3,seq:$4,dst:$5,len:$6},[b.buffer])}
34668220:($0,$1,$2)=>{var b=HEAPU8.slice($0,$0+$1);postMessage({nagoriDraw:b.buffer,ack:$2},[b.buffer])}
~~~

The draw path copies one contiguous byte range from the WASM heap and transfers that ArrayBuffer to the worker's parent. It is not shown as a JavaScript loop over the exported `g3_rec_block` API.

### Shared memory and worker pool — sims2_recomp.js

Exact minified source excerpts:

~~~js
var INITIAL_MEMORY=Module["INITIAL_MEMORY"]||1073741824;
wasmMemory=new WebAssembly.Memory({initial:INITIAL_MEMORY/65536,maximum:INITIAL_MEMORY/65536,shared:true})
...
initMainThread(){var pthreadPoolSize=8;while(pthreadPoolSize--){PThread.allocateUnusedWorker()}
~~~

**VERIFIED:** The runtime requests 1,073,741,824 bytes (1 GiB) of fixed-size shared WASM memory: 16,384 WebAssembly pages of 65,536 bytes, with equal initial and maximum sizes. It preallocates eight workers in the pthread pool. These are shared threads over one memory, not eight separate 1 GiB memories. Successful compilation does not prove this allocation or threading will succeed in the target iOS WKWebView.

## WASM module metadata

Method: Node.js `WebAssembly.compile` on bytes gunzipped in memory. This did not instantiate or execute the module.

### Imports — 81 total (80 functions and 1 memory)

Counts: `env: 76`; `wasi_snapshot_preview1: 5`.

~~~text
env.emscripten_get_now:function
env.emscripten_asm_const_int:function
env.invoke_v:function
env.invoke_vi:function
env.invoke_ii:function
env.invoke_iii:function
env.emscripten_resize_heap:function
env.invoke_vii:function
env.exit:function
env.invoke_iiii:function
env.__assert_fail:function
env.emscripten_set_canvas_element_size:function
env.nopfs_js_mounted:function
env.nopfs_js_say:function
env.nopfs_js_settled:function
env.__cxa_throw:function
env.nopfs_js_op:function
env.nopfs_js_journal:function
env.nopfs_js_unshadow:function
env.nopfs_js_shadow:function
env.nopfs_js_move:function
env.nopfs_js_free:function
env.emscripten_date_now:function
env._wasmfs_thread_utils_heartbeat:function
env.emscripten_exit_with_live_runtime:function
env.nopfs_js_lookup:function
env.nopfs_js_io:function
env.nopfs_js_create:function
env.nopfs_js_drop:function
env.nopfs_js_move_dir:function
env.nopfs_js_rebind:function
env.nopfs_js_remove:function
env.nopfs_js_entries:function
env.nopfs_js_init:function
env.nopfs_js_stand:function
env.emscripten_get_canvas_element_size:function
env._emscripten_thread_set_strongref:function
env.emscripten_runtime_keepalive_check:function
wasi_snapshot_preview1.environ_sizes_get:function
wasi_snapshot_preview1.environ_get:function
env._tzset_js:function
wasi_snapshot_preview1.proc_exit:function
env._abort_js:function
wasi_snapshot_preview1.clock_time_get:function
env._emscripten_init_main_thread_js:function
env._emscripten_thread_mailbox_await:function
env._timegm_js:function
env._mktime_js:function
env._localtime_js:function
env._gmtime_js:function
env._emscripten_receive_on_main_thread_js:function
env.emscripten_check_blocking_allowed:function
env.__pthread_create_js:function
env._emscripten_thread_cleanup:function
env.emscripten_unwind_to_js_event_loop:function
env._emscripten_runtime_keepalive_clear:function
env.__call_sighandler:function
env.emscripten_num_logical_cores:function
env.emscripten_get_heap_max:function
env._emscripten_notify_mailbox_postmessage:function
env._emscripten_throw_longjmp:function
env._emscripten_lookup_name:function
env._wasmfs_stdin_get_char:function
env.emscripten_out:function
env.emscripten_err:function
wasi_snapshot_preview1.random_get:function
env._wasmfs_get_preloaded_file_size:function
env._wasmfs_copy_preloaded_file_data:function
env._wasmfs_get_num_preloaded_files:function
env._wasmfs_get_num_preloaded_dirs:function
env._wasmfs_get_preloaded_parent_path:function
env._wasmfs_get_preloaded_child_path:function
env._wasmfs_get_preloaded_path_name:function
env._wasmfs_get_preloaded_file_mode:function
env._wasmfs_jsimpl_alloc_file:function
env._wasmfs_jsimpl_get_size:function
env._wasmfs_jsimpl_read:function
env._wasmfs_jsimpl_write:function
env._wasmfs_jsimpl_set_size:function
env._wasmfs_jsimpl_free_file:function
env.memory:memory
~~~

### Exports — 80 total

~~~text
__wasm_call_ctors:function
malloc:function
free:function
__indirect_function_table:table
g3_rec:function
g3_rec_state:function
g3_rec_size:function
g3_rec_nblocks:function
g3_rec_block:function
g3_rec_block_len:function
g3_rec_free:function
pthread_self:function
emscripten_builtin_memalign:function
macho_audio_ring:function
macho_dbg_esp:function
macho_dbg_arg:function
macho_dbg_wstr:function
close:function
macho_web_pad_block:function
macho_web_key_ring:function
__main_argc_argv:function
nopfs_mount:function
nopfs_record_entry:function
emscripten_proxy_finish:function
_emscripten_tls_init:function
_emscripten_proxy_main:function
_emscripten_set_offscreencanvas_size_on_thread:function
_emscripten_thread_init:function
__set_thread_state:function
_emscripten_thread_crashed:function
htons:function
emscripten_proxy_execute_queue:function
_emscripten_run_js_on_main_thread_done:function
_emscripten_run_js_on_main_thread:function
_emscripten_thread_free_data:function
_emscripten_thread_exit:function
_emscripten_check_mailbox:function
setThrew:function
emscripten_stack_set_limits:function
_emscripten_stack_restore:function
_emscripten_stack_alloc:function
emscripten_stack_get_current:function
_wasmfs_read_file:function
_wasmfs_write_file:function
_wasmfs_mkdir:function
_wasmfs_rmdir:function
_wasmfs_open:function
_wasmfs_mknod:function
_wasmfs_unlink:function
_wasmfs_chdir:function
_wasmfs_symlink:function
_wasmfs_readlink:function
_wasmfs_write:function
_wasmfs_pwrite:function
_wasmfs_chmod:function
_wasmfs_fchmod:function
_wasmfs_lchmod:function
_wasmfs_llseek:function
_wasmfs_rename:function
_wasmfs_read:function
_wasmfs_pread:function
_wasmfs_truncate:function
_wasmfs_ftruncate:function
_wasmfs_close:function
_wasmfs_mmap:function
_wasmfs_msync:function
_wasmfs_munmap:function
_wasmfs_utime:function
_wasmfs_stat:function
_wasmfs_lstat:function
_wasmfs_mount:function
_wasmfs_identify:function
_wasmfs_readdir_start:function
_wasmfs_readdir_get:function
_wasmfs_readdir_finish:function
_wasmfs_get_cwd:function
wasmfs_create_jsimpl_backend:function
wasmfs_create_memory_backend:function
wasmfs_create_file:function
wasmfs_unmount:function
~~~

**VERIFIED:** Import names contain no `gl*`, OpenGL/WebGL draw, or D3D draw functions. Canvas-related imports are only `emscripten_set_canvas_element_size` and `emscripten_get_canvas_element_size`. Exports include `g3_rec*` record APIs and ordinary Emscripten/WASMFS runtime APIs.

## DRAW_STREAM/WASM disassembly findings

These are static findings from the earlier inspection of the compressed module, recorded here with their limits. They are not a full protocol specification and must not be used to guess D3D9 method names.

- **VERIFIED (static disassembly):** Start function index #82; 57 passive data segments; 112 memory.init/fill sites used to initialize/copy them.
- **VERIFIED (static disassembly):** Function #2413 has a three-i32-to-void signature and emits HEAD/METH records. Function #2412 is the put helper; #2398 is a five-i32 chunk helper; #2410 is a six-i32 call-record helper.
- **VERIFIED (static disassembly):** Function #2149 calls #2410 twice and #2413 once, then sends output through ASM_CONSTS address 34668220, which the JS glue maps to `nagoriDraw`.
- **VERIFIED (bytes assembled from the WASM initialization and record-writing code):** HEAD tag bytes `48 45 41 44` (“HEAD”), followed by little-endian length 28 (`1c 00 00 00`). METH tag bytes are `4d 45 54 48` (“METH”), with observed length 1,776 and payload address `0x02131480`.
- **VERIFIED (record builder bytes):** CALL tag bytes `43 41 4c 4c` (“CALL”). The chunk helper writes an eight-byte tag+length header and pads payload to a four-byte boundary; padding is excluded from the encoded payload length.
- **VERIFIED (derived reconstruction, not a stored-file hash):** Reconstructed METH payload SHA-256 `f54b2d43c88244e84ca36c4b3c58fe81e859d88353942a35aa17886fe087cb69`; 1,412 explicitly assigned bytes and 364 zero bytes in the 1,776-byte payload.
- **UNVERIFIED:** Record field semantics, full METH state layout, CALL argument encoding, resource lifetime rules, shader mapping, pixel/readback format, and the native consumer's behavior.
- The CALL helper uses descriptor lookups at `34693456 + 119*arg0 + arg1` and `34688208 + 476*arg0 + 4*arg1`, then dispatches using signature characters. Follow-up name-section and wrapper analysis maps `(type=0, method=17)` to `IDirect3DDevice9::Present`; the argument encoding and full descriptor meanings remain **UNVERIFIED**.

The JavaScript exports `g3_rec`, `g3_rec_state`, `g3_rec_size`, `g3_rec_nblocks`, `g3_rec_block`, and `g3_rec_block_len`, but the observed draw marshal copies a contiguous WASM heap range. The presence of those exports alone does not establish the native stream structure.

## iOS/WKWebView compatibility notes

- The package page uses `fetch('bridge://h/draw', {method:'POST', body: ...})`. The native scheme handler implementation is absent from this package. Whether this exact request/response flow works in the intended WKWebView configuration remains **UNVERIFIED**.
- Do not treat a generic statement that WKURLSchemeHandler drops POST bodies as established: [WebKit bug 191362](https://bugs.webkit.org/show_bug.cgi?id=191362) is marked fixed. Confirm the app's actual handler and binary response behavior on target iOS; see Apple's [WKURLSchemeHandler documentation](https://developer.apple.com/documentation/webkit/wkurlschemehandler?changes=latest_mi_2).
- SharedArrayBuffer/WASM threading availability depends on the web context's cross-origin isolation policy. Safari's [15.2 feature notes](https://webkit.org/blog/12140/new-webkit-features-in-safari-15-2/) document COOP/COEP support, but this does not establish that the custom-scheme app setup supplies the required policy or that a 1 GiB shared memory succeeds on an iPhone.
- The extracted Mac executable is not an iOS executable and was not demonstrated to contain a reusable source-level D3D9-to-Metal implementation.
- A prior advisor response is secondary analysis, not implementation evidence. The report's claims above are anchored to the inspected files, hashes, compile metadata, and static disassembly notes.

## Reproduction record

Read-only commands used on the Windows host included:

~~~powershell
$root = 'E:\สำเนาของ sims2-mac.port.short-20-en'
Get-ChildItem -LiteralPath $root -File -Recurse
Get-FileHash -LiteralPath <relevant-path> -Algorithm SHA256
~~~

The WASM metadata run used Node.js: read the gzip bytes, `zlib.gunzipSync`, calculate SHA-256 for compressed and decompressed buffers, then `WebAssembly.compile` and `WebAssembly.Module.imports/exports`. The decompressed bytes were never written to disk.

## References in the extracted package

- `port.json:28-33,56-57` — app draw and gzip environment flags.
- `index.html:323-342` — documented host handoff, app detection and noGL mode.
- `index.html:378-392,421-436` — custom-scheme fetch and draw acknowledgement.
- `index.html:443-465` — readback response and timeout handling.
- `index.html:1974-1979,2166-2170` — worker routing and app-only flag.
- `sims2_recomp.js` — minified runtime; memory setup near byte offset 3,323; worker pool near 9,425; ASM_CONSTS near 73,564.
- `sims2_recomp.wasm.gz` — compressed module analyzed in memory.


## Follow-up static REA: D3D9 method dispatch

### WASM name-section and wrapper evidence

This was a read-only parse of the existing `sims2_recomp.wasm.gz`. The gzip was expanded in memory, compiled for metadata, and parsed as bytes; the module was **not instantiated or executed**.

- **VERIFIED:** Decompressed module: 115,107,797 bytes, SHA-256 `4db803654e86d0864abac38dfff775482249c40285891eb629c51e2a48eb58c2`. Compressed gzip: 22,753,645 bytes, SHA-256 `adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746`.
- **VERIFIED:** Node.js WebAssembly metadata: 81 imports (80 functions plus imported memory), 80 exports, and 93,700 defined code bodies. The imported memory is `env.memory`; the JavaScript runtime creates a fixed shared memory of 16,384 pages (1 GiB) and configures an eight-worker pthread pool (see the earlier runtime settings above).
- **VERIFIED:** The WASM `name` custom section names `nd3d_direct` as function #2127, `gcall` as #2129, and `method` as #2149.
- **VERIFIED:** The name section contains 119 `m_DEV_0..118` wrappers, 17 `m_D3D_0..16` wrappers, and 10 `m_SWAP_0..9` wrappers.
- **VERIFIED:** Their bodies pass type/slot integer pairs to function #2149. Representative raw function-body bytes (including the zero-local-count prefix) are:

~~~text
m_DEV_0   #2148: 00 41 00 41 00 10 e5 10 0b
m_DEV_118 #2267: 00 41 00 41 76 10 e5 10 0b
m_D3D_0   #2268: 00 41 01 41 00 10 e5 10 0b
m_D3D_16  #2284: 00 41 01 41 10 10 e5 10 0b
m_SWAP_0  #2418: 00 41 0a 41 00 10 e5 10 0b
m_SWAP_9  #2427: 00 41 0a 41 09 10 e5 10 0b
~~~

The immediate values decode to type 0 for `DEV`, type 1 for `D3D`, type 10 for `SWAP`; the second constant is the slot number; `10 e5 10` is a direct call to function #2149. The WASM data strings contain 119 distinct `DEV.*` labels, 17 `D3D.*` labels, and 10 `SWAP.*` labels. Those labels include such calls as `DEV.DrawPrimitive`, `DEV.DrawIndexedPrimitive`, `DEV.SetRenderTarget`, `DEV.Present`, `D3D.CreateDevice`, and `SWAP.Present`.

- **VERIFIED:** This establishes a D3D9-shaped interface/method dispatcher in the WASM and its three type tags and slot ranges.
- **HIGH-CONFIDENCE INFERENCE:** Type 0 is `IDirect3DDevice9`, type 1 is `IDirect3D9`, and type 10 is `IDirect3DSwapChain9`. The wrapper prefixes, embedded method-label prefixes, and exact slot counts align with Microsoft's interface documentation for [IDirect3DDevice9](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nn-d3d9-idirect3ddevice9), [IDirect3D9](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nn-d3d9-idirect3d9), and [IDirect3DSwapChain9](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nn-d3d9-idirect3dswapchain9).
- **UNVERIFIED:** The complete descriptor-table contents, signature-character meanings, pointer/resource lifetime rules, and exact serialized CALL fields. Follow-up work reconstructs the D3D9 slots and many per-method signature strings, but not the native bridge's byte-level argument decoding.
- **VERIFIED / UNVERIFIED boundary:** The WASM contains the strings `NAGORI_D3D_STREAM` and the short log text “the app's stream starts at the next Present.” A direct text scan of `port.json`, `index.html`, `sims2_recomp.js`, and `shrek2-glue.js` found no `NAGORI_D3D_STREAM` setting. Its runtime value and exact effect therefore remain **UNVERIFIED**.

Raw Node.js metadata output from the in-memory gzip pass:

~~~text
GZ_BYTES=22753645
GZ_SHA256=adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746
WASM_BYTES=115107797
WASM_SHA256=4db803654e86d0864abac38dfff775482249c40285891eb629c51e2a48eb58c2
IMPORT_COUNT=81
EXPORT_COUNT=80
~~~

### Public upstream renderer source comparison

The following source was fetched from public repository `phys-winner/pc_decomp_ts2` at pinned commit `3bebe11e1067af564a3e43e3b943a6a8ed82413b`. SHA-256 values below were computed from the raw GitHub file bytes in memory; Git blob IDs are also recorded separately.

| Source path at pinned commit | Bytes | SHA-256 | Git blob ID |
|---|---:|---|---|
| `android/host/d3d9_device.c` | 66,669 | `6515fae3f43e87ff51d8c0e525f38b89f99a3d6085c407d00dda2acbf1decb74` | `c8ead5ec2e53b4f5cdbd8d66594bc02ba59ff2ac` |
| `android/host/d3d9_gl.c` | 108,319 | `5908987624fd333300072fc8debb47c492d929475f468214fec19f60b0e13003` | `76818a68613e8ff36bf3bde18d016796f744b438` |
| `android/host/d3d9_shader.c` | 82,988 | `70d284238851ab56199b0aa8aba704661a5a1bf9b3d79e564badc3f110f07817` | `8948bfae512d96888793f7db264b16de63780fce` |
| `android/host/d3d9_internal.h` | 24,646 | `199d4e2864fcde134024cee88c7ecefa89b2f46c380dd1e1e953d9a92d468ebd` | `db54cf59e85fa8d68ba50d4b2b2a1360f9d626dc` |
| `android/render/s2r_draw.c` | 19,917 | `43a00591cd99d3c6a520147887c693d820a01512a75b08269f6b3db05d36e421` | `0cecb7ccf2c5baa673edd59aff8ab327aefb271f` |
| `android/render/s2r_shaderlib.c` | 20,589 | `121e9b33348ff8a4de3bc2770039027c41ba6187236329ede30dfabbc75f8db8` | `fb73fff04548272926ca11e9e7f29bc7aba2fcc5` |

Source excerpts and what they establish:

- [`d3d9_internal.h:1-7`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_internal.h#L1-L7): “Direct3D 9 on OpenGL ES 3.2”; render targets are GL textures with a Y-orientation rule, and only final presentation flips to the window.
- [`d3d9_shader.c:1-11`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_shader.c#L1-L11): the source translates D3D9 shader bytecode through MojoShader into GLSL ES 3.00 and patches D3D-specific behavior such as half-pixel offset and alpha testing.
- [`d3d9_device.c:466-475`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_device.c#L466-L475): presentation is queued through the renderer thread and selects between `s2r_present` and `d3d_gl_present`.
- [`d3d9_gl.c:1122-1126`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_gl.c#L1122-L1126) and [`d3d9_gl.c:2061-2065`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_gl.c#L2061-L2065): the GLES backend has separate draw and present paths.
- [`s2r_draw.c:1-9`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/render/s2r_draw.c#L1-L9) and [`s2r_draw.c:361-389`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43b943a6a8ed82413b/android/render/s2r_draw.c#L361-L389): the native render thread resolves device state into an `s2r_draw` packet; POSITIONT handling and D3D9 shader state are resolved before a backend draw.
- [`s2r_shaderlib.c:1-10`](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43b943a6a8ed82413b/android/render/s2r_shaderlib.c#L1-L10): game/fixed-function shader records are packed in a separate checked library, not compiled into the runtime library.

These are useful implementation references for D3D9 state, resources, shaders, draw calls, and present behavior. They are **Android GLES/EGL source**, not the iOS Nagori `bridge://h/draw` consumer and not a D3D9-to-Metal implementation.

- **NOT FOUND (scoped):** The extracted package has no native bridge/renderer source or DRAW_STREAM specification. Searches in the pinned public repository's indexed default-branch source returned zero hits for `DRAW_STREAM`, `nd3d_dev.c`, `g3_rec`, and `NAGORI_D3D`; this is limited to that repository/search index and does not establish absence from private code or other repositories.
- **UNVERIFIED:** Whether Nagori's encrypted executable has an additional iOS D3D9 stream consumer. Its IPA main executable remains marked FairPlay encrypted (`cryptid=1`), so the visible Dolphin Metal symbols do not answer that question.

### Reproduction commands and raw outputs

The binary was read from the existing E: drive location. These commands only read the package and keep decompressed data in memory:

~~~powershell
node -e 'const fs=require("fs"),zlib=require("zlib"),c=require("crypto"),p=String.raw`E:\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.wasm.gz`; const gz=fs.readFileSync(p), b=zlib.gunzipSync(gz), m=new WebAssembly.Module(b); console.log("GZ_BYTES="+gz.length); console.log("GZ_SHA256="+c.createHash("sha256").update(gz).digest("hex")); console.log("WASM_BYTES="+b.length); console.log("WASM_SHA256="+c.createHash("sha256").update(b).digest("hex")); console.log("IMPORT_COUNT="+WebAssembly.Module.imports(m).length); console.log("EXPORT_COUNT="+WebAssembly.Module.exports(m).length);'
~~~

Representative static name/body parse output:

~~~text
NAME_FUNC=2127    nd3d_direct
NAME_FUNC=2129    gcall
NAME_FUNC=2149    method
m_DEV_0   #2148: 00 41 00 41 00 10 e5 10 0b
m_D3D_0   #2268: 00 41 01 41 00 10 e5 10 0b
m_SWAP_0  #2418: 00 41 0a 41 00 10 e5 10 0b
IMPORTED_FUNCTIONS=80 CODE_FUNCTIONS=93700
~~~



### Extended interface-type and render-method crosswalk

A follow-up parsed all named method wrappers in the WASM `name` section. Each wrapper body pushes a type code and a slot number, then calls `method` (#2149). The first wrapper in each family gives these direct type assignments:

| Type code | WASM wrapper family | Slots | D3D9 interface crosswalk |
|---:|---|---:|---|
| 0 | `m_DEV_0..118` | 119 | `IDirect3DDevice9` |
| 1 | `m_D3D_0..16` | 17 | `IDirect3D9` |
| 2 | `m_VB_0..13` | 14 | `IDirect3DVertexBuffer9` |
| 3 | `m_IB_0..13` | 14 | `IDirect3DIndexBuffer9` |
| 4 | `m_TEX_0..21` | 22 | `IDirect3DTexture9` |
| 5 | `m_CUBE_0..21` | 22 | `IDirect3DCubeTexture9` |
| 6 | `m_SURF_0..16` | 17 | `IDirect3DSurface9` |
| 7 | `m_DECL_0..4` | 5 | `IDirect3DVertexDeclaration9` |
| 8 | `m_VS_0..4` | 5 | `IDirect3DVertexShader9` |
| 9 | `m_PS_0..4` | 5 | `IDirect3DPixelShader9` |
| 10 | `m_SWAP_0..9` | 10 | `IDirect3DSwapChain9` |

**VERIFIED:** The wrapper family names, type constants, slot constants, and counts are directly encoded in the WASM. The same module contains matching `DEV.*`, `D3D.*`, `VB.*`, `IB.*`, `TEX.*`, `CUBE.*`, `SURF.*`, `DECL.*`, `VS.*`, `PS.*`, and `SWAP.*` method-name strings with the same counts.

**VERIFIED by ABI cross-check:** Slot numbers use the standard COM vtable order. For the device interface, the public [D3D9 header mirror](https://chromium.googlesource.com/chromiumos/third_party/mesa/+/refs/heads/factory-samus-6658.B/include/D3D9/d3d9.h#L163-L245) shows `IDirect3DDevice9` inheriting IUnknown and then declares `Present` after the first 14 device methods. This makes slot 17 `IDirect3DDevice9::Present`. The same order maps important draw-state calls as follows:

| Type / slot | D3D9 method |
|---|---|
| 0 / 17 | `IDirect3DDevice9::Present` |
| 0 / 23 | `CreateTexture` |
| 0 / 26–29 | `CreateVertexBuffer`, `CreateIndexBuffer`, `CreateRenderTarget`, `CreateDepthStencilSurface` |
| 0 / 37–43 | `SetRenderTarget`, `GetRenderTarget`, `SetDepthStencilSurface`, `GetDepthStencilSurface`, `BeginScene`, `EndScene`, `Clear` |
| 0 / 47 | `SetViewport` |
| 0 / 57 | `SetRenderState` |
| 0 / 65, 69 | `SetTexture`, `SetSamplerState` |
| 0 / 81–82 | `DrawPrimitive`, `DrawIndexedPrimitive` |
| 0 / 91–94 | `CreateVertexShader`, `SetVertexShader`, `GetVertexShader`, `SetVertexShaderConstantF` |
| 0 / 100, 104 | `SetStreamSource`, `SetIndices` |
| 0 / 106–109 | `CreatePixelShader`, `SetPixelShader`, `GetPixelShader`, `SetPixelShaderConstantF` |

This resolves the previous uncertainty around the observed `(type=0, method=17)` call: it is the device's `Present` slot. It does **not** show that every method wrapper is invoked in gameplay, and it does **not** recover the serialized argument field layout.

Raw wrapper bodies used for the cross-check:

~~~text
m_DEV_0   #2148: 00 41 00 41 00 10 e5 10 0b
m_D3D_0   #2268: 00 41 01 41 00 10 e5 10 0b
m_VB_0    #2285: 00 41 02 41 00 10 e5 10 0b
m_IB_0    #2299: 00 41 03 41 00 10 e5 10 0b
m_TEX_0   #2313: 00 41 04 41 00 10 e5 10 0b
m_CUBE_0  #2335: 00 41 05 41 00 10 e5 10 0b
m_SURF_0  #2357: 00 41 06 41 00 10 e5 10 0b
m_DECL_0  #2374: 00 41 07 41 00 10 e5 10 0b
m_VS_0    #2379: 00 41 08 41 00 10 e5 10 0b
m_PS_0    #2384: 00 41 09 41 00 10 e5 10 0b
m_SWAP_0  #2418: 00 41 0a 41 00 10 e5 10 0b
~~~

The instruction bytes decode as: `00` zero local groups; `41 <type>` signed `i32.const` type; `41 <slot>` signed `i32.const` slot; `10 e5 10` direct `call 2149`; `0b` end. Type-family identification is therefore verified from the WASM, while interface method names are crosschecked against the public D3D9 ABI header.


## Follow-up static REA: CALL method argument descriptors (2026-12-10)

### Descriptor-table reconstruction

I reconstructed the relevant static memory in memory only. Function #82 `__wasm_init_memory` initializes the 57 passive data segments with 112 `memory.init`/`memory.fill` operations; function #2128 `init` writes the method-count and signature-pointer tables; function #2149 `method` and function #2410 `call_record` read them. The WASM was never instantiated or executed.

- **VERIFIED:** The byte table begins at linear-memory address `34693456` and uses `119 * type + slot`; the signature-pointer table begins at `34688208` and uses `476 * type + 4 * slot`.
- **VERIFIED:** The byte table is used as the number of argument descriptors for a method. For normal methods it matches the NUL-terminated signature string length. Function #2149 reads the byte, then the signature pointer; its type-10 branch deliberately skips the signature-pointer lookup.
- **VERIFIED:** The pointer table resolves into NUL-terminated strings in the initialized static data. Examples for type 0 (`IDirect3DDevice9`) are below. Method names use the standard vtable slot mapping documented above.

| Type / slot | D3D9 method | Count byte | Signature pointer | Raw signature |
|---|---|---:|---:|---|
| 0 / 17 | `Present` | 0 | 33,759,738 | `rrxx` |
| 0 / 23 | `CreateTexture` | 8 | 33,760,062 | `uuuuuuPx` |
| 0 / 26 | `CreateVertexBuffer` | 6 | 33,760,064 | `uuuuPx` |
| 0 / 27 | `CreateIndexBuffer` | 6 | 33,760,064 | `uuuuPx` |
| 0 / 37 | `SetRenderTarget` | 2 | 33,780,572 | `uo` |
| 0 / 43 | `Clear` | 6 | 33,763,022 | `uRuufu` |
| 0 / 47 | `SetViewport` | 1 | 33,762,886 | `v` |
| 0 / 57 | `SetRenderState` | 2 | 33,762,914 | `uu` |
| 0 / 65 | `SetTexture` | 2 | 33,780,572 | `uo` |
| 0 / 69 | `SetSamplerState` | 3 | 33,762,908 | `uuu` |
| 0 / 81 | `DrawPrimitive` | 3 | 33,762,908 | `uuu` |
| 0 / 82 | `DrawIndexedPrimitive` | 6 | 33,762,905 | `uiuuuu` |
| 0 / 83 | `DrawPrimitiveUP` | 4 | 33,763,033 | `uuDu` |
| 0 / 84 | `DrawIndexedPrimitiveUP` | 8 | 33,763,038 | `uuuuNuDu` |
| 0 / 86 | `CreateVertexDeclaration` | 2 | 33,813,579 | `eP` |
| 0 / 91 | `CreateVertexShader` | 2 | 33,813,569 | `kP` |
| 0 / 94 | `SetVertexShaderConstantF` | 3 | 33,763,047 | `uCu` |
| 0 / 100 | `SetStreamSource` | 4 | 33,762,912 | `uouu` |
| 0 / 104 | `SetIndices` | 1 | 33,780,965 | `o` |
| 0 / 106 | `CreatePixelShader` | 2 | 33,813,569 | `kP` |
| 0 / 109 | `SetPixelShaderConstantF` | 3 | 33,763,047 | `uCu` |

- **VERIFIED:** `Present` has a zero count byte despite a stored `rrxx` string. The table therefore records special cases as well as ordinary argument sequences; the present call's role as a frame boundary is independently reflected in the embedded WASM logs and the page's app-draw bridge.
- **VERIFIED:** Type 10 (`SWAP`) has wrappers `m_SWAP_0..9`, but the initializer does not populate corresponding method-count/signature entries. Function #2149 explicitly bypasses the signature-pointer lookup when type=10. This is a distinct/special path; the actual native behavior for swap-chain methods is **UNVERIFIED**.
- **UNVERIFIED:** Meanings of the individual signature characters (`u`, `o`, `r`, `x`, `P`, `C`, `D`, `N`, etc.), how out parameters and guest pointers are copied, and how the iOS native consumer translates the signature to CALL payload bytes. The strings are recovered exactly; assigning a character type without decoding its helper path would be speculation.

Raw values above came from static reconstruction of the passive data and stores in `init`. No data was written back to the package. This narrows the next reverse-engineering target to the character-dispatch path in `call_record` and the missing type-10 consumer behavior.


## Follow-up static REA: signature dispatch and Mac renderer binary (2026-12-10)

### Static decoding of `call_record` function #2410

- **VERIFIED:** Function #2410 is named `call_record` in the WASM name section. Its code body is 1,216 bytes; its function type is six `i32` parameters and no results, with five additional `i32` locals. The module was parsed as bytes only; it was not instantiated or executed.
- **VERIFIED:** The function loads the signature pointer from `34688208 + 476 * type + 4 * slot` and the argument count from `34693456 + 119 * type + slot`, matching the tables described in the previous follow-up.
- **VERIFIED:** For each argument index, the function reads one byte from the signature string, subtracts ASCII `'B'` (66), and dispatches through a 55-entry `br_table`. Raw body-relative disassembly excerpt:

~~~text
12  local.get 0
14  i32.const 476
17  i32.mul
18  local.get 1
20  i32.const 2
22  i32.shl
23  i32.add
24  i32.const 34688208
29  i32.add
30  i32.load
...
65  i32.const 34706394
70  local.get 0
72  i32.const 119
75  i32.mul
76  local.get 1
78  i32.add
79  i32.const 34693456
84  i32.add
85  i32.load8_u
...
320 local.get 0
322 local.get 10
324 i32.add
325 i32.load8_u
328 i32.const 66
331 i32.sub
332 br_table n=55 labels=[11,10,15,16,16,16,16,10,16,16,5,4,14,16,0,16,9,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,16,12,17,8,16,17,16,13,16,2,16,0,6,16,6,16,7,17,3,16,1]
~~~

- **VERIFIED:** The switch paths compute different payload sizes before copying argument bytes. Specific body-relative evidence:
  - Signature `r` selects a path that sets the payload size to 16 bytes (offsets 442–446).
  - `v` sets the payload size to 24 bytes (offsets 419–424).
  - `R` multiplies the first argument count by 16 (offsets 463–471).
  - `C` multiplies the following argument count by 16 (offsets 476–484).
  - `e` walks records eight bytes at a time and checks a 16-bit field for `0x00ff` (offsets 514–616).
  - `D` and `N` select separate dynamic-size paths. Their complete formulas and pointer-copy rules are not fully decoded here.
  - `u`, `i`, and `f` reach the common/default route. `o` and `P` reach the same switch target; `x` reaches a different path that assigns zero. These observations do not by themselves establish the native meanings of the pointer/resource codes.
- **VERIFIED:** The final argument-copy path uses WASM `memory.copy` into the staging area at address `34706480 + current_offset`, rounds the next offset up to a four-byte boundary, and calls helper #2398 to emit the resulting chunk.
- **VERIFIED / INFERENCE boundary:** Comparing the raw descriptors with standard D3D9 prototypes gives a strong positional cross-check:
  - `Clear = uRuufu`: `R` occupies the `D3DRECT*` argument; `Count` precedes it. The implementation's count-times-16 calculation matches an array of 16-byte rectangles. [Microsoft Clear reference](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nf-d3d9-idirect3ddevice9-clear).
  - `SetViewport = v`: the implementation copies 24 bytes, matching the six 32-bit fields in `D3DVIEWPORT9`. [Microsoft D3DVIEWPORT9 reference](https://learn.microsoft.com/en-us/windows/win32/direct3d9/d3dviewport9).
  - `SetVertexShaderConstantF = uCu`: `C)'s length is count × 16, matching `Vector4fCount` four-float vectors. [Microsoft SetVertexShaderConstantF reference](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nf-d3d9-idirect3ddevice9-setvertexshaderconstantf).
  - `DrawPrimitiveUP = uuDu` places `D` at the user vertex-data pointer; `DrawIndexedPrimitiveUP = uuuuNuDu` places `N` at the index-data pointer and `D` at the vertex-data pointer. [Microsoft DrawPrimitiveUP reference](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nf-d3d9-idirect3ddevice9-drawprimitiveup), [Microsoft DrawIndexedPrimitiveUP reference](https://learn.microsoft.com/en-us/windows/desktop/api/d3d9/nf-d3d9-idirect3ddevice9-drawindexedprimitiveup).
  - `CreateVertexDeclaration = eP` pairs `e) with the vertex-element array; `CreateVertexShader = kP` pairs `k) with the shader token pointer. [Microsoft CreateVertexDeclaration reference](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nf-d3d9-idirect3ddevice9-createvertexdeclaration), [Microsoft CreateVertexShader reference](https://learn.microsoft.com/en-us/windows/win32/api/d3d9/nf-d3d9-idirect3ddevice9-createvertexshader).
- **HIGH-CONFIDENCE INFERENCE:** The descriptor letters identify ABI-shaped argument categories and variable data pointers. The shape and sizes line up with D3D9 method prototypes. This does **not** define the iOS native consumer's exact CALL wire fields, handle translation, object lifetime, or byte order.

### Static inspection of the bundled Mac game executable

The package includes a Mac game executable with a D3D9 compatibility layer. This is useful renderer evidence for the game side, but it is a 32-bit Intel Mac executable and does not establish the Nagori iOS bridge.

- **VERIFIED:** Full path: `E:\\สำเนาของ sims2-mac.port.short-20-en\\Sims2\\The Sims 2.app\\Contents\\MacOS\\The Sims 2`
- **VERIFIED:** 30,028,172 bytes; SHA-256 `567b3be52bff57f873b16b9ef47619ceb3631a9628f4c920e597731e6266c814`.
- **VERIFIED:** Mach-O header reports magic `0xfeedface`, CPU type 7 (x86), subtype 3, file type 2 (`MH_EXECUTE`), 26 load commands, and a symbol table with 21,431 entries.
- **VERIFIED:** Static ASCII strings include `IDirect3DDevice9`, `IDirect3D_Mac`, `IDirect3DDevice_Mac`, `IDirect3DSwapChain_Mac`, `OpenGL.framework`, and `/System/Library/Frameworks/OpenGL.framework/Versions/A/OpenGL`. The symbol table has 137 undefined imports in the AGL/OpenGL families, including `_aglChoosePixelFormat`, `_aglCreateContext`, `_aglSwapBuffers`, `_glDrawElements`, `_glReadPixels`, `_glTexImage2D`, and `_glProgramStringARB`. Embedded diagnostic strings mention AGL renderer and video-memory queries.
- **VERIFIED:** One retained C++ symbol embeds the build/source path `AspyrBuild_depot_ASL_Branches_ASL_Sims2_Win_DX9_IDirect3DFragmentLinker_Mac.cpp`. This records a source path in symbol metadata; the source file itself is **NOT FOUND** in the package.
- **VERIFIED (scoped binary string scan):** Exact matches in this executable: `IDirect3D9` 3, `IDirect3DDevice9` 3, `IDirect3D_Mac` 11, `OpenGL.framework` 2, `_aglChoosePixelFormat` 1, `_aglCreateContext` 1, `_aglSwapBuffers` 1. The scan found zero ASCII strings for `DRAW_STREAM`, `g3_rec`, `nd3d`, `nagori`, `bridge://h/draw`, `WKWebView`, or `Metal`. The symbol-table import scan found 137 undefined AGL/OpenGL symbols, including fixed-function calls `_glBegin`/`_glEnd`, draw calls `_glDrawArrays`/`_glDrawElements`, texture calls `_glBindTexture`/`_glTexImage2D`, shader-program calls `_glProgramStringARB`, and readback `_glReadPixels`.
- **VERIFIED:** The executable's strings and imports establish a legacy D3D9-to-AGL/OpenGL Mac backend. **NOT FOUND:** evidence in this executable of the Nagori stream protocol, the `bridge://h/draw` handler, or a Metal renderer. This is a string/symbol-table scan, not a full disassembly; absence from that scan is not proof that no semantically equivalent code exists.
- **UNVERIFIED:** Whether any Mac backend logic can be reused or adapted to the iOS app. Its existence does not identify the native iOS bridge consumer or convert the Mac OpenGL backend into Metal.

Raw Node.js header and symbol-table output:

~~~text
BYTES=30028172
SHA256=567b3be52bff57f873b16b9ef47619ceb3631a9628f4c920e597731e6266c814
MAGIC=0xfeedface CPUTYPE=7 CPUSUBTYPE=3 FILETYPE=2 NCMDS=26 SIZEOFCMDS=3892 FLAGS=0x1a085
LC_SYMTAB={"symoff":27423960,"nsyms":21431,"stroff":27761112,"strsize":2267060}
...
IDirect3D9 count=3 first_offsets=0x16c967a,0x1c5f16f,0x1c5f6ac
IDirect3DDevice9 count=3 first_offsets=0x16c9462,0x1c5f1be,0x1c612b7
IDirect3D_Mac count=11 first_offsets=0x8b0a14,0x8b0a5c,0x8b0a6b,0x8b0a9c,0x8b0aab,0x8b0adc,0x8b0aeb,0x8b0b1c
OpenGL.framework count=2 first_offsets=0xcbb,0x8b03c8
_aglChoosePixelFormat count=1 first_offsets=0x1ca205f
_aglCreateContext count=1 first_offsets=0x1ca2075
_aglSwapBuffers count=1 first_offsets=0x1ca2188
DRAW_STREAM count=0
g3_rec count=0
nd3d count=0
nagori count=0
bridge://h/draw count=0
WKWebView count=0
Metal count=0
~~~

Command-line availability check: Node.js was available; `wabt`, `@webassemblyjs/wasm-parser`, `wasm-disassembler`, `binaryen`, `llvm-objdump`, `objdump`, `otool`, `nm`, `strings`, `dumpbin`, and Python `capstone` were not found in the environment. No tools were installed, no binary was executed, no package file was changed, and no binary was uploaded.


Raw symbol-table import scan:

~~~text
GL_AGL_SYMBOLS=137 UNDEFINED_IMPORTS=137
IMPORT _aglChoosePixelFormat
IMPORT _aglCreateContext
IMPORT _aglSwapBuffers
IMPORT _glBegin
IMPORT _glEnd
IMPORT _glBindBufferARB
IMPORT _glBindTexture
IMPORT _glDrawArrays
IMPORT _glDrawElements
IMPORT _glProgramStringARB
IMPORT _glReadPixels
IMPORT _glTexImage2D
IMPORT _glViewport
~~~


## Follow-up static REA: D/N payload length paths (2026-12-10)

### Reconfirming the raw descriptors

The raw signature is present in passive data, not inferred from a method label:

- **VERIFIED:** Data segment 1 is passive, 145,215 bytes. In `__wasm_init_memory` function #82, body offset 59 runs `memory.init` for data segment 1; the three preceding constants are destination `33,757,584`, source offset `0`, and length `145,215`.
- **VERIFIED:** Segment 1 payload offset 5,454 contains `75 75 75 75 4e 75 44 75 00` = `uuuuNuDu\\0`. The destination plus offset is `33,763,038`, exactly the signature pointer previously recovered for device slot 84.
- **VERIFIED:** In function #2410, the signature byte at `signature_pointer + argument_index` is reduced by ASCII `'B'` and used as the `br_table` index. Thus `D` (68) selects table entry 2 / branch depth 15; `N` (78) selects entry 12 / depth 14.

### What the two dispatch paths actually do

- **VERIFIED — `D` path, body offsets 789–888:** It initializes the working length from the 32-bit value at argument-vector offset 12; uses the value at offset 0 in a six-case primitive-type branch; the branch applies the point/line/triangle vertex-or-index count adjustments; then it reads the value at offset 20, compares it with 102, and shifts by 2 when equal or by 1 otherwise. Interpreted as D3D9 values, that is:
  `primitive_count × indices_per_primitive × (D3DFMT_INDEX32 ? 4 : 2)`.
- **VERIFIED — `N` path, body offsets 666–788:** It scans 32-bit words at the pointer supplied for the current argument, looking for `0x0000ffff`; its loop advances through the data in 4-byte steps and caps the scan near 64 KiB. The path is also reached by the `k` descriptor after a null check.
- **VERIFIED:** The method dispatcher passes an argument vector at `local3 + 1296` and a parallel per-argument context vector at `local3 + 1248` to #2410. This confirms the serializer has an extra reference/context layer; it does not show a swap of the `D` and `N` positions.

### Apparent D3D9 descriptor/handler mismatch

The static evidence does not line up cleanly with the public method prototypes, so I am recording this as an unresolved mismatch rather than assigning meanings to `D` and `N` as fact.

- Slot 84's raw signature is `uuuuNuDu`. Under the standard `IDirect3DDevice9::DrawIndexedPrimitiveUP` prototype, argument 4 is `pIndexData` and argument 6 is `pVertexStreamZeroData`. The signature places `N` at argument 4 and `D` at argument 6.
- The `D` handler computes a primitive-count/index-format byte length, which matches the index-data size formula, while the `N` handler scans for a 32-bit `0xffff` terminator. D3D9's ordinary indexed-UP input is an index array whose size is determined by primitive type/count and index format; the vertex data uses `NumVertices × VertexStreamZeroStride`. [Microsoft DrawIndexedPrimitiveUP reference](https://learn.microsoft.com/en-us/windows/desktop/api/d3d9/nf-d3d9-idirect3ddevice9-drawindexedprimitiveup).
- Slot 83's `DrawPrimitiveUP` signature is `uuDu`, with `D` at the vertex-data argument, but it selects the same `D` handler. The handler reads vector offsets 0, 12 and 20; offset 20 is beyond the four formal arguments for `DrawPrimitiveUP`.
- This is **VERIFIED** as a signature-to-control-flow discrepancy. Whether the vector/context layer presents a nonstandard argument layout, the descriptors are mislabeled, or these paths are defective remains **UNVERIFIED**. No conclusion is made that the iOS renderer is broken.
- **Cross-check:** The pinned public Android D3D9 implementation reads `DrawPrimitiveUP(primitive,count,data,stride)` and `DrawIndexedPrimitiveUP(primitive,min_index,vertices,count,indices,index_format,data,stride)`; it calculates vertex counts from primitive topology and passes index data separately from vertex data. See [d3d9_device.c at the pinned upstream commit, lines 1187–1218](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_device.c#L1187-L1218). This is a comparison implementation, not evidence about Nagori's native consumer.

Raw static disassembly fragments:

~~~text
#2410, descriptor switch:
320 local.get 0
322 local.get 10
324 i32.add
325 i32.load8_u
328 i32.const 66
331 i32.sub
332 br_table n=55 ...

#2410, D path:
789 local.get 4
791 i32.load offset=12
794 local.set 6
808 local.get 4
810 i32.load offset=0
813 i32.const 1
815 i32.sub
816 br_table n=6 labels=[5,0,1,2,3,3,4]
...
871 local.get 6
873 i32.const 2
875 i32.const 1
877 local.get 4
879 i32.load offset=20
882 i32.const 102
885 i32.eq
886 select
887 i32.shl
888 local.set 6

#2410, N path:
666 block
668 loop
670 local.get 1
672 local.get 6
674 i32.add
675 i32.load
678 i32.const 65535
682 i32.eq
...
755 local.get 6
757 i32.const 16
759 i32.add
...
~~~

The specific D/N signatures and branches narrow the next static target to the argument/reference layer built by `method` (#2149) and the meaning of the parallel per-argument context vector. Exact native CALL decoding remains **UNVERIFIED**.


## Follow-up static REA: method argument-vector order (2026-12-10)

Function #2149 (`method`) confirms how the generic call frame reaches #2410:

- **VERIFIED:** It reads the method argument-count byte, then copies that many 32-bit argument slots from the gcall frame into `local3 + 1296` in ascending index order. The unrolled four-slot copy at body offsets 192–313 uses source addresses `local4 + 0, +4, +8, +12` and destination `local3 + 1296 + 0, +4, +8, +12`; its remainder loop copies subsequent slots in order.
- **VERIFIED:** Before calling #2410, the method passes type, slot, a call-frame value, the current context offset, the copied argument vector at `local3 + 1296`, and the parallel context vector at `local3 + 1248`. The serializer then pairs each signature byte with the argument at the same index.
- **VERIFIED:** The named `m_DEV_84) stub has no parameters and directly calls `method(0,84)`; method arguments are supplied through that generic call frame. This does not itself reorder the argument vector.
- **HIGH-CONFIDENCE INFERENCE:** Given the positional copy and signature loop, the D/N discrepancy is unlikely to be explained by a simple argument-order reversal in `method`. The extra context vector may affect pointer handling, but its effect on these two data-pointer branches remains **UNVERIFIED**.
- The remaining question is whether these particular D/N handlers are mislabeled/defective or use a data representation not captured by the current static trace. The pinned Android D3D9 implementation and Microsoft API prototypes both distinguish vertex data from index data in the standard positions: [upstream DrawPrimitiveUP / DrawIndexedPrimitiveUP implementations](https://github.com/phys-winner/pc_decomp_ts2/blob/3bebe11e1067af564a3e43e3b943a6a8ed82413b/android/host/d3d9_device.c#L1187-L1218), [Microsoft DrawIndexedPrimitiveUP reference](https://learn.microsoft.com/en-us/windows/desktop/api/d3d9/nf-d3d9-idirect3ddevice9-drawindexedprimitiveup).

Raw body fragments:

~~~text
#2149 method: copy argument slots in ascending order
192 loop
194 local.get 2
196 i32.const 2
198 i32.shl
199 local.tee 5
201 local.get 3
203 i32.const 1296
206 i32.add
207 i32.add
208 local.get 4
210 local.get 5
212 i32.add
213 i32.load
216 i32.store
...
244 local.get 5
246 i32.const 8
248 i32.or
...
269 local.get 5
271 i32.const 12
273 i32.or
...
301 local.get 7
303 i32.const 4
305 i32.add
306 local.tee 7
...
319 end

#2149 method: pass the argument and context vectors to call_record
12257 local.get 0
12259 local.get 1
12261 local.get 16
12263 local.get 9
12265 local.get 3
12267 i32.const 1296
12270 i32.add
12271 local.get 3
12273 i32.const 1248
12276 i32.add
12277 call 2410
~~~
