# Private Sims 2 generated-code bundle

The iOS runtime is statically recompiled from the user's own Sims 2 EP9 executable. The public port repository intentionally does not contain the game executable, DLL, or generated game code.

## Windows preparation

Use a Windows PC with Git and Python available. The game installation must contain:

- `EP9/TSBin/Sims2EP9.exe`
- `EP9/TSBin/ijl15.dll`

The script verifies the exact SHA-256 hashes pinned by the upstream port. It does not accept a different game revision.

Download `tools/prepare_sims2_ios_lift.ps1` from this branch, open PowerShell in the download folder, and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\prepare_sims2_ios_lift.ps1 -GameRoot "D:\Games\The Sims 2 Legacy"
```

The script checks out the pinned upstream source, creates an isolated Python virtual environment, copies the two binaries into a local ignored `original/` folder, installs Python requirements, runs the upstream lifter for Sims2EP9 and ijl15, applies the upstream generated-code transformations, and creates `sims2-ios-generated-source.zip` on the Windows Desktop by default.

The ZIP excludes `original/` and `generated/input/`; it does not contain the original EXE or DLL. It does contain game-derived C source, so it is still proprietary and must remain private.

## Private build workspace

The public repository cannot safely store the generated source bundle or the resulting game-containing app binary. Create a separate **private** GitHub repository for the build workspace. Once it exists, provide its repository URL and the release tag (or asset location) used for the generated ZIP. The project source can then be mirrored into that private workspace and its Actions workflow can build the engine without exposing game-derived files publicly.

Do not upload the ZIP to the public `Ts2-ios-port` repository, a public release, or a public Actions artifact. The ZIP's SHA-256 is printed at completion so its integrity can be checked before use.

The script does not upload anything automatically.
