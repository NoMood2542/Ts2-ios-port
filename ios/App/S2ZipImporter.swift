import Foundation
import ZIPFoundation

@objc(S2ZipImporter)
@objcMembers
public final class S2ZipImporter: NSObject {
    @objc(expandedSizeOfArchiveAtURL:error:)
    public static func expandedSize(of sourceURL: URL, error outError: NSErrorPointer) -> NSNumber? {
        do {
            guard let archive = Archive(url: sourceURL, accessMode: .read) else {
                throw NSError(domain: "S2ZipImporter", code: 1,
                              userInfo: [NSLocalizedDescriptionKey: "The ZIP archive could not be opened."])
            }
            let maximumEntries = 300_000
            let maximumExpandedBytes: UInt64 = 100 * 1024 * 1024 * 1024
            let maximumSingleFileBytes: UInt64 = 25 * 1024 * 1024 * 1024
            var total: UInt64 = 0
            var count = 0
            for entry in archive {
                count += 1
                guard count <= maximumEntries else {
                    throw NSError(domain: "S2ZipImporter", code: 2,
                                  userInfo: [NSLocalizedDescriptionKey: "The ZIP contains too many entries."])
                }
                if entry.type == .directory { continue }
                let size = entry.uncompressedSize
                guard size <= maximumSingleFileBytes, size <= maximumExpandedBytes - total else {
                    throw NSError(domain: "S2ZipImporter", code: 6,
                                  userInfo: [NSLocalizedDescriptionKey: "The ZIP expands beyond the import safety limit."])
                }
                total += size
            }
            return NSNumber(value: total)
        } catch {
            outError?.pointee = error as NSError
            return nil
        }
    }

    @objc(extractArchiveAtURL:toURL:error:)
    public static func extractArchive(at sourceURL: URL, to destinationURL: URL, error outError: NSErrorPointer) -> Bool {
        do {
        guard let archive = Archive(url: sourceURL, accessMode: .read) else {
            throw NSError(domain: "S2ZipImporter", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "The ZIP archive could not be opened."])
        }

        let fileManager = FileManager.default
        try fileManager.createDirectory(at: destinationURL, withIntermediateDirectories: true)

        let maximumEntries = 300_000
        let maximumExpandedBytes: UInt64 = 100 * 1024 * 1024 * 1024
        let maximumSingleFileBytes: UInt64 = 25 * 1024 * 1024 * 1024
        var expandedBytes: UInt64 = 0
        var entryCount = 0
        var seen = Set<String>()

        for entry in archive {
            entryCount += 1
            guard entryCount <= maximumEntries else {
                throw NSError(domain: "S2ZipImporter", code: 2,
                              userInfo: [NSLocalizedDescriptionKey: "The ZIP contains too many entries."])
            }

            let rawPath = entry.path.replacingOccurrences(of: "\\", with: "/")
            let trimmedPath = rawPath.hasSuffix("/") ? String(rawPath.dropLast()) : rawPath
            let components = trimmedPath.split(separator: "/", omittingEmptySubsequences: false)
            guard !trimmedPath.isEmpty, !trimmedPath.hasPrefix("/"),
                  !trimmedPath.contains("\0"), !trimmedPath.contains(":"),
                  !components.isEmpty,
                  components.allSatisfy({ !$0.isEmpty && $0 != "." && $0 != ".." }) else {
                throw NSError(domain: "S2ZipImporter", code: 3,
                              userInfo: [NSLocalizedDescriptionKey: "Unsafe path in ZIP: \(entry.path)"])
            }
            guard entry.type != .symlink else {
                throw NSError(domain: "S2ZipImporter", code: 4,
                              userInfo: [NSLocalizedDescriptionKey: "Symbolic links are not allowed in game archives."])
            }

            let normalized = components.joined(separator: "/")
            let key = normalized.lowercased()
            guard seen.insert(key).inserted else {
                throw NSError(domain: "S2ZipImporter", code: 5,
                              userInfo: [NSLocalizedDescriptionKey: "Duplicate case-insensitive ZIP path: \(normalized)"])
            }

            if entry.type == .directory {
                let folder = destinationURL.appendingPathComponent(normalized, isDirectory: true)
                try fileManager.createDirectory(at: folder, withIntermediateDirectories: true)
                continue
            }

            let size = entry.uncompressedSize
            guard size <= maximumSingleFileBytes,
                  size <= maximumExpandedBytes - expandedBytes else {
                throw NSError(domain: "S2ZipImporter", code: 6,
                              userInfo: [NSLocalizedDescriptionKey: "The ZIP expands beyond the import safety limit."])
            }
            expandedBytes += size

            let output = destinationURL.appendingPathComponent(normalized, isDirectory: false)
            let parent = output.deletingLastPathComponent()
            try fileManager.createDirectory(at: parent, withIntermediateDirectories: true)
            try archive.extract(entry, to: output, skipCRC32: false)
        }
        return true
        } catch {
            outError?.pointee = error as NSError
            return false
        }
    }
}
