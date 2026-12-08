#!/usr/bin/env bash
set -euo pipefail

UPSTREAM_SHA="7721ffd150492ee2b8126e9c7ff0e85763afaf42"

# Keep optimization selection explicit and reproducible. O3 stays opt-in until
# an A/B run on the same iPhone scene proves a benefit without code-size regressions.
S2_BUILD_COMMIT_SHA="$(git rev-parse HEAD)"
S2_IOS_OPT_LEVEL="${S2_IOS_OPT_LEVEL:--O2}"
S2_IOS_MAIN_SLICE_NS="${S2_IOS_MAIN_SLICE_NS:-2000000}"
if [[ ! "$S2_IOS_MAIN_SLICE_NS" =~ ^[0-9]+$ ]] || (( ${#S2_IOS_MAIN_SLICE_NS} > 8 )); then
  echo "Invalid S2_IOS_MAIN_SLICE_NS: expected at most 8 decimal digits in nanoseconds" >&2
  exit 2
fi
S2_IOS_MAIN_SLICE_NS=$((10#$S2_IOS_MAIN_SLICE_NS))
if (( S2_IOS_MAIN_SLICE_NS < 1000000 || S2_IOS_MAIN_SLICE_NS > 10000000 )); then
  echo "Invalid S2_IOS_MAIN_SLICE_NS: allowed range is 1000000..10000000" >&2
  exit 2
fi
export S2_IOS_OPT_LEVEL S2_IOS_MAIN_SLICE_NS
echo "[build] source_sha=${S2_BUILD_COMMIT_SHA} upstream_sha=${UPSTREAM_SHA} opt=${S2_IOS_OPT_LEVEL} main_slice_ns=${S2_IOS_MAIN_SLICE_NS}"
MOLTENVK_SHA="5189f8de86ec365860f63bf1da736815cfaea5cd"
GLSLANG_SHA="2222fa5818324771ceb99fd8802e54a50a2fb1a4"
APK_URL="https://github.com/phys-winner/pc_decomp_ts2/releases/download/0.4.1-dev/sims2-0.4.1-dev-7721ffd1.apk"
APK_SHA="36fe44065edf9c4ecbec049ee6dbdb8f1d4b28b9bc39f0b02d93ef52d5053949"
S2_EXE_SHA="7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"
IJL15_SHA="41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"
PRIVATE_BUNDLE="sims2-ios-generated-source.zip"
MOLTENVK_STATIC="MoltenVK/Package/Release/MoltenVK/static/MoltenVK.xcframework/ios-arm64/libMoltenVK.a"
GLSLANG_ROOT="build/ndk/sources/third_party/shaderc/third_party/glslang"

cleanup() {
  rm -f upstream/original/Sims2EP9.exe upstream/original/ijl15.dll \
        upstream/generated/input/Sims2EP9.exe upstream/generated/input/ijl15.dll 2>/dev/null || true
  rmdir upstream/generated/input 2>/dev/null || true
}
trap cleanup EXIT

echo "== Toolchain and prerequisites =="
brew install git-lfs cmake ninja xcodegen
git lfs version
xcodebuild -version
xcrun --sdk iphoneos --show-sdk-version
mkdir -p build/upstream-runtime build/ios-ipa

# Prefer the runner-provided Python 3.13. Some GitHub macOS images already
# install Python.framework in /usr/local, which conflicts with Homebrew linking
# python@3.13. Fall back to Homebrew only when no usable 3.13 interpreter exists.
PYTHON_BIN="$(command -v python3.13 || true)"
if [[ -z "$PYTHON_BIN" || ! -x "$PYTHON_BIN" ]]; then
  PYTHON_FRAMEWORK_BIN="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13"
  if [[ -x "$PYTHON_FRAMEWORK_BIN" ]]; then
    PYTHON_BIN="$PYTHON_FRAMEWORK_BIN"
  else
    brew install python@3.13
    PYTHON_BIN="$(brew --prefix python@3.13)/bin/python3.13"
  fi
fi
"$PYTHON_BIN" --version

echo "== Fail-fast Darwin anywhere guest-window probe =="
clang -std=c11 -O2 -Wall -Wextra -Werror \
  ios/probes/darwin_guest_window_probe.c -o build/darwin_guest_window_probe
./build/darwin_guest_window_probe

echo "== Checkout pinned upstream =="
if [ ! -d upstream/.git ]; then
  rm -rf upstream
  git init upstream
  git -C upstream remote add origin https://github.com/phys-winner/pc_decomp_ts2.git
  git -C upstream fetch --depth 1 origin "$UPSTREAM_SHA"
  git -C upstream checkout --detach FETCH_HEAD
fi
test "$(git -C upstream rev-parse HEAD)" = "$UPSTREAM_SHA"
git -C upstream submodule update --init --recursive

echo "== Prepare an isolated Python environment =="
"$PYTHON_BIN" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r upstream/requirements.txt

echo "== Download and verify the APK-owned runtime archive =="
if [ ! -s build/upstream-runtime/runtime.zip ] || [ ! -s build/upstream-runtime/runtime.version ]; then
  curl -fsSL --retry 3 "$APK_URL" -o build/upstream-runtime/sims2-0.4.1-dev.apk
  echo "$APK_SHA  build/upstream-runtime/sims2-0.4.1-dev.apk" | shasum -a 256 -c -
  unzip -p build/upstream-runtime/sims2-0.4.1-dev.apk assets/runtime.zip > build/upstream-runtime/runtime.zip
  unzip -p build/upstream-runtime/sims2-0.4.1-dev.apk assets/runtime.version > build/upstream-runtime/runtime.version
fi
test -s build/upstream-runtime/runtime.zip
test -s build/upstream-runtime/runtime.version
EXPECTED_RUNTIME_SHA="$(tr -d '\r\n' < build/upstream-runtime/runtime.version)"
ACTUAL_RUNTIME_SHA="$(shasum -a 256 build/upstream-runtime/runtime.zip | awk '{print $1}')"
test "$EXPECTED_RUNTIME_SHA" = "$ACTUAL_RUNTIME_SHA"
unzip -l build/upstream-runtime/runtime.zip | grep -F 'overlay/EP9/TSBin/Sims2EP9.exe'
unzip -l build/upstream-runtime/runtime.zip | grep -F 'overlay/EP9/TSBin/ijl15.dll'
rm -f build/upstream-runtime/sims2-0.4.1-dev.apk

echo "== Generate pinned game-derived C source locally (no private repo/token required) =="
mkdir -p upstream/original
unzip -p build/upstream-runtime/runtime.zip overlay/EP9/TSBin/Sims2EP9.exe > upstream/original/Sims2EP9.exe
unzip -p build/upstream-runtime/runtime.zip overlay/EP9/TSBin/ijl15.dll > upstream/original/ijl15.dll
echo "$S2_EXE_SHA  upstream/original/Sims2EP9.exe" | shasum -a 256 -c -
echo "$IJL15_SHA  upstream/original/ijl15.dll" | shasum -a 256 -c -
cp upstream/port.example.json upstream/port.json

echo "== Verify and prepare the pinned pcrecomp patch on a clean submodule =="
python - <<'PY'
import sys
sys.path.insert(0, "upstream/tools")
from prepare_dependencies import prepare
prepare("pcrecomp")
print("PASS: pinned pcrecomp revision and upstream port patch verified before Darwin overlays")
PY

echo "== Apply checked guest-memory and Darwin patches before code generation =="
python3 -m py_compile \
  tools/ios_patch_upstream.py \
  tools/ios_patch_save_durability.py \
  tools/ios_guest_cleanup_instrumentation.py \
  tools/ios_extract_guest_function_diagnostic.py \
  tools/ios_prepare_generated_bundle.py \
  tools/check_ios_game_language.py \
  tools/check_ios_jit_free.py \
  tools/check_ios_ff_renderer_parity.py
test -s tools/ios_cleanup_runtime_diag.c
clang -std=gnu11 -O2 -Wall -Wextra -Werror -pthread \
  tools/test_ios_cleanup_runtime_diag.c \
  -o build/ios-cleanup-runtime-diag-test
./build/ios-cleanup-runtime-diag-test
python tools/ios_patch_upstream.py upstream
python tools/ios_patch_save_durability.py upstream
python tools/check_ios_darwin_profiler.py
python tools/check_ios_lifecycle.py
python tools/ios_touch_query_diagnostics.py
python tools/check_ios_touch_query_diagnostics.py
python tools/ios_patch_async_touch_pick.py
python tools/check_ios_async_touch_pick.py
python tools/ios_runtime_startup_log.py
python tools/check_ios_runtime_startup_log.py
python tools/ios_machine_wait_diagnostics.py
python tools/check_ios_machine_wait_diagnostics.py
python tools/ios_main_slice_tuning.py
python tools/check_ios_main_slice_tuning.py
python tools/check_ios_build_identity.py
python tools/check_ios_vm_fast_access.py

echo "== Run Android-to-iOS touch parity regression before expensive code generation =="
python3 -m py_compile tools/test_ios_touch_gesture.py
python tools/test_ios_touch_gesture.py
python tools/check_ios_game_language.py

echo "== Compile the full-engine UIKit bridge against pinned upstream APIs =="
SDK="$(xcrun --sdk iphoneos --show-sdk-path)"
xcrun --sdk iphoneos clang \
  -target arm64-apple-ios16.0 -isysroot "$SDK" \
  -fobjc-arc -fmodules \
  -Iios/renderer -Iupstream/android/host -Iupstream/android/runtime \
  -Iupstream/android/launcher/native -Iupstream/reference/dlmalloc \
  -fsyntax-only ios/renderer/S2NativeTouchBridge.m
xcrun --sdk iphoneos clang \
  -target arm64-apple-ios16.0 -isysroot "$SDK" \
  -fobjc-arc -fmodules \
  -Iios/App -Iios/renderer -Iupstream/android/host \
  -fsyntax-only ios/App/RootViewController.m

echo "PASS: touch parity, full-engine native bridge and launcher syntax gates"

# The pinned pcrecomp prepare() guard intentionally rejects unknown dirty files.
# Record the exact post-overlay hashes as an ephemeral extension of its
# allowlist, but only after prepare() has independently verified the original
# pinned submodule revision and upstream patch above. Re-run prepare() to prove
# the complete dirty set is accounted for; never disable its integrity check.
python - <<'PY'
import hashlib, json, subprocess
from pathlib import Path

root = Path("upstream")
manifest_path = root / "dependencies.json"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
spec = manifest["pcrecomp"]
submodule = root / spec["directory"]
expected = spec.setdefault("patched_files", {})
paths = ["tools/lift/lift32.py", "tools/lift/lift32_sse.py"]
changed = set(subprocess.check_output(
    ["git", "-C", str(submodule), "-c", "core.autocrlf=true",
     "diff", "HEAD", "--name-only", "--ignore-submodules=none"],
    text=True,
).splitlines())
if changed != set(paths):
    raise SystemExit(
        "pcrecomp Darwin overlay changed an unexpected file set: "
        + repr(sorted(changed))
    )
for relative in paths:
    data = (submodule / relative).read_bytes().replace(b"\r\n", b"\n")
    expected[relative] = hashlib.sha256(data).hexdigest()
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print("PCRECOMP_DARWIN_OVERLAY_ALLOWLIST=" + json.dumps(expected, sort_keys=True))
PY

python - <<'PY'
import sys
sys.path.insert(0, "upstream/tools")
from prepare_dependencies import prepare
prepare("pcrecomp")
print("PASS: pcrecomp integrity guard accepts only the two hash-pinned Darwin lifter overlays")
PY

python3 -m py_compile \
  upstream/tools/liftlib.py \
  upstream/reference/pcrecomp/tools/lift/lift32.py \
  upstream/reference/pcrecomp/tools/lift/lift32_sse.py \
  upstream/tools/sse_ext.py

echo "== Generate checked Sims 2 guest C source from pinned game runtime =="
python upstream/tools/lift_sims2.py --jobs 4
python tools/ios_prepare_generated_bundle.py --upstream upstream --output "build/$PRIVATE_BUNDLE"
test -s "build/$PRIVATE_BUNDLE"
echo "== Extract the focused sub_A0933FEA definition/caller diagnostic =="
python -m py_compile tools/ios_extract_guest_function_diagnostic.py
python tools/ios_extract_guest_function_diagnostic.py \
  --upstream upstream \
  --output build/ios-guest-function-diagnostic.zip
test -s build/ios-guest-function-diagnostic.zip
# The lifter stages copies under generated/input as well as original/. Neither
# loose PE input is needed after the source bundle has been verified.
rm -f upstream/original/Sims2EP9.exe upstream/original/ijl15.dll \
      upstream/generated/input/Sims2EP9.exe upstream/generated/input/ijl15.dll
rmdir upstream/generated/input 2>/dev/null || true
if find upstream -type f \
    \( -name Sims2EP9.exe -o -name ijl15.dll \) -print -quit | grep -q .; then
  echo "ERROR: loose original PE inputs remain in the upstream workspace" >&2
  exit 1
fi
python - <<'PY'
import hashlib, json
from pathlib import Path
p = Path("build/sims2-ios-generated-source.zip")
report = {
    "bundle_bytes": p.stat().st_size,
    "bundle_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
    "upstream_commit": "7721ffd150492ee2b8126e9c7ff0e85763afaf42",
    "contains_original_game_binaries": False,
    "loose_original_pe_inputs_removed": True,
    "storage": "ephemeral GitHub Actions build workspace; proprietary bundle not uploaded as a public artifact",
}
Path("ios-private-source-report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
PY

echo "== Build pinned MoltenVK static iOS package =="
if [ ! -s "$MOLTENVK_STATIC" ] || [ ! -f build/moltenvk-pinned-commit.txt ] || [ "$(cat build/moltenvk-pinned-commit.txt 2>/dev/null || true)" != "$MOLTENVK_SHA" ]; then
  rm -rf MoltenVK
  git init MoltenVK
  git -C MoltenVK remote add origin https://github.com/KhronosGroup/MoltenVK.git
  git -C MoltenVK fetch --depth 1 origin "$MOLTENVK_SHA"
  git -C MoltenVK checkout --detach FETCH_HEAD
  test "$(git -C MoltenVK rev-parse HEAD)" = "$MOLTENVK_SHA"
  git -C MoltenVK submodule update --init --recursive
  (cd MoltenVK && ./fetchDependencies --ios)
  xcodebuild build -quiet \
    -project MoltenVK/MoltenVKPackaging.xcodeproj \
    -scheme "MoltenVK Package (iOS only)" \
    -configuration Release
  echo "$MOLTENVK_SHA" > build/moltenvk-pinned-commit.txt
fi
test -s "$MOLTENVK_STATIC"

echo "== Apply remaining iOS host, renderer and audio patches =="
python tools/ios_patch_main.py
python tools/ios_patch_renderer.py
python tools/check_ios_process_context.py
python tools/ios_patch_texture_cache.py
python tools/ios_patch_audio.py
python tools/check_ios_jit_free.py
python tools/check_ios_ff_renderer_parity.py
python tools/check_ios_navigation_input.py
python tools/check_ios_texture_cache.py

echo "== Build the native host and renderer objects =="
python tools/ios_source_inventory.py
python tools/ios_source_manifest.py
python tools/ios_sdk_probe.py
python -m py_compile tools/ios_prepare_generated_bundle.py
python tools/ios_build_host_objects.py

python3 - <<'PY'
import sys
sys.path.insert(0, "upstream/tools")
import build_android
generated = build_android.render_builtins()
print(f"Generated upstream builtin renderer shader include: {generated}")
PY
python tools/ios_build_renderer_objects.py

echo "== Build pinned glslang 11.11 for iOS ARM64 =="
if [ ! -s build/ios-glslang/libS2Glslang.a ] || [ ! -f build/ios-glslang-pinned-commit.txt ] || [ "$(cat build/ios-glslang-pinned-commit.txt 2>/dev/null || true)" != "$GLSLANG_SHA" ]; then
  rm -rf build/ios-glslang "$GLSLANG_ROOT"
  mkdir -p "$(dirname "$GLSLANG_ROOT")"
  git clone https://android.googlesource.com/platform/external/shaderc/glslang "$GLSLANG_ROOT"
  git -C "$GLSLANG_ROOT" checkout --detach "$GLSLANG_SHA"
  python tools/ios_build_glslang.py \
    --upstream-root upstream \
    --glslang-root "$GLSLANG_ROOT" \
    --sdk "$(xcrun --sdk iphoneos --show-sdk-path)" \
    --output build/ios-glslang
  echo "$GLSLANG_SHA" > build/ios-glslang-pinned-commit.txt
fi
test -s build/ios-glslang/libS2Glslang.a

echo "== Compile generated engine and perform the final iOS app link =="
python tools/ios_build_generated_engine.py \
  --bundle "build/$PRIVATE_BUNDLE" \
  --renderer-report ios-renderer-object-report.json \
  --glslang build/ios-glslang/libS2Glslang.a \
  --moltenvk "$MOLTENVK_STATIC" \
  --jobs 4

mkdir -p ios/App/RuntimeResources
cp build/upstream-runtime/runtime.zip ios/App/RuntimeResources/runtime.zip
cp build/upstream-runtime/runtime.version ios/App/RuntimeResources/runtime.version
test -s ios/App/RuntimeResources/runtime.zip
test -s ios/App/RuntimeResources/runtime.version

xcodegen generate --spec ios/App/project.yml --project ios/App
plutil -lint ios/App/Sims2iOS.xcodeproj/project.pbxproj
xcodebuild \
  -project ios/App/Sims2iOS.xcodeproj \
  -scheme Sims2iOS \
  -configuration Release \
  -sdk iphoneos \
  -derivedDataPath build/ios-native-app \
  CODE_SIGNING_ALLOWED=NO \
  CODE_SIGNING_REQUIRED=NO \
  CODE_SIGN_IDENTITY="" \
  GCC_PREPROCESSOR_DEFINITIONS='$(inherited) S2_ENGINE_LINKED=1' \
  OTHER_LDFLAGS='$(inherited) -Wl,-force_load,$(SRCROOT)/../../build/ios-engine/libS2Engine.a -Wl,-force_load,$(SRCROOT)/../../build/ios-glslang/libS2Glslang.a $(SRCROOT)/../../MoltenVK/Package/Release/MoltenVK/static/MoltenVK.xcframework/ios-arm64/libMoltenVK.a -framework Metal -framework Foundation -framework QuartzCore -framework CoreGraphics -framework IOSurface -framework UIKit -framework OpenGLES -framework AVFAudio -framework AudioToolbox -lc++' \
  build

APP="build/ios-native-app/Build/Products/Release-iphoneos/Sims2iOS.app"
test -d "$APP"
test -s "$APP/Sims2iOS"
test -s "$APP/Info.plist"
/usr/libexec/PlistBuddy -c "Add :S2BuildCommitSHA string $S2_BUILD_COMMIT_SHA" "$APP/Info.plist"
/usr/libexec/PlistBuddy -c "Add :S2BuildUpstreamSHA string $UPSTREAM_SHA" "$APP/Info.plist"
/usr/libexec/PlistBuddy -c "Add :S2BuildOptLevel string $S2_IOS_OPT_LEVEL" "$APP/Info.plist"
/usr/libexec/PlistBuddy -c "Add :S2BuildMainSliceNS string $S2_IOS_MAIN_SLICE_NS" "$APP/Info.plist"
echo "[build] embedded identity in app Info.plist"

echo "== Restore and validate app-owned Info.plist capabilities =="
python3 - <<'PY'
import plistlib
from pathlib import Path

template_path = Path("ios/App/Info.plist")
app_path = Path("build/ios-native-app/Build/Products/Release-iphoneos/Sims2iOS.app/Info.plist")
template = plistlib.loads(template_path.read_bytes())
app = plistlib.loads(app_path.read_bytes())
required = (
    "UIApplicationSupportsIndirectInputEvents",
    "UILaunchScreen",
    "UIRequiresFullScreen",
    "UISupportedInterfaceOrientations",
    "UISupportedInterfaceOrientations~ipad",
    "UIViewControllerBasedStatusBarAppearance",
    "UIFileSharingEnabled",
    "LSSupportsOpeningDocumentsInPlace",
)
missing = [key for key in required if key not in template]
if missing:
    raise SystemExit("Info.plist template is missing required app keys: " + ", ".join(missing))
for key in required:
    app[key] = template[key]

landscape = [
    "UIInterfaceOrientationLandscapeLeft",
    "UIInterfaceOrientationLandscapeRight",
]
if app.get("UIRequiresFullScreen") is not True:
    raise SystemExit("built Info.plist must require full-screen presentation")
for key in ("UISupportedInterfaceOrientations", "UISupportedInterfaceOrientations~ipad"):
    if app.get(key) != landscape:
        raise SystemExit(f"built Info.plist has unexpected {key}: {app.get(key)!r}")
if not isinstance(app.get("UILaunchScreen"), dict):
    raise SystemExit("built Info.plist is missing its launch-screen configuration")

app_path.write_bytes(plistlib.dumps(app, fmt=plistlib.FMT_BINARY, sort_keys=False))
verified = plistlib.loads(app_path.read_bytes())
for key in required:
    if verified.get(key) != template[key]:
        raise SystemExit(f"Info.plist merge did not preserve {key}")
print("PASS: app Info.plist retains full-screen, landscape, launch-screen and document capability keys")
PY
plutil -lint "$APP/Info.plist"
echo "PASS: built application Info.plist is valid"

echo "== Verify runtime resources in the actual app bundle =="
# XcodeGen may preserve a resource's source-group path depending on project
# generation. The runtime loader intentionally looks up both files at the
# main bundle root, so stage them there explicitly after the app target builds.
for resource in runtime.zip runtime.version; do
  if [ ! -s "$APP/$resource" ]; then
    source="$(find "$APP" -type f -name "$resource" -print -quit)"
    if [ -z "$source" ]; then
      source="build/upstream-runtime/$resource"
    fi
    test -s "$source"
    cp "$source" "$APP/$resource"
  fi
  test -s "$APP/$resource"
done
EXPECTED_RUNTIME_SHA="$(tr -d '\\r\\n' < "$APP/runtime.version")"
ACTUAL_RUNTIME_SHA="$(shasum -a 256 "$APP/runtime.zip" | awk '{print $1}')"
test "$EXPECTED_RUNTIME_SHA" = "$ACTUAL_RUNTIME_SHA"
echo "PASS: runtime.zip and runtime.version are present at the NSBundle root and SHA-256 verified"
nm "$APP/Sims2iOS" > build/ios-native-app-symbols.txt
grep -q '_void_game_main' build/ios-native-app-symbols.txt
grep -q '_recomp_dispatch_table' build/ios-native-app-symbols.txt
grep -q '_s2r_ios_renderer_init' build/ios-native-app-symbols.txt
echo "PASS: full unsigned native Sims 2 iOS engine app link"

python3 - <<'PY'
import json
from pathlib import Path
p = Path("ios-engine-link-boundary.json")
report = json.loads(p.read_text())
report["final_app_link"] = "PASS"
report["app_path"] = "build/ios-native-app/Build/Products/Release-iphoneos/Sims2iOS.app"
report["scope"] = "Generated Sims2/ijl15 source compilation and static aggregation, final UIKit app executable link, and unsigned IPA packaging; this does not assert device runtime or gameplay correctness."
report["caveat"] = "Physical iPhone installation, gameplay, save/load, device-specific page-size and performance validation remain open."
p.write_text(json.dumps(report, indent=2) + "\n")
PY

mkdir -p build/ios-ipa/Payload
ditto "$APP" build/ios-ipa/Payload/Sims2iOS.app
ditto -c -k --sequesterRsrc --keepParent build/ios-ipa/Payload build/Sims2iOS-unsigned.ipa
test -s build/Sims2iOS-unsigned.ipa
echo "== Verify runtime resources inside the final IPA =="
unzip -Z1 build/Sims2iOS-unsigned.ipa | grep -Fx "Payload/Sims2iOS.app/runtime.zip"
unzip -Z1 build/Sims2iOS-unsigned.ipa | grep -Fx "Payload/Sims2iOS.app/runtime.version"
unzip -p build/Sims2iOS-unsigned.ipa Payload/Sims2iOS.app/runtime.version > build/ipa-runtime.version
unzip -p build/Sims2iOS-unsigned.ipa Payload/Sims2iOS.app/runtime.zip > build/ipa-runtime.zip
test "$(tr -d '\\r\\n' < build/ipa-runtime.version)" = "$(shasum -a 256 build/ipa-runtime.zip | awk '{print $1}')"
unzip -p build/Sims2iOS-unsigned.ipa Payload/Sims2iOS.app/Info.plist > build/ipa-Info.plist
plutil -lint build/ipa-Info.plist
python3 - <<'PY'
import plistlib
from pathlib import Path

info = plistlib.loads(Path("build/ipa-Info.plist").read_bytes())
required = (
    "UIRequiresFullScreen",
    "UISupportedInterfaceOrientations",
    "UISupportedInterfaceOrientations~ipad",
    "UILaunchScreen",
    "S2BuildCommitSHA",
    "S2BuildUpstreamSHA",
)
missing = [key for key in required if key not in info]
if missing:
    raise SystemExit("final IPA Info.plist is missing required keys: " + ", ".join(missing))
landscape = [
    "UIInterfaceOrientationLandscapeLeft",
    "UIInterfaceOrientationLandscapeRight",
]
if info["UIRequiresFullScreen"] is not True:
    raise SystemExit("final IPA does not declare UIRequiresFullScreen=true")
if info["UISupportedInterfaceOrientations"] != landscape:
    raise SystemExit("final IPA iPhone orientation list is not landscape-only")
if info["UISupportedInterfaceOrientations~ipad"] != landscape:
    raise SystemExit("final IPA iPad orientation list is not landscape-only")
print("PASS: final IPA Info.plist preserves full-screen, landscape and build identity metadata")
PY
echo "PASS: final IPA contains both pinned runtime resources with matching SHA-256"
echo "UNSIGNED_IPA=build/Sims2iOS-unsigned.ipa"
