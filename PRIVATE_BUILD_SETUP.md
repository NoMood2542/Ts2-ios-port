# Full iOS engine build

The full engine build no longer requires a separate private generated-source repository, GitHub token, or Codemagic secret group.

## Build behavior

The Codemagic workflow `ios-full-engine-build`:

1. Checks out the pinned upstream source and verifies its commit.
2. Downloads the pinned Android APK and verifies its SHA-256.
3. Extracts and verifies the APK-owned runtime archive and the two pinned PE inputs used only by the source lifter.
4. Generates the game-derived C source bundle inside the ephemeral Codemagic build workspace.
5. Builds MoltenVK, glslang, host objects, renderer objects and the generated game engine.
6. Links the native iOS app, embeds the APK-owned runtime resources and packages an unsigned IPA.
7. Deletes the original PE inputs before the final build completes. The generated C bundle and game-bearing app are not uploaded to the public GitHub repository.

The generated C corpus exists only inside the isolated build workspace for that build. It is not pushed to a separate repository or attached as a public artifact. The unsigned IPA is retained as a Codemagic build artifact in the user's Codemagic account.

## Starting the build

The workflow is configured to trigger on pushes to `work/ios-renderer-link-audit`.

For automatic triggering, the repository must already be connected to the user's Codemagic app and the GitHub webhook must be active. If the commit does not start a build, open the Codemagic app for `Ts2-ios-port`, check **Webhooks → Recent Deliveries**, and confirm the push event was received. The workflow can also be started manually from **Start new build** by selecting branch `work/ios-renderer-link-audit` and workflow **Sims 2 iOS — Full Engine and Unsigned IPA**.

No API token, GitHub secret, or game-data upload is required for this workflow.

## Player data import

The player imports their own Legacy game-data folder or ZIP from inside the app. The developer build process does not require uploading the full game installation or TSData.

## Privacy boundary

- Public GitHub repository: iOS port source, build scripts, audits and non-game-bearing checks.
- Ephemeral Codemagic workspace: APK-derived build inputs and generated C source needed to compile the game engine.
- Codemagic build artifacts: the unsigned game-bearing IPA and app bundle, accessible through the user's Codemagic account.
