# Private iOS engine build setup

The public `Ts2-ios-port` repository contains the iOS porting code and CI checks. It must not contain the lifted game C corpus, original PE images, or a game-bearing IPA.

The generated C source is stored separately in a private repository. The workflow can generate it from the pinned Android APK release; no full game installation or TSData upload is required for this developer-side generation step.

## One-time GitHub setup

1. Create a **private** repository, for example `NoMood2542/Ts2-ios-generated-source`. Initialize it with a README so it has a default branch.
2. Create a fine-grained GitHub token that has **Contents: Read and write** access to that private repository. Git LFS must be enabled for the repository.
3. In the public `NoMood2542/Ts2-ios-port` repository, open **Settings → Secrets and variables → Actions**:
   - Add repository variable `S2_GENERATED_SOURCE_REPO` with the value `NoMood2542/Ts2-ios-generated-source` (use the actual owner/repository).
   - Add repository secret `S2_GENERATED_SOURCE_TOKEN` with the token from step 2.

Do not store the token in a workflow file, commit, issue, or chat message.

## Generate the private source bundle

1. Open the **Upstream source audit** workflow in the public port repository.
2. Select branch `work/ios-renderer-link-audit`, then select **Run workflow**.
3. Enable `generate_private_source`.
4. Start the workflow.

The workflow will:
- Download the pinned upstream Android APK release and verify its SHA-256.
- Extract only the matching `Sims2EP9.exe` and `ijl15.dll` build inputs from `assets/runtime.zip), then verify their pinned hashes.
- Run the upstream lifter and create the iOS-specific generated-source bundle.
- Exclude original PE images and compiled binaries from that bundle.
- Push the generated C source bundle to the private repository using Git LFS.
- Check out that private bundle and attempt the iOS engine compile/link.

The app's bundled `runtime.zip` is handled separately by the private engine build. The player still imports their game-data folder or ZIP inside the iOS app; the player does not need to supply the EXE/DLL or a full game installation during development.

## Privacy boundary

- Public: port source, renderer/host code, build scripts, source audits and non-game-bearing launcher checks.
- Private: generated C corpus, original PE inputs, APK-derived runtime assets in the final app, and the final game-bearing IPA.
- The public workflow uploads only audit JSON and non-game-bearing launcher artifacts. It does not upload the generated C bundle or the final engine-bearing app.
