# Nagori ZIP Builder — Sims 2 Legacy Collection

This is a **local-only packager**. It does not build or translate the game engine. It creates a Nagori package only when given a WebAssembly/Emscripten engine manifest that identifies the audited Legacy EP9 executable and **ijl15.dll**, passes a Node.js WebAssembly validation, and declares a verified Nagori host contract with evidence.

The current Mac Golden Reference WASM is not accepted as a Legacy engine. The Legacy executable is a different PE32/Win32/D3D9 build; changing **port.json** or copying Legacy data into the Mac package does not bridge that engine gap.

## Inputs

- **--game-root**: the user's local Legacy Collection folder containing **Base**, **EP1**…**EP9**, and the required Stuff Packs.
- **--engine-root**: a directory containing **engine-manifest.json** plus the engine runtime files listed in that manifest.
- **--output**: the local ZIP destination.
- Node.js: used to validate the WebAssembly module without disassembling or transforming it.

The builder verifies these pinned source inputs:

- **EP9/TSBin/Sims2EP9.exe**, SHA-256 **7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88**.
- **EP9/TSBin/ijl15.dll**, SHA-256 **41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1**.

It also requires **TSData/Control/control0.dat** under Base and EP9, and checks every pack in the audited 16-pack set. SP3 is reported as optional because it was absent from the inspected Legacy install; its absence is not silently described as a complete 17-pack install.

## Engine manifest contract

**engine-manifest.json** is produced by the future Legacy-to-WASM engine build, not by this ZIP builder. It must contain:

- **schema**: **sims2-nagori-engine-manifest-v1**.
- **game.id**: **sims2-legacy-ep9**.
- **game.source.exe_sha256** and **game.source.ijl15_sha256**: the exact pinned source hashes above.
- **target.format**: **wasm32-emscripten**; **target.runtime**: **web**.
- **target.wasm_path**, **target.wasm_package_path**, **target.wasm_sha256**, and **target.wasm_compression** (**gzip** for .gz, otherwise **none**).
- **nagori_host.provider**: **Nagori**; **nagori_host.status**: **verified**; a contract ID/version and at least one evidence reference. The builder fails closed while Host compatibility is unknown or merely assumed.
- **port**: the full **port.json** object. It must be **format: 1**, **id: sims2-legacy**, **origin: pc**, **runtime: web**, **module: index.html**, and describe **data.kind: pc-folder**, **data.root: Sims2**.
- **files**: source/package-path/SHA-256 rows for every web runtime file, including **index.html** and the WASM module.

The exact Nagori draw/readback contract and the required **port.json** environment values are still unverified. Do not mark a host contract verified until official documentation, an authorized reference implementation, or a device-tested integration provides that evidence. The JSON Schema in **schemas/sims2-nagori-engine-manifest.schema.json** describes this project-local contract; it is not an official Nagori schema.

## Package layout

The ZIP contains **port.json**, the engine's listed runtime files at their declared package paths, and the complete contents of every installed Base/EP/SP pack under **Sims2/**:

- **Sims2/Base/***
- **Sims2/EP1/*** through **Sims2/EP9/***
- **Sims2/SP1/***, **SP2**, **SP4**…**SP7** (and SP3 if present)

This preserves the original pack folder hierarchy, including auxiliary files outside **TSData**. Symlinks are rejected. The pinned EP9 executable and **ijl15.dll** remain inside **Sims2/EP9/TSBin/** as part of that tree.

The tool does not add game data or generated code to GitHub. It never modifies the user's input folder. The output ZIP is created locally using ZIP_STORED to avoid wasting time recompressing large .package and media files. A CRC pass and SHA-256 are performed on the finished archive.

## Usage

First, inspect the local Legacy input only:

    python tools/nagori_zip_builder.py --game-root "D:\The-Sims-2-apkvision" --inspect-game

Once a verified Legacy WebAssembly engine and manifest exist:

    python tools/nagori_zip_builder.py --game-root "D:\The-Sims-2-apkvision" --engine-root "D:\Sims2-Nagori-Engine" --output "D:\Sims2-Legacy-Nagori.zip"

The builder intentionally refuses to produce a Nagori ZIP if the Legacy engine, WebAssembly module, package manifest, or Nagori Host contract is missing or unverified.

## Tests

    python -m unittest discover -s tests -p "test_nagori_zip_builder.py" -v
