#!/usr/bin/env bash
set -euo pipefail

UPSTREAM_SHA="3bebe11e1067af564a3e43e3b943a6a8ed82413b"
MOLTENVK_SHA="5189f8de86ec365860f63bf1da736815cfaea5cd"
GLSLANG_SHA="2222fa5818324771ceb99fd8802e54a50a2fb1a4"
APK_URL="https://github.com/phys-winner/pc_decomp_ts2/releases/download/0.4-dev/sims2-0.4-dev-3bebe11e.apk"
APK_SHA="83aa6d8c6fcf02f201a17ae74f298c7bc7f156b4cc47385aa03b2479f198aea4"
S2_EXE_SHA="7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88"
IJL15_SHA="41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1"
PRIVATE_BUNDLE="sims2-ios-generated-source.zip"
MOLTENVK_STATIC="MoltenVK/Package/Release/MoltenVK/static/MoltenVK.xcframework/ios-arm64/libMoltenVK.a"
GLSLANG_ROOT="build/ndk/sources/third_party/shaderc/third_party/glslang"

: "${S2_GENERATED_SOURCE_REPO:?Set S2_GENERATED_SOURCE_REPO in Codemagic environment group sims2_ios_private}"
: "${S2_GENERATED_SOURCE_TOKEN:?Set S2_GENERATED_SOURCE_TOKEN as a Secret in Codemagic environment group sims2_ios_private}"
export GIT_TERMINAL_PROMPT=0

cleanup() {
  rm -f upstream/original/Sims2EP9.exe upstream/original/ijl15.dll 2>/dev/null || true
  git config --global --unset-all http.https://github.com/.extraheader >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "== Toolchain and prerequisites =="
brew install git-lfs cmake ninja xcodegen python@3.11
git lfs version
xcodebuild -version
xcrun --sdk iphoneos --show-sdk-version
mkdir -p build/upstream-runtime build/ios-ipa

echo "== Fail-fast Darwin fixed guest-window probe =="
clang -std=c11 -O2 -Wall -Wextra -Werror \
  ios/probes/darwin_guest_window_probe.c -o build/darwin_guest_window_probe
./build/darwin_guest_window_probe

AUTH="$(printf 'x-access-token:%s' "$S2_GENERATED_SOURCE_TOKEN" | base64 | tr -d '\r\n')"
git config --global http.https://github.com/.extraheader "AUTHORIZATION: basic $AUTH"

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
"$(brew --prefix python@3.11)/bin/python3.11" -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r upstream/requirements.txt

echo "== Download and verify the APK-owned runtime archive =="
if [ ! -s build/upstream-runtime/runtime.zip ] || [ ! -s build/upstream-runtime/runtime.version ]; then
  curl -fsSL --retry 3 "$APK_URL" -o build/upstream-runtime/sims2-0.4-dev.apk
  echo "$APK_SHA  build/upstream-runtime/sims2-0.4-dev.apk" | shasum -a 256 -c -
  unzip -p build/upstream-runtime/sims2-0.4-dev.apk assets/runtime.zip > build/upstream-runtime/runtime.zip
  unzip -p build/upstream-runtime/sims2-0.4-dev.apk assets/runtime.version > build/upstream-runtime/runtime.version
fi
test -s build/upstream-runtime/runtime.zip
test -s build/upstream-runtime/runtime.version
EXPECTED_RUNTIME_SHA="$(tr -d '\r\n' < build/upstream-runtime/runtime.version)"
ACTUAL_RUNTIME_SHA="$(shasum -a 256 build/upstream-runtime/runtime.zip | awk '{print $1}')"
test "$EXPECTED_RUNTIME_SHA" = "$ACTUAL_RUNTIME_SHA"
unzip -l build/upstream-runtime/runtime.zip | grep -F 'overlay/EP9/TSBin/Sims2EP9.exe'
unzip -l build/upstream-runtime/runtime.zip | grep -F 'overlay/EP9/TSBin/ijl15.dll'
rm -f build/upstream-runtime/sims2-0.4-dev.apk

echo "== Open private generated-source repository =="
git lfs install
if [ ! -d private-generated-source/.git ]; then
  rm -rf private-generated-source
  git clone "https://github.com/$S2_GENERATED_SOURCE_REPO.git" private-generated-source
fi
git -C private-generated-source lfs install --local
git -C private-generated-source lfs pull

if [ ! -s "private-generated-source/$PRIVATE_BUNDLE" ]; then
  echo "== Generate pinned game-derived C source bundle =="
  mkdir -p upstream/original
  unzip -p build/upstream-runtime/runtime.zip overlay/EP9/TSBin/Sims2EP9.exe > upstream/original/Sims2EP9.exe
  unzip -p build/upstream-runtime/runtime.zip overlay/EP9/TSBin/ijl15.dll > upstream/original/ijl15.dll
  echo "$S2_EXE_SHA  upstream/original/Sims2EP9.exe" | shasum -a 256 -c -
  echo "$IJL15_SHA  upstream/original/ijl15.dll" | shasum -a 256 -c -
  cp upstream/port.example.json upstream/port.json
  python upstream/tools/lift_sims2.py --jobs 4
  python tools/ios_prepare_generated_bundle.py --upstream upstream --output "build/$PRIVATE_BUNDLE"

  git -C private-generated-source lfs track "$PRIVATE_BUNDLE"
  cp "build/$PRIVATE_BUNDLE" "private-generated-source/$PRIVATE_BUNDLE"
  git -C private-generated-source config user.name "Codemagic iOS Builder"
  git -C private-generated-source config user.email "codemagic-ios-builder@users.noreply.github.com"
  git -C private-generated-source add .gitattributes "$PRIVATE_BUNDLE"
  if ! git -C private-generated-source diff --cached --quiet; then
    git -C private-generated-source commit -m "Add pinned Sims 2 iOS generated source bundle"
    git -C private-generated-source push
  fi
  rm -f upstream/original/Sims2EP9.exe upstream/original/ijl15.dll
else
  echo "Reusing the existing pinned generated-source bundle from the private repository."
  cp "private-generated-source/$PRIVATE_BUNDLE" "build/$PRIVATE_BUNDLE"
fi
test -s "build/$PRIVATE_BUNDLE"
python - <<'PY'
import hashlib, json
from pathlib import Path
p = Path("build/sims2-ios-generated-source.zip")
report = {
    "private_source_repo": __import__("os").environ["S2_GENERATED_SOURCE_REPO"],
    "bundle_bytes": p.stat().st_size,
    "bundle_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
    "upstream_commit": "3bebe11e1067af564a3e43e3b943a6a8ed82413b",
    "contains_original_game_binaries": False,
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

echo "== Apply pinned Darwin, renderer and audio patches =="
python tools/ios_patch_upstream.py upstream
python tools/ios_patch_main.py
python tools/ios_patch_renderer.py
python tools/ios_patch_audio.py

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
p.write_text(json.dumps(report, indent=2) + "\n")
PY

mkdir -p build/ios-ipa/Payload
ditto "$APP" build/ios-ipa/Payload/Sims2iOS.app
ditto -c -k --sequesterRsrc --keepParent build/ios-ipa/Payload build/Sims2iOS-unsigned.ipa
test -s build/Sims2iOS-unsigned.ipa
echo "UNSIGNED_IPA=build/Sims2iOS-unsigned.ipa"
