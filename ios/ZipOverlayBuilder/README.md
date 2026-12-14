# Sims 2 Nagori in-place package builder

This iOS helper appends the Nagori engine and its launcher to the user's existing Sims 2 Legacy ZIP. The game data remains in the same archive; the helper does not extract or recompress game files.

## Inputs

1. The complete Sims 2 Legacy ZIP already stored on the iPhone.
2. The inner `Sims2-Legacy-Nagori.port.zip` engine package from this repository's GitHub Actions artifact. Do not select the outer GitHub artifact-download ZIP.

For repair, select the already-built single-file `.port.zip` as the source and leave the engine ZIP empty. The game archive does not need to be selected or downloaded again.

## What the builder does

- Reads the ZIP / ZIP64 end records and central directory. The central directory is limited to 128 MiB.
- Validates that the game archive contains more than 1,000 entries and exactly one copy of each bootstrap file:
  - `Base/TSData/Control/control0.dat`
  - `EP9/TSBin/Sims2EP9.exe`
  - `EP9/TSBin/ijl15.dll`
- Requires a common, safe game-data root for those files. The root is detected from the original paths; it may be `The Sims 2`, another folder name, or `.` for files already at ZIP root.
- Supports unencrypted STORE and DEFLATE game entries, including DEFLATE entries using data descriptors.
- Appends the engine's STORE-format files, a current `index.html`, a corrected `port.json`, and a README to the selected archive.
- Writes a new ZIP64 central directory and end records. Existing game local-file payloads and paths stay where they were; they are not decompressed, recompressed, renamed, extracted, or copied.
- Reopens the updated archive and verifies the ZIP structure, CRCs, game bootstrap paths, manifest root, runtime files, and exact launcher bytes.
- Uses a small recovery journal and truncates the appended tail if an in-process build error occurs.

The final manifest records the detected game root. The builder validates the executable and DLL as well as the control file; Nagori's PC-folder manifest uses the control file as its required marker.

## Important: source archive is modified in place

The selected game ZIP becomes the final Nagori package. This is an append-only update to that file, not a separate-output rebuild. The game-data payload bytes are preserved, but the original ZIP metadata is superseded by a new central directory at the end.

Keep a separate backup before building when an untouched copy of the original ZIP is important. Do not rename, move, or delete the selected file while the build is running.

The archive grows by approximately the size of the engine payload and the new ZIP metadata. It does **not** need an additional 13 GB staging copy. Memory use is bounded for engine payload copying (4 MiB chunks) plus the ZIP central-directory metadata.

## Loader/runtime status

The bundled `NagoriIndex.html` must be byte-for-byte identical to the canonical `nagori/index.html`. CI checks this equality and verifies the early pthread filesystem boot order and WasmFS file-binding integrity checks. This prevents the older launcher from reintroducing the worker startup race.

At launch, the loader expects Nagori's PC-port host to expose the imported game files through `/disc-files/index.txt` or an embedded `nagori-files.json` manifest. It does not offer an HTML file picker for browsing to an external ZIP. The in-game HTML picker path failed on the user's Nagori session and is not used.

## Limits and verification boundary

- The engine package must contain ZIP STORE entries. The game archive may contain STORE or DEFLATE entries.
- Encrypted, multi-disk, unsafe-path, duplicate-path, or unsupported compression archives are rejected.
- The selected archive must contain the three validated bootstrap files and more than 1,000 entries.
- A successful local build proves ZIP structure, CRCs, manifest paths, and launcher synchronization. It does **not** prove that Nagori accepts the resulting package, that the host exposes the expected PC-folder mount, or that the game boots.
- Nagori import, game launch, graphics, audio, saves, controls, and iPhone performance remain device-test gates.

Do not describe this output as playable until the actual Nagori import and game launch succeed.
