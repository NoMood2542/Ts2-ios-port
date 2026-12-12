import Foundation

guard CommandLine.arguments.count == 3 else {
    fatalError("usage: zip-overlay-smoke <game.zip> <engine.zip>")
}
let source = URL(fileURLWithPath: CommandLine.arguments[1])
let engine = URL(fileURLWithPath: CommandLine.arguments[2])
let root = try ZipOverlayBuilder.build(
    sourceURL: source,
    engineURL: engine,
    updatedIndexHTML: Data("<html>embedded-game-only</html>".utf8)
) { print($0) }
print("ZIP_OVERLAY_SMOKE_PASS root=\(root)")

// Re-run on the generated package without an engine ZIP. This exercises the
// in-place manifest repair path used when the user already has a failed build.
let repairedRoot = try ZipOverlayBuilder.build(
    sourceURL: source,
    engineURL: nil,
    updatedIndexHTML: Data("<html>embedded-game-only</html>".utf8)
) { print($0) }
print("ZIP_OVERLAY_REPAIR_PASS root=\(repairedRoot)")
