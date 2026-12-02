# Android APK touch UX/UI audit for the iOS port

## Scope and source of truth

The UX/UI reference is the Android APK source at upstream commit `3bebe11e1067af564a3e43e3b943a6a8ed82413b`, not the PC mouse/keyboard interface.

Primary references:
- `android/app/src/org/sims2/port/TouchLayer.java`
- `android/app/src/org/sims2/port/GameActivity.java`
- The native touch/input APIs declared by `GameActivity` and implemented by the upstream host/settings layer.

The Android implementation is substantial: `TouchLayer.java` is approximately 928 lines and `GameActivity.java` approximately 1,329 lines. It is not equivalent to mapping one tap to a mouse click.

## Existing Android interaction model

- The game renders its own HUD and game UI into the game surface.
- A transparent Android touch layer sits over the surface and interprets touch gestures.
- The touch layer performs game-aware hit testing and distinguishes UI, object, catalog, camera and world interactions.
- Java forwards interpreted input to native touch, mouse, key, camera-contact, catalog, object-control and floor/time-control APIs.
- Android-specific dialogs and text entry are separate from the native game surface.

The iOS port should preserve this division: native game HUD/rendering remains in the engine; UIKit provides the touch adapter and the Android-specific overlay controls are recreated where required.

## iOS implementation architecture

`Metal game surface → transparent S2TouchOverlay → S2TouchController → native input bridge → original engine input/settings APIs`

The overlay must not obscure or replace the original game HUD. It should intercept only the gestures and control areas that the Android touch layer handles.

### Required input behavior

- Tap-to-select and tap-to-activate, using native hit-test results rather than screen-coordinate guesses.
- Long-press/context interaction for world objects and Sims.
- One-finger camera pan and drag interactions, with the same hit-kind/tool-state distinctions as Android.
- Pinch zoom and supported multi-touch camera gestures.
- Object move/rotate interactions and catalog placement.
- Catalog scrolling and swipe/fling feedback.
- Floor controls, time-speed controls and object-control buttons.
- Native text entry and keyboard dismissal.
- External keyboard/controller input where the Android implementation exposes it.

### Required UIKit components

- A transparent, full-surface `S2TouchOverlay` view.
- A stateful `S2TouchController` that mirrors the Android touch-layer state machine.
- Gesture recognizers or a coordinated raw-touch handler for tap, long-press, pan, pinch and rotation. Gesture recognizers must not compete destructively; simultaneous recognition and cancellation rules need explicit tests.
- UIKit controls for Android overlay controls such as floor/time/object controls.
- A `CADisplayLink`-driven fling/scroll continuation where the original touch layer uses velocity-based scrolling.
- A native input bridge exposing the same underlying C touch/input APIs used by the Android Java wrappers.

## Device layout requirements

Target first: iPhone 12, landscape, 6.1-inch display, 4 GB RAM.

- Respect safe areas and the home indicator without shifting the game's internal coordinate system.
- Use the Android layout/game-size transform as the reference for mapping UIKit points to engine coordinates.
- Keep hit-testing and gesture thresholds stable across display scale and resolution.
- Provide a touch-scale setting if the Android implementation exposes equivalent sizing behavior.
- Keep controls reachable with thumbs in landscape; do not place essential controls under the notch or home indicator.
- Preserve the original game's HUD proportions; do not arbitrarily enlarge or redesign it.

## Verification gate

The touch/UI port is **not implemented or verified yet**. It is a required gameplay milestone, not optional polish.

Before calling the iOS port playable, test at minimum:
1. Tap selection of Sims and objects.
2. Long-press/context actions.
3. Camera pan, pinch zoom and multi-touch behavior.
4. Object drag, placement and rotation.
5. Catalog scrolling, fling and selection.
6. Floor and time-speed controls.
7. Build/Buy interactions.
8. Text input and keyboard dismissal.
9. Safe-area behavior in both landscape orientations.
10. Sustained touch input while rendering at the target frame rate.

Do not substitute the PC mouse/keyboard UX for this APK-derived touch behavior. Reuse the original game logic and native input APIs wherever possible; adapt only the Android view/gesture layer to UIKit.
