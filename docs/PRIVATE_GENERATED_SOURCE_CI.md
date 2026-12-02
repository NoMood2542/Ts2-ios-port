# Private generated-source build input

The public iOS port repository intentionally does not contain the generated Sims 2 C corpus. The iOS engine workflow can consume that corpus from a separate **private** GitHub repository.

## Prepare the source bundle on Windows

1. Run `tools/prepare_sims2_ios_lift.cmd` from this repository.
2. If the helper reports that generated outputs already exist, leave the game-folder prompt blank. Otherwise provide the installed Sims 2 Legacy Collection folder.
3. The output is `Desktop\sims2-ios-generated-source.zip`. The helper verifies the pinned executable/DLL hashes when lifting is required and excludes the original EXE/DLL from the ZIP.

## Keep the bundle private

1. Create a new private GitHub repository, for example `NoMood2542/ts2-generated-private`.
2. Upload only `sims2-ios-generated-source.zip` to its repository root. Do not change its filename. The bundle may exceed GitHub's 100 MB regular-file limit, so use Git LFS if needed:
   ```powershell
   git lfs install
   git clone https://github.com/NoMood2542/ts2-generated-private.git
   cd ts2-generated-private
   git lfs track "*.zip"
   Copy-Item "$env:USERPROFILE\Desktop\sims2-ios-generated-source.zip" .
   git add .gitattributes sims2-ios-generated-source.zip
   git commit -m "Add private generated Sims 2 source bundle"
   git push
   ```
   If the private repository has a different name, adjust the clone URL.
3. In the public `Ts2-ios-port` repository, add an Actions repository variable:
   - Name: `S2_GENERATED_SOURCE_REPO`
   - Value: `NoMood2542/ts2-generated-private`
4. Add an Actions repository secret:
   - Name: `S2_GENERATED_SOURCE_TOKEN`
   - Value: a fine-grained GitHub token with read-only Contents access to that private repository.

The workflow checks out the private repository only when the variable is configured. It compiles the generated engine and attempts the final unsigned iOS app link on a hosted macOS runner. It does not upload the game-derived engine archive or app binary as artifacts from the public repository; only the symbol/link evidence report is retained.

## What the workflow proves

A successful generated-engine step proves the generated C compiled for iOS ARM64, the engine archive passed its generated-symbol gate, and Xcode linked the native app. It does **not** prove that the app launches or that gameplay works on an iPhone. Those still require signing, installation, and device testing.
