# Nagori 4.9.4 — Runtime Compatibility Gate

**Target app version:** Nagori 4.9.4 (user-confirmed)  
**Public App Store version record:** 4.9.4 dated 2 December 2026; release note shown as bug fixes.  
**Status:** R10 WASM module independently replays in Node.js; Nagori host integration remains **UNVERIFIED**.

## 1. R10 binary now archived

The user-supplied binary is stored at:

- nagori/wasm/guest_memory_r10.wasm
- Size: 1,244 bytes
- SHA-256: a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef

This exactly matches r10_acceptance.json and the original Wasmtime acceptance transcript.

The archived binary has:
- Valid WebAssembly magic/version header.
- No imports.
- 18 exports, including three memories: memory, meta and regions.

## 2. Independent runtime replay

The binary was validated and instantiated using Node.js v22.16.0's built-in WebAssembly runtime. All 46 equivalent R10 acceptance operations passed:

- WebAssembly.Module: PASS
- WebAssembly.Instance with empty imports: PASS
- Export enumeration: 18 exports
- Tests: 46 PASS / 0 FAIL
- Verdict: R10_NODE_REPLAY_PASS

Artifacts:
- nagori/wasm/r10_node_replay.cjs
- nagori/wasm/r10_node_replay.log

This is an independent Node.js replay. It is **not** a second Wasmtime 51.0.0 run and is **not** evidence that Nagori 4.9.4 can load or execute the module.

## 3. What Nagori publicly documents

Official sources checked:
- App Store listing: https://apps.apple.com/es/app/nagori-emulador-de-ps1-y-gba/id6790321094
- Add Games guide: https://nagori.games/guides/how-to-add-games/

The App Store version history lists 4.9.4 on 2 December 2026 with a bug-fixes-only note. The public guide identifies Nagori's supported systems as PlayStation, Game Boy Advance and GameCube; it lists their game formats as PS1 .chd, .cue/.bin, .pbp, .iso and .img; GBA .gba; and GameCube .rvz, .iso, .gcm, .ciso and .gcz. ZIP/RAR archives are accepted as containers for those game files.

The guide says imports are made through Files or the app's Add Games flow, and Nagori copies imported games into its own storage under On My iPhone/NGR/Games (with saves in its own storage). It also says unknown files can be offered through an “Add Anyway” path, but the documentation does not say that an arbitrary unknown file is executed as a custom engine.

The public guide and App Store metadata specify iOS 17.6 or later.

**No public document located in this review describes a general-purpose PC-port loader, arbitrary HTML/JavaScript package loader, WASM engine loader, Emscripten runtime contract, custom renderer bridge, or third-party engine-manifest schema.** This is an evidence gap, not proof that no private or undocumented mechanism exists.

## 4. Consequence for the current builder

The experimental tools/nagori_zip_builder.py validates a WebAssembly/Emscripten engine and requires a Nagori host contract with status "verified", a contract ID/version and supporting evidence. It must not be given a fabricated verified status.

The builder's current archive behavior and Nagori's published game-import behavior must be reconciled before packaging:
- The builder currently packages game folders and custom engine files into one ZIP.
- Nagori's published ZIP/RAR importer is documented as unpacking supported console game files and filtering out other files.
- The documentation does not establish that index.html, JavaScript glue, .wasm binaries or engine-manifest.json survive import or are launched by Nagori.

Do not treat “Add Anyway” as proof of executable support. Do not build a full Legacy engine package against an assumed host API.

## 5. Required on-device Gate N1 probe

Before full game-engine integration, test the exact Nagori 4.9.4 build on the target iPhone with a harmless non-game probe:

1. Confirm Nagori's version/build in the app's About/settings screen.
2. Import a small test archive containing a benign HTML entry, a tiny JS file and a harmless WASM module, alongside a manifest/readme.
3. Record whether Nagori rejects it, offers “Add Anyway”, imports it as a library item, filters out the non-console files, or launches a custom runtime.
4. Inspect the resulting On My iPhone/NGR/Games contents through Files and record which files survived.
5. If the app exposes a port launch mode, capture its exact expected file layout, manifest keys, launch entry point, JavaScript/WASM APIs, rendering surface, input, audio, filesystem and save-state interfaces.
6. Only after that evidence exists should nagori_host.status be changed to verified.

The probe must not contain Sims 2 game data or copyrighted game binaries.

## 6. Current status

| Gate | Status |
|---|---|
| R10 source / JSON / text acceptance log | Archived |
| R10 WASM binary | Archived; hash matches supplied metadata |
| R10 Node.js 22.16.0 replay | PASS, 46/46 |
| Original Wasmtime 51.0.0 result | Reported 46/46; original transcript/JSON archived |
| Nagori target version | 4.9.4, user-confirmed |
| Nagori 4.9.4 arbitrary WASM loader | Unverified |
| Nagori host contract | NOT VERIFIED |
| PC-folder import and runtime access for Sims 2 | Unverified |
| Full Legacy-derived WASM engine | Not built |
| Actual Sims 2 gameplay in Nagori | Not demonstrated |

**Next action:** perform Gate N1 on Nagori 4.9.4 and document the actual import/launch behavior. The WASM module itself is no longer the current obstacle; the missing piece is a verified way for Nagori to host and launch the Legacy-derived engine.
