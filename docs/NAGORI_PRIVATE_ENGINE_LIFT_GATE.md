# Nagori private engine lift gate

## Purpose

This workflow is the first private execution gate for the Nagori Sims 2 port. It uses the user's local Steam Legacy Collection installation on a self-hosted Windows runner, validates the two pinned executable hashes, and runs the upstream static lifter locally.

It deliberately does **not** upload any of the following:

- `Sims2EP9.exe` or `ijl15.dll`
- extracted game assets or package files
- generated decompilation C/C++ files
- generated dispatch tables, function catalogs, or raw lifter logs

The only artifact is a sanitized JSON summary containing module names, counts, pinned input hashes, and the upstream revision. Generated code remains in the upstream checkout on the user's Windows PC.

## Important technical boundary

The upstream `tools/lift_sims2.py` describes its output as C for an **ARM64 host**. This workflow only tests whether the pinned Steam binaries can be lifted with the current upstream source. A successful run is not a WASM build, not an Emscripten link, and not a Nagori game package.

The next gate after a successful lift is a dedicated Emscripten compatibility audit: generated C translation-unit syntax, host ABI dependencies, fixed-address memory assumptions, Win32 shim dependencies, and the renderer/audio/input interfaces. Do not package or call the result playable until those are addressed and tested on Nagori 4.9.4.

## One-time Windows runner setup

1. On the Windows PC that contains the Steam Legacy Collection installation, open the repository:
   https://github.com/NoMood2542/Ts2-ios-port
2. Go to **Settings → Actions → Runners → New self-hosted runner**.
3. Select **Windows** and **x64**. Follow GitHub's displayed download/configuration commands on that PC.
4. Keep the runner directory outside the Steam game directory. Configure it for this repository only.
5. Run the runner interactively while the job executes. Do not expose its registration token or runner directory publicly.

This is a public repository, so keep the runner restricted to this repository and do not add pull-request or push triggers to this private-data workflow. The workflow currently runs only on manual dispatch.

## Run

1. In GitHub, open **Actions → Nagori private Sims 2 engine lift gate → Run workflow**.
2. Enter the absolute Steam installation root. It must contain:
   `EP9\TSBin\Sims2EP9.exe` and `EP9\TSBin\ijl15.dll`.
3. Start the workflow. The job uses six worker processes, matching the initial setting chosen for the user's Ryzen 7 5700X / 32 GB Windows PC.
4. Download the artifact named `nagori-private-lift-summary`. The raw generated code and log stay on the PC.

## Acceptance

- **PASS:** both hashes match, both modules lift, and the sanitized summary records nonzero function counts.
- **FAIL:** missing input, wrong game build, missing submodule/dependency, or lifter failure. No generated code is uploaded.
- **UNKNOWN:** no configured self-hosted runner or no completed workflow run.

## Current status

Workflow and documentation are committed on the `nagori-wasm-engine-gate` branch. The private lift has not run until the Windows runner is registered and the workflow is manually dispatched.
