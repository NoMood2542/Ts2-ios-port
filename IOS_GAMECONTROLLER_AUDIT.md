# iOS GameController parity audit

## Android reference

The pinned Android `GamepadLayer.java` provides a virtual pointer, left-stick cursor movement, right-stick camera movement, shoulder camera rotation (or object rotation in Build/Buy), triggers for zoom, stick-click modifiers for slow movement and camera tilt, A/X pointer clicks, B back, Y keyboard input, and D-pad/hat scrolling. It handles device add/remove and releases state when the controller disconnects.

## iOS implementation added

`ios/renderer/S2GamepadController.{h,m}` uses Apple's `GameController.framework` and the existing native touch bridge:

| Controller input | iOS action |
|---|---|
| Left stick | Move virtual pointer with Android-compatible dead-zone/squared response |
| Right stick | Orbit camera; right-stick click changes to pitch |
| L1 / R1 | Rotate camera |
| L2 / R2 | Zoom |
| Left-stick click | Slow pointer |
| A | Left-click at pointer |
| X | Right-click at pointer |
| B / Menu | Escape |
| Y | P key |
| D-pad / hat | Mouse-wheel scroll |
| Connect / disconnect | Attach first supported controller; clear state and hide pointer on disconnect |
| App resign / active | Suspend gamepad polling while inactive; reconnect on activation |

The virtual pointer is drawn in the existing transparent gameplay overlay and does not intercept touch events. The adapter is started only after import, runtime installation, and neighborhood-session preparation; it is stopped on game exit or renderer failure.

## Deliberate scope differences / pending validation

- The first iOS implementation attaches one active extended or micro gamepad; Android can aggregate multiple pads.
- Android's context-aware shoulder behavior rotates Build/Buy preview objects when appropriate. The current iOS adapter uses shoulders for camera turn and does not yet call the preview-rotation command.
- Android Start opens touch settings and Select shows help; the initial iOS adapter does not yet expose those launcher actions. Extended-gamepad B/Menu map to Escape. Micro Gamepad exposes only A/X and D-pad in this adapter, so it has no separate Back/Escape button.
- Controller behavior, Bluetooth hot-plug, pointer/touch coexistence, and camera response still require iPhone/iPad hardware testing.
- **Compile verified:** GitHub Actions run #235 built the unsigned UIKit launcher with `S2GamepadController.m` included. The earlier #234 build exposed SDK mismatches that were fixed before #235.
- Controller behavior, Bluetooth hot-plug, pointer/touch coexistence, and camera response still require iPhone/iPad hardware testing.
