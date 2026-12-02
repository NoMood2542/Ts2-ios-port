# iOS launcher and runtime import contract

The iOS app follows the **Android Legacy import contract** from the pinned upstream `android/port.json`. The player imports their own installed game data at runtime; the game data is not copied into the repository or uploaded to CI.

## Player import requirements

Select the Legacy game root folder, or a ZIP containing it. The selected root must contain:

- `Base/TSData/`
- `EP9/TSData/`
- `EP9/TSData/Res/Config/globalProps.xml` (non-empty Legacy marker)

The folder importer searches one enclosing directory level tree for the game root, uses case-insensitive Windows-style path matching, and copies the selected game data into the app's private Application Support directory. The ZIP importer accepts the same layout. The app checks available storage before copying and stages the import before replacing the previous installation.

**Do not require the player to import `EP9/TSBin/Sims2EP9.exe` or `ijl15.dll`.** Those are not part of the Android Legacy user's imported data contract in `android/port.json`. The pinned Android port APK supplies its own runtime overlay at `EP9/TSBin`; iOS currently follows that separation by installing the pinned port runtime overlay separately from the user's `Base/TSData` and `EP9/TSData` trees.

## Runtime and build provenance

The game-derived lifted C sources are generated from the pinned Android runtime images inside the isolated Codemagic build workspace. The original EXE/DLL are removed after lifting; generated source is not published to the public repository or public workflow artifacts. The app runtime overlay and shader assets are packaged separately from the player's imported game data.

The iOS engine is considered ready only after the full generated engine archive is linked into the UIKit app. A launcher-only IPA is not a playable game build. See the root `PORT_STATUS.md` and `GUEST_MEMORY_ACCESS_AUDIT.md` for verified and pending gates.

## Build

The full engine build is run by the Codemagic workflow in `codemagic.yaml`:

    bash tools/codemagic_full_engine_build.sh

The output is an unsigned `Sims2iOS-unsigned.ipa`. It must be signed with an Apple development identity or a compatible sideloading workflow before installation.
