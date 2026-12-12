import Foundation

@main
struct RejectCompressedSmoke {
    static func main() {
        guard CommandLine.arguments.count == 3 else {
            fatalError("usage: zip-overlay-reject <game.zip> <engine.zip>")
        }
        let source = URL(fileURLWithPath: CommandLine.arguments[1])
        let engine = URL(fileURLWithPath: CommandLine.arguments[2])
        do {
            _ = try ZipOverlayBuilder.build(
                sourceURL: source,
                engineURL: engine,
                updatedIndexHTML: Data("<html/>".utf8)
            ) { _ in }
            fatalError("FAIL: DEFLATE source archive was accepted")
        } catch PortBuildError.compressedSource(let count) {
            guard count > 0 else { fatalError("FAIL: invalid compressed-entry count") }
            print("ZIP_OVERLAY_DEFLATE_REJECTION_PASS entries=\(count)")
        } catch {
            fatalError("Unexpected rejection reason: \(error)")
        }
    }
}
