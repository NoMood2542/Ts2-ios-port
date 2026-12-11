# Nagori 4.9.4 — PC-Port Compatibility Gate

**Target app:** Nagori 4.9.4 (user-confirmed; App Store version history lists 4.9.4 on 2 December 2026).  
**Project scope:** run The Sims 2 Legacy PC game in Nagori, with the user's own game data imported separately where technically supported.  
**R10 status:** standalone WASM module replayed independently; not integrated into Nagori.  
**Most important new finding:** Nagori publicly documents PC game ports. Those are Nagori-specific single-file builds, not normal Windows installations.

## 1. R10 binary and replay evidence

The user-supplied binary is archived at nagori/wasm/guest_memory_r10.wasm:
- Size: 1,244 bytes.
- SHA-256: a00f2e4b11d9a6251bd90b291ad5a6f726669f97786c770e6404bf5d886217ef.
- Imports: 0.
- Exports: 18.

It validated and instantiated under Node.js v22.16.0, and all 46 equivalent acceptance operations passed. The Wasmtime 51.0.0 report is separately archived. Artifacts:
- nagori/wasm/guest_memory_r10.wat
- nagori/wasm/guest_memory_r10.wasm
- nagori/wasm/r10_acceptance.py
- nagori/wasm/r10_acceptance.log
- nagori/wasm/r10_acceptance.json
- nagori/wasm/r10_node_replay.cjs
- nagori/wasm/r10_node_replay.log

This validates the helper module in those runtimes only. It does not establish that Nagori uses WebAssembly, can load this module, or exposes these memory exports to a game engine.

## 2. Confirmed public Nagori PC-port capability

Official pages:
- [Nagori games catalogue](https://nagori.games/games/)
- [Serious Sam for Nagori](https://nagori.games/games/serious-sam/)
- [Unreal Tournament 2004 for Nagori](https://nagori.games/games/unreal-tournament-2004/)
- [Nagori support](https://nagori.games/support/)
- [General Add Games guide](https://nagori.games/guides/how-to-add-games/)
- [App Store listing/version history](https://apps.apple.com/es/app/nagori-emulador-de-ps1-y-gba/id6790321094)

The catalogue lists two PC titles:
- Serious Sam: The First Encounter / The Second Encounter.
- Unreal Tournament 2004.

The individual PC-port guides make these points:
- Nagori can run these PC games on iPhone/iPad through game builds made specifically for Nagori.
- Serious Sam uses a build of Croteam's open-source Serious Engine rebuilt for Nagori.
- UT2004 also has a build made specifically for Nagori.
- Each PC title is supplied as a single file; the guide says not to unpack it.
- The standard Windows PC installation does not start in Nagori.
- The user must own the PC game and separately obtain the Nagori build.
- The pages advertise operation without jailbreak, sideloading or JIT.
- PC-port saves/settings are managed differently from console save states.

The Support page also links a dedicated PC games Telegram community.

**This changes the previous Gate N1 assumption:** there is already a documented Nagori PC-port pathway. We do not need to start by testing a random HTML/WASM ZIP and hoping Nagori launches a web bundle.

## 3. What the supplied reference archive establishes

The user supplied `serioussam-tfe-pc.port.zip`. The detailed byte-level report is [NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md](NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md).

The archive's readable package manifest declares:
- format 1, id `serioussam-tfe-pc`, title Serious Sam: The First Encounter;
- origin `pc`, runtime `web`, module `index.html`;
- data kind `pc-folder`, root `SeriousSamTFE`, required marker `Levels/Intro.wld`;
- 16:9 layout, gyro and pointer input, and SaveGame/Players/Controls/Scripts/Data save directories.

The package contains an HTML canvas launcher, an Emscripten JavaScript runtime, a 4,593,867-byte WebAssembly engine, a custom WasmFS/Nagori file bridge, and an AudioWorklet processor. The WASM module structurally validates in Node.js v22.16.0 and has 385 imports (384 functions plus one shared memory) and 67 exports (66 functions plus one table). Its shared memory import specifies 4,096 minimum and 16,384 maximum 64-KiB pages.

The launcher source uses `webkit.messageHandlers.xbox.postMessage` and polls `bridge://h/vsync` for gamepad plus optional gyro/swipe data. Its file bridge uses the app's `/disc-files/` interface, either `/disc-files/index.txt` or `nagori-files.json`, and six synchronous WasmFS JSImpl operations: allocFile, freeFile, read, write, getSize and setSize. Worker file reads use HTTP Range requests, 256-KiB blocks and an LRU cache. The audio processor consumes a shared-memory Int16 ring buffer.

These are source-level findings from the attached artifact. They establish a reference implementation architecture, but do not prove that arbitrary third-party packages can use these hooks or that the app exposes a public SDK.

### Archive integrity limitation

The uploaded outer file is **truncated**. It is 247,463,936 bytes; the entry `SeriousSamTFE/1_00c.gro` declares 201,152,043 bytes but only 165,353,219 bytes remain, a shortfall of 35,798,824 bytes. The outer central directory/end record is absent from this upload, so full-package validation and total entry count are unknown.

The six root runtime files listed above have ## 5. Sims 2 implementation plan after reference inspection

1. Obtain a complete, untruncated reference package and verify its outer archive structure and all entries.
2. Launch the known-good reference file on Nagori 4.9.4 and record the actual import path, launch result, data delivery, and save behavior.
3. Establish whether the observed Web/Emscripten/WasmFS bridge is available to third-party builds; request the official build process or SDK if it is not self-describing.
4. Build a minimal non-game WebAssembly test against the confirmed loader and host hooks before integrating Sims 2.
5. Generate a Sims 2 Legacy-derived Emscripten engine and connect its file, rendering, input, audio, lifecycle and persistence services to the verified Nagori contract. Do not assume the reference's hooks are public or stable until tested.
6. Reconcile R10 only after choosing the actual engine memory model. R10 is a separate three-memory design; the## 6. Current status

| Gate | Status |
|---|---|
| R10 standalone module, Wasmtime report | Reported PASS 46/46 |
| R10 standalone module, Node.js replay | PASS 46/46 |
| Nagori version | 4.9.4, user-confirmed |
| Nagori PC-port capability | CONFIRMED by official Serious Sam and UT2004 pages |
| Reference port manifest / launcher / bridge | PARTIALLY INSPECTED from uploaded archive |
| Reference WebAssembly structural validation | PASS in Node.js v22.16.0 |
| Uploaded reference archive integrity | INCOMPLETE — truncated within 1_00c.gro by 35,798,824 bytes |
| Reference launch on Nagori 4.9.4 device | NOT TESTED in this audit |
| Public third-party PC-port SDK/build process | UNKNOWN |
| Separate post-install game-folder import | NOT DEMONSTRATED by this reference |
| Nagori 4.9.4 custom Sims 2 file launch | NOT TESTED |
| pcrecomp full engine memory routing | OPEN |
| Full Sims 2 Legacy-derived engine | NOT BUILT |
| Actual Sims 2 gameplay in Nagori | NOT DEMONSTRATED |

**Immediate next gate:** obtain a complete reference package and test it on Nagori 4.9.4. Confirm the host contract and the third-party build path before creating a Sims 2 shell. Do not treat the reference's HTML/JS/WASM files as a public SDK merely because they are present in this one port.
