# iOS launcher target

This target is a native UIKit launcher shell with a CAMetalLayer view. It imports a user-selected Sims 2 installation folder into the app sandbox and verifies the exact executable and DLL hashes required by the pinned upstream lifter.

The target does **not** bundle EA game files. It currently reports that the engine is not linked unless the build defines S2_ENGINE_LINKED and links the generated native runtime.

Required imported files under the selected folder:

- EP9/TSBin/Sims2EP9.exe — SHA-256 7b65c2e8cb3100368d3e10db422768d99ef07169a7cee3aa30e6908aefd0ea88
- EP9/TSBin/ijl15.dll — SHA-256 41d37bfb0a39017497e0aa373dc01f71ac9c5046c75f7cd269bee52112a5f3a1

The only upstream game target currently pinned by the project is The Sims 2 Legacy Collection Steam build 18015495. Other releases have not been validated.

Build unsigned on a hosted Mac:

    brew install xcodegen
    xcodegen generate --spec ios/App/project.yml --project ios/App/Sims2iOS.xcodeproj
    xcodebuild -project ios/App/Sims2iOS.xcodeproj -scheme Sims2iOS -sdk iphoneos -configuration Release CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO build

An unsigned app/IPA is not installable until signed with an Apple development/distribution identity.
