# Sims 2 Nagori package builder

This iOS helper appends the Nagori engine package to your existing Sims 2 Legacy ZIP **without copying or rewriting the game payloads**.

## Inputs

1. Your original Sims 2 Legacy ZIP already stored on the iPhone.
2. The inner `Sims2-Legacy-Nagori.port.zip` engine package. Do not select the outer GitHub artifact wrapper.

Start from the original game ZIP, not an earlier rejected merged ZIP.

## What it does

- Reads the ZIP/ZIP64 central directory and validates the three required Sims 2 files.
- Supports unencrypted STORE and DEFLATE game entries.
- Appends the small, STORE-format engine and launcher files in 4 MiB chunks.
- Writes a new ZIP64 central directory that retains every original game entry and its original local-data offset.
- Sets `data[0].root` to the detected source root; for a root-level game archive this is `.`.
- Reopens the result and verifies the original entries, appended engine entries, manifest, and launcher.
- Uses a recovery journal to truncate an interrupted append back to the original file size.

The original game payload is not decompressed, renamed, or copied. The selected source ZIP is modified in place and becomes the port package. Keep a separate backup if you need the untouched archive.

## Storage and limitations

Temporary storage is limited to the appended engine files and new ZIP directory records; it does not require another 13 GB copy. RAM use for copying engine members is limited to 4 MiB plus ZIP metadata.

The helper verifies ZIP structure and selected manifest fields. It does **not** prove Nagori's importer accepts this PC-folder package, that Nagori exposes the embedded files through `/disc-files/`, or that Sims 2 boots and plays. Those remain device-level gates.
