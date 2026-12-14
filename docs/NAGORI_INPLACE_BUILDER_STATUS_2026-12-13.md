# Nagori in-place builder — corrected status (14 Dec 2026)

## Current design

The supported candidate is a **single self-contained Nagori PC-port ZIP** containing the user's existing Sims 2 game archive entries plus the Nagori engine and launcher. The HTML file-picker approach is retired: the user's Nagori WebView did not open that picker, and no public native post-install ZIP picker API has been verified.

The iOS helper in `ios/ZipOverlayBuilder/` appends the engine to the selected game ZIP. It does not extract, decompress, recompress, rename, or copy the game payload files.

## Exact behavior of the current builder

- Parses ZIP / ZIP64 end records and the central directory (maximum central-directory allocation: 128 MiB).
- Requires more than 1,000 entries and exactly one instance of each bootstrap file:
  - `Base/TSData/Control/control0.dat`
  - `EP9/TSBin/Sims2EP9.exe`
  - `EP9/TSBin/ijl15.dll`
- Requires those three files to share the same safe root. The root is preserved exactly and written to `port.json`; it may be `The Sims 2`, another folder name, or `.` when the files are at ZIP root.
- Accepts unencrypted STORE and DEFLATE game entries, including DEFLATE entries that use data descriptors.
- Requires the inner engine package to use ZIP STORE (method 0).
- Appends engine files, the canonical launcher, updated `port.json`, and README to the original ZIP.
- Appends a new central directory and ZIP64 end records. The old central directory is superseded; original game local-file records and payload bytes stay at their original offsets and paths.
- The builder verifies the resulting ZIP, CRCs, bootstrap file paths, data root, runtime files and exact launcher content.
- A recovery journal is written before appending. On a caught build error, appended bytes are truncated to the original file size. Unexpected termination and iOS Files-provider behavior still need device testing.

The manifest lists `Base/TSData/Control/control0.dat` as its required marker because that matches the known PC-folder reference structure. The helper separately validates the executable and DLL before assembling the package.

## Storage and data preservation

This implementation is append-only against the selected ZIP; it is **not** the older same-volume temporary-file rebuild.

The selected source ZIP itself becomes the final port package. It grows by approximately the engine payload size and new ZIP metadata. It does not need another 13 GB game-data copy or a second full archive-sized staging area.

The app does not preserve an untouched duplicate of the original ZIP. The UI now warns about this before building. Keep a separate backup only when an untouched original is required. Do not move, rename, or delete the selected ZIP while the build is running.

## Launcher synchronization fix

The previous iOS app bundled a stale `NagoriIndex.html` that still:
- used the hidden canvas / frame-forwarder design instead of the current visible `#view` canvas;
- waited for the pthread worker's `loaded` message before posting its filesystem boot packet;
- omitted the current main-thread WasmFS binding-count integrity check.

That stale launcher could reintroduce the `__wasmfs_jsimpl_get_size` backend-registration race fixed in the current engine package.

**Fix committed:** `d4be756763e7433511cb2f1bdfbf9f4e4f319347`.  
`ios/ZipOverlayBuilder/NagoriIndex.html` is now byte-for-byte identical to `nagori/index.html`.

The builder CI now checks:
- exact equality between the canonical and bundled launchers;
- inline JavaScript parse validity;
- immediate worker boot posting (no wait-for-loaded race);
- the WasmFS binding-count integrity gate.

## CI corrections

The earlier builder workflow was wired only for pushes to `main` and its fixtures still expected all game paths to be rewritten under `Sims2/`. That expectation did not match the current append-only implementation.

The workflow now also runs on pull requests affecting the builder/loader and its fixtures were corrected to verify:
- a ZIP64 central directory located beyond 5 GiB;
- preservation of a named game root such as `The Sims 2`;
- a rootless archive represented by `data[0].root = "."`;
- DEFLATE members with data descriptors preserved without path rewriting;
- canonical/bundled launcher identity and pthread/WasmFS regression guards;
- Swift compilation, XcodeGen generation, unsigned iOS build and IPA packaging.

The workflow changes are on branch `browser-zip64-merger`. **Run `49191550896` completed successfully** at commit `ec4c4ac2206ccec1130e06787968edbea8cb4dcf`: launcher sync, Swift compile, ZIP64 append/rollback, rootless archive, DEFLATE/data-descriptor preservation, XcodeGen, unsigned iOS build, IPA packaging, and artifact upload all passed.

Artifact `16707714767` (`sims2-nagori-inplace-builder-unsigned-ipa`) was downloaded and inspected. The embedded IPA is 118,383 bytes; the IPA ZIP passes `testzip()`, contains `Payload/Sims2NagoriInPlaceBuilder.app`, and reports bundle identifier `com.nomood2542.sims2nagori.inplacebuilder`, minimum iOS 16.0. SHA-256: `e9a677a5c06276326900a8816b7cebb7d2f70ebe327c4a4b2b5629e4ad7e68ee`.

## Status matrix

| Gate | Status |
|---|---|
| ZIP64 append-only implementation | Implemented in current branch |
| Original game payload decompression/recompression | Not performed by builder |
| STORE / DEFLATE game entry handling | **PASS** — fixtures for STORE, DEFLATE, and data descriptors |
| Root detection and rootless manifest handling | **PASS** — named root and `.` root fixtures |
| Native builder launcher synchronized with canonical loader | PASS — exact file equality verified in repository |
| Old pthread wait-for-loaded logic in bundled launcher | **PASS** — no delayed boot; immediate boot guard passed |
| WasmFS main-thread binding integrity guard in bundled launcher | **PASS** — check present and CI guard passed |
| Swift/Xcode builder build on current branch | **PASS** — run `49191550896` |
| Actual 13 GB archive processed by current code | Not verified |
| iOS 12 storage-provider append behavior | Not verified |
| Nagori PC-port import of the assembled full game ZIP | Not verified |
| Sims 2 engine launch and gameplay | Not verified |

## Next proof required

1. A successful PR CI run for the builder workflow on the current branch.
2. Build/download the updated unsigned iOS helper IPA.
3. On the iPhone, run the in-place append against the existing game ZIP. Do not rename or move it during the operation.
4. Confirm the resulting ZIP contains the real game bootstrap files and imports into Nagori.
5. Capture the first runtime log. Expected filesystem evidence includes equal main-thread created/bound counts, worker ready count equal to the expected binding count, and no `__wasmfs_jsimpl_get_size` assertion.

A successful ZIP-format test is not a game-launch result. Do not describe the port as playable until Nagori imports the assembled package and the Sims 2 engine reaches the game.
