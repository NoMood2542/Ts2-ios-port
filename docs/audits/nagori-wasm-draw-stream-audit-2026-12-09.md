# Nagori Mac port: WASM and D3D9 host-bridge audit

Audit date: 2026-12-09  
Inspected directory: `E:\\สำเนาของ sims2-mac.port.short-20-en`  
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
- **VERIFIED:** Static WASM disassembly recorded in the prior inspection identifies HEAD/METH/CALL record construction on the output path. The records' complete semantics, D3D9 method mapping, and native consumer behavior remain **UNVERIFIED**.
- **Implication:** This package does not provide evidence of a portable, standalone iOS renderer. A faithful iOS path needs the native stream consumer or a separately implemented renderer, and the custom-scheme/threaded-memory path still needs an actual WKWebView/iOS device test.

## Files, sizes, and SHA-256

All paths below are from the inspected E: drive tree. Hashes are lowercase hexadecimal SHA-256.

| Status | Full path | Bytes | SHA-256 |
|---|---|---:|---|
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\port.json` | 1,035 | `edc382d015d792556c73f9fbbb79a5cadfb56bc0812e83b14561d6fbb4519849` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\index.html` | 200,272 | `dd28b1d2608a42eae029a48c2045b59c803a329115384429ae965086b7a4f637` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.js` | 86,046 | `f62bd17a1686e30279203e20340c64068161c9d3280575798558f003902bd2f7` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.wasm.gz` | 22,753,645 | `adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\shrek2-glue.js` | 73,858 | `49803fd83ba217163e565f32b71ba45694725887887cd53a6b9db6cde96834e7` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\nopfs-page.js` | 39,601 | `32b619d29fb7903adca9507cb1b29288e75a602ae3aa16c43e6073cf054ad80b` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\ufront-audio.js` | 7,013 | `8be6d788e15010762885ee420dc2ee6ce3d480c74e0c7dc22049fa054066e5b7` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\Sims2\index.txt` | 86,823 | `85041dcabbc51a729a8d5fdb07d179c2f64be096f4db56777e2b8c62207b6bd8` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\Sims2\The Sims 2.app\Contents\MacOS\The Sims 2` | 30,028,172 | `567b3be52bff57f873b16b9ef47619ceb3631a9628f4c920e597731e6266c814` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\Sims2\The Sims 2.app\Contents\Resources\FishSwimVertexShaderMaterial.bin` | 792 | `5eceb094895b8954eeb56eaf264ecff8b81f28ca780b7d3a7bb23ebf837ae4f1` |
| VERIFIED | `E:\\สำเนาของ sims2-mac.port.short-20-en\Sims2\The Sims 2.app\Contents\Resources\gatherfragments.bin` | 266,048 | `8514b1963f2ba3872a91a4fcd0ec1a4ef9409f7e36771b69391bedcdee025c6a` |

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
1035|edc382d015d792556c73f9fbbb79a5cadfb56bc0812e83b14561d6fbb4519849|E:\\สำเนาของ sims2-mac.port.short-20-en\port.json
200272|dd28b1d2608a42eae029a48c2045b59c803a329115384429ae965086b7a4f637|E:\\สำเนาของ sims2-mac.port.short-20-en\index.html
86046|f62bd17a1686e30279203e20340c64068161c9d3280575798558f003902bd2f7|E:\\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.js
73858|49803fd83ba217163e565f32b71ba45694725887887cd53a6b9db6cde96834e7|E:\\สำเนาของ sims2-mac.port.short-20-en\shrek2-glue.js
39601|32b619d29fb7903adca9507cb1b29288e75a602ae3aa16c43e6073cf054ad80b|E:\\สำเนาของ sims2-mac.port.short-20-en\nopfs-page.js
7013|8be6d788e15010762885ee420dc2ee6ce3d480c74e0c7dc22049fa054066e5b7|E:\\สำเนาของ sims2-mac.port.short-20-en\ufront-audio.js
22753645|adfff6b44009ed1dff918defc0201c8315c74edaa92c0ce3608712a70ced0746|E:\\สำเนาของ sims2-mac.port.short-20-en\sims2_recomp.wasm.gz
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
- **UNVERIFIED:** Record field semantics, full METH state layout, CALL method meanings, resource lifetime rules, shader mapping, pixel/readback format, and the native consumer's behavior.
- The CALL helper uses descriptor lookups at `34693456 + 119*arg0 + arg1` and `34688208 + 476*arg0 + 4*arg1`, and dispatches using signature characters. This is evidence of a type/method descriptor table, not proof of D3D9 enum or method mapping. One observed call passes literal `(type=0, method=17)`; assigning it a D3D9 name would be speculation.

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
$root = 'E:\\สำเนาของ sims2-mac.port.short-20-en'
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
