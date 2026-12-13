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

