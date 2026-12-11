# Nagori 4.9.4 — On-device Runtime Probe Screenshot Evidence

**Evidence date:** 11 December 2026  
**Target:** Nagori 4.9.4 on iPhone / iOS 18.7 WebKit  
**Evidence source:** User-provided Gemini forensic extraction of three original Drive screenshots  
**Source images:** IMG_2815.PNG, IMG_2816.PNG, IMG_2817.PNG  
**Scope:** Runtime host capability probe only; not a game-engine test.

## 1. Provenance and confidence

This report records the user's supplied structured extraction of the three original screenshots. The screenshots' Drive file IDs, sizes and dimensions were included in that extraction. The current audit session has not independently retrieved and visually inspected the PNG bytes; therefore the visual findings are attributed to the supplied screenshot analysis rather than represented as a separate image-level inspection by this audit.

The user reports that Gemini saved the JSON artifact as `nagori_494_screenshot_evidence.json` and verified it with Python's `json.load()`. The JSON artifact itself was pasted into the conversation rather than attached as a downloadable file.

## 2. Screenshot-by-screenshot findings

### IMG_2815.PNG — package shelf

- Drive file ID: `1TQUg1VbwSx--dAIEYrSneBemVVuhcd0x`
- Reported size: 1,884,021 bytes
- Reported dimensions: 2532 × 1170
- Screen: Nagori library shelf showing a selected item titled `Nagori Runtime Probe 4.9.4`, marked PC.
- Result: establishes that this diagnostic package is listed and selectable in the Nagori shelf.
- Limitation: the displayed artwork is not The Sims 2 artwork or an identifier for The Sims 2. This frame alone does not prove that the package was launched.

### IMG_2816.PNG — package action menu

- Drive file ID: `1exw6zeJuUf0kRLg97ErFTKbianv44Ew-`
- Reported size: 6,579,784 bytes
- Reported dimensions: 2532 × 1170
- Screen: action overlay for `Nagori Runtime Probe 4.9.4`, with `Play / Fresh start` and management actions.
- Result: confirms that Nagori exposed the Play action for this selected package.
- Limitation: a visible Play button is pre-launch UI, not engine execution. The `.zip` wording under Export ROM describes an export action and does not itself identify a ZIP compression method.

### IMG_2817.PNG — diagnostic runtime page

- Drive file ID: `1wkd_bNgi0VgIOgtvzzqSs-J_-haPVQfh`
- Reported size: 296,132 bytes
- Reported dimensions: 2532 × 1170
- Screen: the diagnostic HTML page is loaded in an iOS WebKit container. The displayed user agent identifies iPhone OS 18.7 and AppleWebKit/605.1.15.
- Runtime URL shown: `http://127.0.0.1:47380/port/index.html` with `module=index.html`, `play=1`, and environment flags `NAGORI_DIAG=1` and `NAGORI_SAVES=1`.
- Visible checks and results:
  - `User agent / runtime`: PASS.
  - `Cross-origin isolation`: PASS, with `crossOriginIsolated=true`.
  - `SharedArrayBuffer`: PASS badge visible; its supporting detail line is cropped at the bottom of the screenshot.
- The page explicitly states: `This diagnostic checks the web-port facilities used by the supplied Serious Sam reference package. It does not execute a game engine or modify game data.`
- Limitation: only the top viewport is captured. The remainder of the page and any lower diagnostic cards are not evidenced.

## 3. Runtime capability matrix

| Capability | Result | What the evidence supports |
|---|---|---|
| Nagori package recognition / shelf listing | PASS | The diagnostic package appears on the shelf. |
| Opening the package action menu | PASS | The package menu and Play action are visible. |
| Launching this HTML diagnostic package | PASS | Its page is rendered in the Nagori WebKit runtime via the local loopback URL. |
| User-agent / runtime identification check | PASS | The page displays a PASS result and the iPhone / WebKit user agent. |
| Cross-origin isolation check | PASS | Explicit PASS badge and `crossOriginIsolated=true`. |
| SharedArrayBuffer check | PASS (visible badge) | Explicit PASS badge; supporting detail text is cropped. |
| ZIP STORE acceptance | PASS for this probe package | The earlier compressed probe was rejected with Nagori's message requiring `zip -0`; the corrected all-STORE probe subsequently loaded and rendered this diagnostic page. |
| General ZIP compression policy | PARTIAL | This demonstrates rejection of the earlier compressed probe and acceptance of its ZIP-0 replacement. It does not establish every archive/parser edge case or a universal rule for all package types. |
| WebAssembly module loading and execution | UNKNOWN | No result is visible in the captured viewport. |
| Web Workers | UNKNOWN | No result is visible. |
| Atomics | UNKNOWN | SharedArrayBuffer passing does not establish Atomics operations. |
| WebGL2 | UNKNOWN | No result is visible. |
| OffscreenCanvas | UNKNOWN | No result is visible. |
| AudioWorklet | UNKNOWN | No result is visible. |
| Filesystem read/write or persistence | UNKNOWN | `NAGORI_SAVES=1` is a URL flag, not a read/write test result. |
| Native message handler / iOS bridge | UNKNOWN | The controller overlay alone does not verify JS-to-native messaging. |
| Runtime external game-folder import | UNKNOWN | Shelf import UI is not evidence of runtime external data mounting. |
| Serious Sam engine launch | UNKNOWN / NOT TESTED | The probe expressly says it does not execute a game engine. |
| The Sims 2 engine launch | UNKNOWN / NOT TESTED | No Sims 2 engine or game data appears in these screenshots. |
| Gameplay | UNKNOWN / NOT TESTED | No game is shown running. |

## 4. ZIP-0 interpretation

The runtime evidence now connects two observed device states:

1. Nagori rejected the first package with the explicit message that the port package was compressed and should be packed without compression using `zip -0`.
2. The replacement archive was built with all seven entries using ZIP STORE (method 0), passed local CRC verification, and subsequently loaded far enough to execute and display the diagnostic HTML page inside Nagori.

This is strong evidence that ZIP-0 packaging is required for this tested package path. Do not generalize it beyond the observed Nagori 4.9.4 behavior without an additional controlled A/B test.

## 5. Important subject-matter boundary

The diagnostic page says it checks web-port facilities used by the supplied Serious Sam reference package. It does not run Serious Sam, The Sims 2, or any game engine. The box art in the shelf screenshots is also not Sims 2 content. These screenshots validate an initial Nagori web-runtime pathway, not Sims 2 port completion.

The Serious Sam reference archive remains a separate source-level reference whose upload was previously found to be truncated. Its host hooks and file bridge still require live validation.

## 6. Timestamp clarification

The supplied analysis described Drive creation times around `2026-12-11T02:49:30Z` as future timestamps. That is incorrect for a Thailand-local audit on 11 December 2026: UTC+7 converts `02:49:30Z` to `09:49:30` ICT on the same date. File creation/upload order differing from screenshot filename order does not, by itself, establish a contradiction in screenshot capture chronology.

## 7. Next validation steps

1. Scroll the diagnostic page and capture the rest of the report, or export its raw structured results. Record each remaining test independently.
2. Confirm WebAssembly compile/instantiate/execute, Worker message round-trip, Atomics operations, WebGL2 context creation, OffscreenCanvas transfer, AudioWorklet registration/rendering, persistent storage read/write, and native bridge messaging with explicit test results.
3. Separately test runtime game-folder import and persistence; do not infer either from the `NAGORI_SAVES` URL flag.
4. Obtain a complete, untruncated Serious Sam reference package and test its actual launch on Nagori 4.9.4.
5. Only after the host contract is established, test a minimal Sims 2-specific engine integration. Keep The Sims 2 game assets out of this public repository.

**Current conclusion:** Nagori 4.9.4 successfully loaded and executed the diagnostic web page for the supplied probe package. Cross-origin isolation and SharedArrayBuffer display explicit PASS results. All other uncaptured runtime gates, Serious Sam gameplay, Sims 2 engine integration, and actual gameplay remain unverified.
