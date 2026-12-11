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

## 3. What remains unknown

The public guides do not disclose:
- the PC-port single-file extension, magic/header, container structure or executable payload format;
- whether it is a native/AOT executable, interpreted bytecode, WebAssembly, or another format;
- whether the per-game engine is embedded, supplied as a standard runtime component, or loaded through a private interface;
- the metadata/catalog fields that determine a PC game's identity, launch path, artwork and controls;
- the exact API for graphics, input, audio, filesystem, controller, save directories and lifecycle;
- whether third-party developers can build custom PC ports for Nagori or whether builds are produced only by the app developer.

The general Add Games guide describes console formats and an “Add Anyway” option for unknown files. That is not a specification of the PC-port file format and must not be treated as proof any arbitrary binary can execute.

## 4. Correct next gate: inspect a known-good Nagori PC-port file

The next engineering step is to obtain a known-good, legally distributed Nagori PC-port single-file artifact (Serious Sam or UT2004 is sufficient) and inspect it. A previously shared Google Drive sample may be suitable, but the link is not directly retrievable in this working session; it needs to be attached as a file for binary inspection.

Analysis checklist:
1. Record exact filename, extension, byte length and SHA-256.
2. Inspect magic bytes, strings, section boundaries, compression and embedded archives.
3. Determine whether the artifact is a wrapper/container or a loadable engine image, without executing it on a desktop.
4. Compare the same file before/after Nagori import and record its stored name/path in On My iPhone/NGR/Games.
5. Test that the known-good artifact launches in Nagori 4.9.4, and record library classification and launch behavior.
6. If its internal format is not self-describing, use the official PC games community/developer support route to request a build SDK, file format or third-party port process.

No reverse engineering should rely on pretending the experimental engine-manifest.json is Nagori's official schema.

## 5. Sims 2 implementation plan after format discovery

Once a known-good PC-port artifact and creation method are understood:
1. Build a minimal non-game “hello engine” using the same confirmed loader/interface.
2. Verify frame rendering, touch/controller input, audio, pause/resume, file access and persistence on Nagori 4.9.4.
3. Integrate the Legacy Sims 2 engine against that host API. Do not assume direct Win32 APIs, SDL, Emscripten or browser DOM are supported until the host proves it.
4. Route the R10 memory work into the actual pcrecomp/lifted-code memory-access paths; first add missing widths/bulk/string/SIMD/x87 operations and eliminate unchecked raw accesses.
5. Keep Sims 2 game data user-imported if the confirmed host format supports that separation; do not bundle copyrighted game binaries into the public repository.
6. Only then produce and test a single Nagori-compatible Sims 2 port artifact and verify actual gameplay.

## 6. Current status

| Gate | Status |
|---|---|
| R10 standalone module, Wasmtime report | Reported PASS 46/46 |
| R10 standalone module, Node.js replay | PASS 46/46 |
| Nagori version | 4.9.4, user-confirmed |
| Nagori PC-port capability | CONFIRMED by official Serious Sam and UT2004 pages |
| Nagori PC-port artifact format | UNKNOWN |
| Third-party PC-port build/SDK process | UNKNOWN |
| Nagori 4.9.4 custom Sims 2 file launch | NOT TESTED |
| pcrecomp full engine memory routing | OPEN |
| Full Sims 2 Legacy-derived engine | NOT BUILT |
| Actual Sims 2 gameplay in Nagori | NOT DEMONSTRATED |

**Immediate next action:** inspect the known-good Nagori PC-port file, not build another speculative ZIP. The first technical blocker is now the undocumented Nagori PC-port artifact and host contract; the R10 helper is supporting work, not the port itself.
