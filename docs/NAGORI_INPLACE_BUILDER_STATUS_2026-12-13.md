# Nagori in-place package builder — status (13 Dec 2026)

## Why the previous path was stopped

The old browser patcher embedded only three bootstrap files and expected the running Nagori WebView to open the original 13 GB ZIP through an HTML file input. The user's Nagori 4.9.5 session did not open that picker. The resulting package was not self-contained and could not reliably launch the game.

The browser patcher is now retired. The Nagori loader no longer tries to request an external ZIP from inside the game. It requires a complete PC-folder mount through Nagori's `/disc-files/index.txt` or a complete `nagori-files.json` manifest.

## Replacement implementation

A native iOS helper app was added under `ios/ZipOverlayBuilder/`.

It:
- Reads ZIP and ZIP64 central directories.
- Finds the exact common game-folder root using the three required Sims 2 paths.
- Requires more than 1,000 game entries.
- Requires all source game entries to use ZIP STORE (method 0). DEFLATE archives are rejected before any write.
- Appends the engine, loader, corrected `port.json`, and README to the selected game ZIP in place.
- Retains the original game local-file data and central-directory records; it does not create a second full-game copy.
- Writes a new ZIP64 central directory and end records, including ZIP64 offsets for newly appended engine files.
- Streams engine data in 4 MiB blocks and verifies CRC-32 while copying.
- Uses a small recovery journal to truncate an interrupted append back to the original file size when the same file is selected again.

The helper modifies the selected source ZIP. Its original game entries remain present, but the file becomes the Nagori port package. Keep a separate backup if the untouched ZIP must be preserved.

## CI evidence

- ZIP64 core compiled successfully on macOS.
- Synthetic 1,001-entry STORE archive passed append, re-open, and CRC checks.
- Sparse ZIP64 fixture with central directory beyond 5 GiB passed; newly appended engine entries had offsets beyond 4 GiB and were readable by Python's ZIP64 reader.
- XcodeGen project generation passed.
- Unsigned iOS app build and IPA packaging passed.
- The later CI gate additionally confirmed that DEFLATE archives are rejected without changing their SHA-256. The full latest builder workflow passed: https://github.com/NoMood2542/Ts2-ios-port/actions/runs/49006997725.

These are format/build tests only. They do not validate the user's 13 GB archive, iPhone file-provider write behavior, Nagori import, or gameplay.

## Device procedure after installing the helper

1. Keep the source ZIP in local iPhone storage if possible (On My iPhone), not only online in iCloud Drive.
2. Select the original game ZIP.
3. Select the inner `Sims2-Legacy-Nagori.port.zip` engine package, not the outer GitHub artifact wrapper.
4. Start the in-place build. If the source is DEFLATE-compressed, the helper stops without modifying it.
5. On success, rename the modified source file to `Sims2-Legacy-Nagori.port.zip` in Files.
6. Import that single file through Nagori's PC-port import flow.

## Status

| Gate | Status |
|---|---|
| Old HTML picker path | **Retired / failed on user's device** |
| Native ZIP64 appender core | **CI format tests passed** |
| ZIP64 offsets beyond 4 GiB | **CI passed** |
| DEFLATE safe rejection | **CI passed; no mutation on rejection** |
| Unsigned iOS IPA | **Built in CI; artifact uploaded** |
| Actual 13 GB archive processing | **Unverified** |
| In-place write on iPhone 12 | **Unverified** |
| Nagori 4.9.5 import | **Unverified** |
| Sims 2 gameplay | **Unverified** |

Do not describe the game as fixed or playable until the actual device import and boot succeed.


## 13 Dec 2026 follow-up — rootless manifest repair

The first in-place build accepted a source ZIP whose Sims 2 files were at the ZIP root, but wrote an empty `data[0].root`. Nagori then rejected the resulting package as having no game disc/data inside. Passing a ZIP-format test was not sufficient to prove the Nagori data-root declaration.

The builder now:
- Writes `data[0].root = "."` when the three validated game paths are directly at ZIP root.
- Declares the actual game data marker `Base/TSData/Control/control0.dat` as the required file; it still independently validates the executable and DLL before assembly.
- Detects a previously built package and repairs its `port.json` in place, updating the JSON bytes and both ZIP CRC fields without rewriting the full archive.
- Allows the repair workflow to run with only the already-built ZIP selected; an engine ZIP is required only for a first build.

Latest code change: `f2d3d1d96ea250a84b49a50a28224f827ee5d8f2`.

The new CI path tests a rootless source archive, then runs the repair path a second time and checks the resulting ZIP CRCs and manifest. A successful CI run still does not prove Nagori's own importer accepts the package or that Sims 2 boots; those remain device gates.
