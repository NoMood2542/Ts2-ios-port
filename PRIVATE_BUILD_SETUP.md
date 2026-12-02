# Private iOS engine build setup

The public `Ts2-ios-port` repository contains the iOS porting code, build scripts and non-game-bearing audit checks. It must not contain the lifted game C corpus, original PE images or a game-bearing IPA.

The generated C source is stored separately in a private repository. The Codemagic full-build workflow can generate it from the pinned Android APK release; no full game installation or TSData upload is required for developer-side generation.

## One-time setup

1. Create a **private** GitHub repository, for example `NoMood2542/Ts2-ios-generated-source`. Initialize it with a README so it has a default branch.
2. Create a fine-grained GitHub token with **Contents: Read and write** access to that private repository. Do not paste the token into chat or commit it.
3. In Codemagic, create an environment variable group named `sims2_ios_private`.
4. Add these variables to that group:
   - `S2_GENERATED_SOURCE_REPO` — ordinary variable, value `NoMood2542/Ts2-ios-generated-source` (use the actual owner/repository).
   - `S2_GENERATED_SOURCE_TOKEN` — secret variable, value is the fine-grained token from step 2.
5. Open the Codemagic app connected to `NoMood2542/Ts2-ios-port`, select branch `work/ios-renderer-link-audit`, choose workflow **Sims 2 iOS — Full Private Engine and Unsigned IPA**, then start the build.

The workflow is manual by design. It can take up to 120 minutes on the macOS M2 runner.

## What the Codemagic workflow does

- Checkout the pinned upstream source and submodules.
- Download the pinned Android APK and verify its SHA-256.
- Extract `assets/runtime.zip` and `assets/runtime.version`; verify the runtime archive hash.
- If the private repository does not yet contain `sims2-ios-generated-source.zip`, extract the pinned `Sims2EP9.exe` and `ijl15.dll` build inputs from `runtime.zip`, verify their hashes, run the upstream lifter and push the generated C source bundle to the private repository using Git LFS.
- Reuse the private generated-source bundle on later builds.
- Build the pinned MoltenVK static iOS package, glslang, selected host objects and renderer objects.
- Link the generated game engine, install the APK-owned runtime resources into the app bundle, and build an unsigned iOS IPA with `S2_ENGINE_LINKED=1`.

The player's game-data import remains a separate in-app operation. The app imports the player's `Base` / `EP9` TSData from a selected folder or ZIP; the player does not need to upload their game files to the developer build pipeline.

## GitHub Actions fallback

The public repository also retains the manual GitHub Actions source-generation path. If using that instead of Codemagic, add repository variable `S2_GENERATED_SOURCE_REPO` and repository secret `S2_GENERATED_SOURCE_TOKEN` under **Settings → Secrets and variables → Actions**, then run the **Upstream source audit** workflow on branch `work/ios-renderer-link-audit` with `generate_private_source` enabled. Codemagic is the primary full-build path to avoid relying on GitHub Actions macOS minutes.

## Privacy boundary

- Public: port source, renderer/host code, build scripts, source audits and non-game-bearing launcher checks.
- Private: generated C corpus, original PE inputs, APK-derived runtime assets in the final app, and the final game-bearing IPA.
- Do not upload the generated C bundle or engine-bearing app as public GitHub artifacts.
