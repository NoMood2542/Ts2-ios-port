# Nagori 4.9.4 — PC-Port Compatibility Gate

**Target app:** Nagori 4.9.4 (user-confirmed).  
**Last updated:** 11 December 2026.  
**Current probe result:** USER-REPORTED PASS — ZIP-0 runtime probe accepted/passed in Nagori 4.9.4.

## 1. Official PC-port pathway

Nagori publicly documents PC ports for Serious Sam: The First/Second Encounter and Unreal Tournament 2004:

- [Nagori PC games catalogue](https://nagori.games/games/)
- [Serious Sam port requirements](https://nagori.games/games/serious-sam/)
- [UT2004 port requirements](https://nagori.games/games/unreal-tournament-2004/)
- [Nagori support / PC games community](https://nagori.games/support/)

The guides describe game-specific Nagori builds supplied as one file; the normal Windows installation does not run in Nagori. This confirms that Nagori has a PC-port pathway, but the public guides do not provide a complete third-party SDK or stable public host ABI.

## 2. Reference package inspected

The user supplied a Serious Sam reference package. Its detailed byte-level findings are in [NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md](NAGORI_SERIOUS_SAM_REFERENCE_AUDIT_2026-12-11.md).

The readable manifest declares format 1, origin `pc`, runtime `web`, module `index.html`, data kind `pc-folder`, data root `SeriousSamTFE`, and required marker `Levels/Intro.wld`.

The archive contains an HTML canvas launcher, Emscripten JavaScript runtime, a 4,593,867-byte WASM engine, custom WasmFS/Nagori file bridge, and AudioWorklet processor. Source inspection found hooks using `webkit.messageHandlers.xbox.postMessage`, `bridge://h/vsync`, `/disc-files/index.txt` or `nagori-files.json`, HTTP Range reads, six WasmFS JSImpl operations, gamepad/gyro/swipe input, pause and audio.

Node.js v22.16.0 structurally validated the WASM module: 385 imports (384 functions plus one shared memory) and 67 exports (66 functions plus one table). This was structural validation, not a complete game launch.

### Archive integrity caveat

The uploaded outer archive was truncated inside `SeriousSamTFE/1_00c.gro` by 35,798,824 bytes. Its central directory/end record was absent, so the complete outer archive and all game assets could not be validated. Six root runtime files passed their individual CRC checks, and four complete embedded .gro ZIPs passed their own ZIP integrity checks. The incomplete `1_00c.gro` remains unverified.

The package inspection is source-level evidence from one reference build. It does not establish that these hooks are a public third-party API or that a separate game-folder import flow is supported.

## 3. Gate N1 — minimal ZIP-0 probe

### Device result

**USER-REPORTED PASS.** The user reports that the corrected diagnostic probe passed inside Nagori 4.9.4.

The first diagnostic package was rejected by Nagori with the explicit error: “the port package is compressed. Pack it without compression (zip -0).”

The package was rebuilt using ZIP STORE mode (compression method 0) for every entry. The corrected file was:

- Filename: `nagori_4_9_4_runtime_probe_zip0.port.zip`
- Entries: 7
- ZIP compression: STORE / method 0 for all entries
- CRC verification: PASS
- Size: 10,580 bytes
- SHA-256: `900b8fb24429ee1d60e6b8f44e914627100393bba2ab146de52006f524af1b8f`

The user subsequently reported that it passed in Nagori 4.9.4. This is recorded as a user-reported device result; no screenshot, device log, or per-capability output was supplied with that report. Therefore the individual WebAssembly, SharedArrayBuffer, Worker, Atomics, WebGL2, OffscreenCanvas, AudioWorklet, file bridge, and native message-handler checks are not independently evidenced here.

### Gate N1 status

| Check | Status |
|---|---|
| Nagori rejects compressed ZIP package | CONFIRMED on device |
| ZIP-0 repackaging | PASS; all 7 entries STORE, CRC verified |
| Corrected probe result in Nagori 4.9.4 | USER-REPORTED PASS |
| Detailed individual probe capabilities | NOT independently recorded |
| Serious Sam reference package complete integrity | INCOMPLETE — source upload truncated |
| Serious Sam reference game launch on device | NOT CONFIRMED by this probe |
| Public third-party PC-port SDK / build process | UNKNOWN |
| Separate post-install game-folder import | NOT DEMONSTRATED |
| Sims 2 engine integration / gameplay | NOT BUILT / NOT DEMONSTRATED |

## 4. Next engineering gate

1. Record the probe's visible result or output details, especially whether the package was only imported or actually launched and which capability checks passed.
2. Obtain a complete, untruncated copy of the Serious Sam reference package and validate its full outer ZIP and all entries.
3. Test the reference game's actual launch on Nagori 4.9.4 and record its import classification, stored location, runtime behavior and save behavior.
4. Establish whether the observed Web/Emscripten/WasmFS hooks are available to third-party builds; obtain the official SDK/build process if necessary.
5. Build a minimal non-game port against the confirmed interfaces before integrating Sims 2.
6. Only then connect the Sims 2 Legacy-derived engine to the verified filesystem, graphics, input, audio, lifecycle and persistence contract.

## 5. Sims 2 implementation constraints

- Do not copy the Serious Sam engine; reuse only verified host-integration patterns.
- Keep original Sims 2 game data and copyrighted executables out of this public repository.
- Separate post-install game-folder import is a user requirement, but this reference package does not demonstrate it. Do not claim it works until tested on device.
- R10 remains a separate three-memory guest-memory module. The Serious Sam reference engine imports one shared memory; R10 is not a drop-in runtime.
- The full Sims 2 Legacy-derived WASM engine, host integration and gameplay in Nagori have not been demonstrated.

**Current conclusion:** Nagori 4.9.4 has accepted/passed the ZIP-0 diagnostic probe according to the user's device report. This advances package-format/runtime-probe testing. It does not yet prove the Serious Sam reference game launches, establish a public third-party port SDK, or demonstrate Sims 2 gameplay.
