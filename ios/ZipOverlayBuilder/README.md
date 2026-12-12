# Sims 2 Nagori in-place package builder

This iOS helper is designed to avoid creating a second copy of the user's multi-gigabyte Sims 2 ZIP.

## Inputs

1. The user's complete Sims 2 Legacy ZIP already stored on the iPhone.
2. The inner `Sims2-Legacy-Nagori.port.zip` engine package produced by this repository's GitHub Actions build. Do not select the outer GitHub artifact wrapper.

## What it does

- Parses both ZIP and ZIP64 central directories.
- Requires the original game ZIP to contain more than 1,000 entries and the three pinned Sims 2 bootstrap paths.
- Requires every game entry to use ZIP STORE (method 0). If any game entry is compressed, it stops before modifying the archive.
- Appends the engine, updated loader and a manifest whose PC-folder root matches the source archive.
- Preserves all original game local-file records and central-directory entries; only the new engine entries and final ZIP64 directory are appended.
- Uses an append-only transaction. On a handled write error it truncates back to the original size. A small recovery journal lets the next run roll back an interrupted append after the same file is selected again.

## Important limitations

- This is an experimental in-place ZIP64 builder, not yet validated on an actual 13 GB Sims 2 archive or on an iPhone.
- It intentionally refuses DEFLATE-compressed game archives. It does not silently create a second full-size copy.
- The source ZIP is modified in place. Its game entries are retained, but the result becomes the Nagori port package. Keep a separate backup if the original standalone ZIP must remain untouched.
- The user must rename the modified file to `Sims2-Legacy-Nagori.port.zip` in Files and import it through Nagori's PC-port flow.
- Successful package construction does not prove Nagori import, game boot, rendering, audio, saves, controls or gameplay.

## CI

The workflow compiles the ZIP64 core, runs a synthetic STORE-format ZIP overlay test (including CRC verification by Python's ZIP reader), then builds an unsigned iOS IPA.
