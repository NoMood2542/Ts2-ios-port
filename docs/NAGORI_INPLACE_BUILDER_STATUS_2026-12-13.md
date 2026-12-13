# Nagori zero-copy ZIP64 overlay builder — status (13 Dec 2026)

## Problem fixed in this branch

The earlier native builder appended the engine and then unnecessarily rebuilt the entire 13 GB game archive to normalize its directory name. That created a second full-size temporary ZIP, consumed avoidable storage, and overwrote the already-computed rootless manifest value.

Branch: `fix/zero-copy-nagori-overlay`

## Replacement behavior

The revised iOS helper now:

- Accepts the original game ZIP plus the inner engine ZIP.
- Supports unencrypted ZIP STORE and DEFLATE game entries.
- Appends only the engine files, launcher, manifest, and README to the selected original archive.
- Retains every original game local-file record and its original byte offset.
- Writes a fresh ZIP64 central directory and end records; appended engine entries can use offsets beyond 4 GiB.
- Sets `data[0].root` to the detected original game root; a rootless archive uses `.`.
- Reopens the completed archive and verifies entry counts, original offsets/sizes/CRCs in metadata, appended engine entries, manifest, and launcher.
- Keeps a recovery journal and truncates back to the original file size if the append or verification fails.

This avoids a second 13 GB copy and does not load the game archive into RAM. It modifies the selected original ZIP in place; keep a separate backup if the untouched archive must be retained.

The helper intentionally rejects a previously merged `.port.zip` as input. Select the original game ZIP and the engine ZIP.

## CI evidence

GitHub Actions run: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/49087357460

- Swift ZIP64 core compile: PASS.
- Synthetic ZIP64 archive with central directory beyond 5 GiB: PASS.
- Appended engine offset beyond 5 GiB: PASS.
- DEFLATE game archive: PASS.
- DEFLATE entries with data descriptors: PASS.
- Rootless game archive remains rootless with manifest root `.`: PASS.
- Original game entry offsets retained: PASS.
- Unsigned iOS IPA build and artifact upload: PASS.

These are synthetic format/build tests. They do not validate the user's 13.24 GB archive, actual iPhone Files-provider behavior, Nagori's import contract, or gameplay.

## Device gates still open

| Gate | Status |
|---|---|
| Zero-copy ZIP64 overlay core | **CI PASS** |
| DEFLATE / data-descriptor preservation | **CI PASS** |
| ZIP64 offsets above 4 GiB | **CI PASS** |
| Unsigned iOS helper IPA | **BUILT** |
| Actual 13.24 GB archive processing on iPhone 12 | **UNVERIFIED** |
| Nagori import of the resulting package | **UNVERIFIED** |
| `/disc-files/` host mount behavior for this package | **UNVERIFIED** |
| Sims 2 boot and gameplay | **UNVERIFIED** |

Do not describe the game as fixed or playable until the actual device import and boot succeed.
