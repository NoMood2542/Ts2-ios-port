# Sims 2 Nagori package builder

This iOS helper repairs the existing rejected Nagori package, or builds one from the original game archive and the engine package.

## Inputs

1. The complete Sims 2 Legacy ZIP already stored on the iPhone.
2. The inner `Sims2-Legacy-Nagori.port.zip` engine package produced by this repository's GitHub Actions build. Do not select the outer GitHub artifact wrapper.

For repair, select the already-built rejected `.port.zip` as the source and leave the engine ZIP empty. The game does not need to be downloaded or selected again.

## Required package layout

The final archive must contain:

```text
Sims2/
  Base/
  EP1/
  ...
  EP9/
index.html
port.json
sims2_recomp.wasm
sims2_recomp.js
...
```

The manifest must declare `data[0].root = "Sims2"` and the three required files relative to that directory:

- `Base/TSData/Control/control0.dat`
- `EP9/TSBin/Sims2EP9.exe`
- `EP9/TSBin/ijl15.dll`

Rootless game archives are normalized into `Sims2/`. Archives already rooted in another directory (for example `The Sims 2/`) are normalized to the same target.

## How the repair works

- Parses ZIP and ZIP64 central directories.
- Streams stored file payloads in 4 MiB chunks; it does not decompress or load the full game into RAM.
- Rewrites local and central ZIP entry names so the whole game tree is under `Sims2/`.
- Rewrites `port.json` and the launcher.
- Rebuilds the ZIP64 central directory and end records.
- Reopens and verifies the rebuilt ZIP, required paths, manifest root, and launcher bytes.
- Replaces the selected ZIP only after those checks pass. If the rebuild fails before replacement, the selected file remains intact.

## Storage and limitations

This is a bounded-memory rebuild, not a zero-storage in-place rename. It requires temporary free storage approximately equal to the size of the selected ZIP plus a small overhead, because the old file is kept until the new ZIP has passed verification. RAM use for game payload copying is limited to 4 MiB per chunk plus ZIP metadata.

The helper supports ZIP STORE (method 0) and unencrypted entries. It intentionally refuses DEFLATE-compressed game archives before modifying them. Keep a separate backup if the old package must be retained permanently.

A successful local rebuild proves the ZIP structure and manifest match the expected layout. It does not prove Nagori import, game boot, rendering, audio, saves, controls, or gameplay on the device.
