import Foundation

enum PortBuildError: LocalizedError {
    case invalidZip(String)
    case incompleteGame(String)
    case unsupportedBase(String)
    case collision(String)
    case io(String)

    var errorDescription: String? {
        switch self {
        case .invalidZip(let s): return "Invalid ZIP: \(s)"
        case .incompleteGame(let s): return "The selected game archive is incomplete: \(s)"
        case .unsupportedBase(let s): return "Engine package problem: \(s)"
        case .collision(let s): return "The game archive already contains a file named \(s). No changes were made."
        case .io(let s): return "File operation failed: \(s)"
        }
    }
}

struct ZipEntry {
    let name: String
    let flags: UInt16
    let method: UInt16
    let crc32: UInt32
    let compressedSize: UInt64
    let uncompressedSize: UInt64
    let localOffset: UInt64
    let isDirectory: Bool
}

struct ZipArchive {
    let url: URL
    let fileSize: UInt64
    let entries: [ZipEntry]
    let centralDirectory: Data
    let centralDirectoryOffset: UInt64

    static func open(_ url: URL) throws -> ZipArchive {
        let attrs = try FileManager.default.attributesOfItem(atPath: url.path)
        guard let number = attrs[.size] as? NSNumber else { throw PortBuildError.invalidZip("cannot read file size") }
        let fileSize = number.uint64Value
        guard fileSize >= 22 else { throw PortBuildError.invalidZip("file is too small") }
        let tailCount = Int(min(fileSize, 65_557))
        let tail = try readRange(url, offset: fileSize - UInt64(tailCount), count: tailCount)
        guard let eocd = findSignature(Data([0x50,0x4b,0x05,0x06]), in: tail) else {
            throw PortBuildError.invalidZip("end-of-central-directory record not found")
        }
        guard eocd + 22 <= tail.count else { throw PortBuildError.invalidZip("truncated end record") }
        let commentLength = Int(u16(tail, eocd + 20))
        guard eocd + 22 + commentLength == tail.count else {
            throw PortBuildError.invalidZip("end record is not at end of file")
        }
        let absoluteEOCD = fileSize - UInt64(tailCount) + UInt64(eocd)
        var count = UInt64(u16(tail, eocd + 10))
        var cdSize = UInt64(u32(tail, eocd + 12))
        var cdOffset = UInt64(u32(tail, eocd + 16))
        let needs64 = count == 0xffff || cdSize == 0xffffffff || cdOffset == 0xffffffff
        if needs64 {
            guard absoluteEOCD >= 20 else { throw PortBuildError.invalidZip("ZIP64 locator missing") }
            let locator = try readRange(url, offset: absoluteEOCD - 20, count: 20)
            guard u32(locator, 0) == 0x07064b50, u32(locator, 4) == 0, u32(locator, 16) == 1 else {
                throw PortBuildError.invalidZip("invalid ZIP64 locator")
            }
            let zip64Offset = u64(locator, 8)
            let record = try readRange(url, offset: zip64Offset, count: 56)
            guard u32(record, 0) == 0x06064b50, u64(record, 4) >= 44,
                  u32(record, 16) == 0, u32(record, 20) == 0 else {
                throw PortBuildError.invalidZip("invalid ZIP64 end record")
            }
            count = u64(record, 32)
            cdSize = u64(record, 40)
            cdOffset = u64(record, 48)
        } else if u16(tail, eocd + 4) != 0 || u16(tail, eocd + 6) != 0 {
            throw PortBuildError.invalidZip("multi-disk ZIP is unsupported")
        }
        guard cdSize > 0, cdSize <= 128 * 1024 * 1024, cdOffset <= fileSize,
              cdSize <= fileSize - cdOffset else {
            throw PortBuildError.invalidZip("central directory bounds are invalid or too large")
        }
        let central = try readRange(url, offset: cdOffset, count: Int(cdSize))
        var entries: [ZipEntry] = []
        var position = 0
        while position + 46 <= central.count {
            guard u32(central, position) == 0x02014b50 else { break }
            let flags = u16(central, position + 8)
            let method = u16(central, position + 10)
            let crc = u32(central, position + 16)
            var compressed = UInt64(u32(central, position + 20))
            var uncompressed = UInt64(u32(central, position + 24))
            let nameLength = Int(u16(central, position + 28))
            let extraLength = Int(u16(central, position + 30))
            let commentLength = Int(u16(central, position + 32))
            var diskStart = u16(central, position + 34)
            var localOffset = UInt64(u32(central, position + 42))
            let nameStart = position + 46
            let extraStart = nameStart + nameLength
            let end = extraStart + extraLength + commentLength
            guard nameLength > 0, end <= central.count else {
                throw PortBuildError.invalidZip("truncated central-directory entry")
            }
            let nameData = central.subdata(in: nameStart..<extraStart)
            guard let name = String(data: nameData, encoding: .utf8) ?? String(data: nameData, encoding: .ascii) else {
                throw PortBuildError.invalidZip("non-UTF8 file name")
            }
            let extra = central.subdata(in: extraStart..<(extraStart + extraLength))
            var extraPos = 0
            while extraPos + 4 <= extra.count {
                let tag = u16(extra, extraPos)
                let length = Int(u16(extra, extraPos + 2))
                let payloadStart = extraPos + 4
                let payloadEnd = payloadStart + length
                guard payloadEnd <= extra.count else { throw PortBuildError.invalidZip("bad extra field") }
                if tag == 0x0001 {
                    var p = payloadStart
                    if uncompressed == 0xffffffff { uncompressed = u64(extra, p); p += 8 }
                    if compressed == 0xffffffff { compressed = u64(extra, p); p += 8 }
                    if localOffset == 0xffffffff { localOffset = u64(extra, p); p += 8 }
                    if diskStart == 0xffff { diskStart = UInt16(u32(extra, p)) }
                    break
                }
                extraPos = payloadEnd
            }
            guard diskStart == 0 else { throw PortBuildError.invalidZip("multi-disk member is unsupported") }
            entries.append(ZipEntry(name: name, flags: flags, method: method, crc32: crc,
                                    compressedSize: compressed, uncompressedSize: uncompressed,
                                    localOffset: localOffset, isDirectory: name.hasSuffix("/")))
            position = end
        }
        guard UInt64(entries.count) == count else {
            throw PortBuildError.invalidZip("central-directory count mismatch (\(entries.count) vs \(count))")
        }
        guard position == central.count else {
            throw PortBuildError.invalidZip("unsupported trailing data inside central directory")
        }
        return ZipArchive(url: url, fileSize: fileSize, entries: entries, centralDirectory: central, centralDirectoryOffset: cdOffset)
    }

    func data(for entry: ZipEntry, limit: UInt64 = 8 * 1024 * 1024) throws -> Data {
        guard entry.method == 0, entry.flags & 1 == 0 else {
            throw PortBuildError.unsupportedBase("\(entry.name) must be stored and unencrypted")
        }
        guard entry.uncompressedSize == entry.compressedSize, entry.uncompressedSize <= limit else {
            throw PortBuildError.unsupportedBase("\(entry.name) is unexpectedly large")
        }
        let header = try Self.readRange(url, offset: entry.localOffset, count: 30)
        guard Self.u32(header, 0) == 0x04034b50 else { throw PortBuildError.invalidZip("bad local header for \(entry.name)") }
        let nameLength = UInt64(Self.u16(header, 26))
        let extraLength = UInt64(Self.u16(header, 28))
        let dataOffset = entry.localOffset + 30 + nameLength + extraLength
        return try Self.readRange(url, offset: dataOffset, count: Int(entry.compressedSize))
    }

    static func readRange(_ url: URL, offset: UInt64, count: Int) throws -> Data {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        try handle.seek(toOffset: offset)
        let data = try handle.read(upToCount: count) ?? Data()
        guard data.count == count else { throw PortBuildError.invalidZip("unexpected end of file while reading ZIP data") }
        return data
    }

    static func findSignature(_ signature: Data, in data: Data) -> Int? {
        guard data.count >= signature.count else { return nil }
        for i in stride(from: data.count - signature.count, through: 0, by: -1) {
            if data.subdata(in: i..<(i + signature.count)) == signature { return i }
        }
        return nil
    }

    static func u16(_ d: Data, _ o: Int) -> UInt16 {
        UInt16(d[o]) | (UInt16(d[o + 1]) << 8)
    }
    static func u32(_ d: Data, _ o: Int) -> UInt32 {
        UInt32(d[o]) | (UInt32(d[o + 1]) << 8) | (UInt32(d[o + 2]) << 16) | (UInt32(d[o + 3]) << 24)
    }
    static func u64(_ d: Data, _ o: Int) -> UInt64 {
        UInt64(u32(d, o)) | (UInt64(u32(d, o + 4)) << 32)
    }
}

private extension Data {
    mutating func le<T: FixedWidthInteger>(_ value: T) {
        var v = value.littleEndian
        Swift.withUnsafeBytes(of: &v) { append(contentsOf: $0) }
    }

    mutating func setLE<T: FixedWidthInteger>(_ value: T, at offset: Int) {
        var v = value.littleEndian
        Swift.withUnsafeBytes(of: &v) {
            replaceSubrange(offset..<(offset + MemoryLayout<T>.size), with: $0)
        }
    }
}

enum ZipOverlayBuilder {
    static let required = [
        "Base/TSData/Control/control0.dat",
        "EP9/TSBin/Sims2EP9.exe",
        "EP9/TSBin/ijl15.dll"
    ]
    static let marker = "Sims2/Base/TSData/Control/control0.dat"
    static let chunkSize = 4 * 1024 * 1024

    static func build(sourceURL: URL, engineURL: URL?, updatedIndexHTML: Data,
                      progress: @escaping (String) -> Void) throws -> String {
        try recoverInterruptedWrite(for: sourceURL)
        var source = try ZipArchive.open(sourceURL)
        if source.entries.contains(where: { $0.name == "port.json" }) &&
           source.entries.contains(where: { $0.name == "sims2_recomp.wasm" }) &&
           source.entries.contains(where: { $0.name == "sims2_recomp.js" }) &&
           source.entries.contains(where: { $0.name == "index.html" }) {
            progress("Detected an existing port package. Repairing its manifest in place…")
            return try repairExistingPackage(sourceURL: sourceURL, source: source, updatedIndexHTML: updatedIndexHTML, progress: progress)
        }
        guard let engineURL else {
            throw PortBuildError.unsupportedBase("Select the inner Sims2-Legacy-Nagori.port.zip engine package for an original game ZIP.")
        }
        let engine = try ZipArchive.open(engineURL)
        guard source.entries.count > 1000 else {
            throw PortBuildError.incompleteGame("only \(source.entries.count) entries were found; expected a full Legacy installation")
        }
        guard let portEntry = engine.entries.first(where: { $0.name == "port.json" }),
              engine.entries.contains(where: { $0.name == "sims2_recomp.wasm" }),
              engine.entries.contains(where: { $0.name == "sims2_recomp.js" }),
              engine.entries.contains(where: { $0.name == marker }) else {
            throw PortBuildError.unsupportedBase("select the inner Sims2-Legacy-Nagori.port.zip, not the GitHub artifact wrapper")
        }
        guard engine.entries.allSatisfy({ $0.method == 0 && $0.flags & 1 == 0 }) else {
            throw PortBuildError.unsupportedBase("the engine package must use ZIP STORE (method 0)")
        }
        let requiredMatches = try required.map { suffix -> (String, ZipEntry) in
            let matches = source.entries.filter { $0.name.caseInsensitiveCompare(suffix) == .orderedSame ||
                $0.name.lowercased().hasSuffix("/" + suffix.lowercased()) }
            guard matches.count == 1, let match = matches.first else {
                throw PortBuildError.incompleteGame("expected exactly one \(suffix); found \(matches.count)")
            }
            return (suffix, match)
        }
        let roots = Set(requiredMatches.map { item -> String in
            let prefix = String(item.1.name.dropLast(item.0.count))
            return prefix.hasSuffix("/") ? String(prefix.dropLast()) : prefix
        })
        guard roots.count == 1, let root = roots.first, !root.contains(".."), !root.hasPrefix("/"), !root.contains("\\\\") else {
            throw PortBuildError.incompleteGame("the three required files do not share one safe top-level game folder")
        }
        guard Set(source.entries.map({ $0.name })).count == source.entries.count else {
            throw PortBuildError.incompleteGame("the source ZIP contains duplicate paths")
        }
        guard source.entries.allSatisfy({ isSafePath($0.name) }) else {
            throw PortBuildError.incompleteGame("the source ZIP contains an unsafe absolute or parent-relative path")
        }
        let unsupportedCompression = source.entries.filter { !$0.isDirectory && $0.method != 0 && $0.method != 8 }
        guard unsupportedCompression.isEmpty else {
            throw PortBuildError.unsupportedBase("\(unsupportedCompression.count) game entries use unsupported ZIP compression; only STORE and DEFLATE are supported")
        }
        guard source.entries.allSatisfy({ $0.flags & 0x2041 == 0 }) else {
            throw PortBuildError.incompleteGame("encrypted ZIP members are not supported")
        }
        let sourceNames = Set(source.entries.map { $0.name })
        var portData = try engine.data(for: portEntry)
        guard var manifest = try JSONSerialization.jsonObject(with: portData) as? [String: Any],
              var data = manifest["data"] as? [[String: Any]], data.count == 1,
              data[0]["kind"] as? String == "pc-folder" else {
            throw PortBuildError.unsupportedBase("port.json does not match the expected PC-folder manifest")
        }
        data[0]["root"] = root.isEmpty ? "." : root
        data[0]["required"] = ["Base/TSData/Control/control0.dat"]
        manifest["data"] = data
        portData = try JSONSerialization.data(withJSONObject: manifest, options: [.prettyPrinted, .sortedKeys])
        let readme = """
        THE SIMS 2: LEGACY COLLECTION — NAGORI SELF-CONTAINED PORT

        This file was assembled in place from your existing game ZIP.
        STORE and DEFLATE game entries are retained byte-for-byte; the engine and Nagori loader
        were appended. No second copy of the full game archive was created.

        The package contains the full game folder and the Sims 2 WebAssembly engine.
        For a rootless source archive, data.root is "." (the package root).
        Import this single file through Nagori's PC-port import flow. The runtime
        expects Nagori to expose the embedded PC folder through /disc-files/.

        If Nagori does not expose the game folder, stop and report the exact error.
        Do not select the original ZIP from inside the running game.
        """
        let readmeData = Data(readme.utf8)
        var appendEntries: [(String, ZipEntry?, Data?)] = []
        let excluded = Set([marker, "README.txt", "index.html", "port.json"])
        for entry in engine.entries where !entry.isDirectory {
            if excluded.contains(entry.name) || entry.name.hasPrefix("Sims2/") { continue }
            appendEntries.append((entry.name, entry, nil))
        }
        appendEntries.append(("index.html", nil, updatedIndexHTML))
        appendEntries.append(("port.json", nil, portData))
        appendEntries.append(("README.txt", nil, readmeData))
        guard Set(appendEntries.map({ $0.0 })).count == appendEntries.count,
              appendEntries.allSatisfy({ isSafePath($0.0) }) else {
            throw PortBuildError.unsupportedBase("engine package contains duplicate or unsafe paths")
        }
        for (name, _, _) in appendEntries where sourceNames.contains(name) {
            throw PortBuildError.collision(name)
        }
        guard appendEntries.contains(where: { $0.0 == "index.html" }),
              appendEntries.contains(where: { $0.0 == "port.json" }),
              appendEntries.contains(where: { $0.0 == "sims2_recomp.wasm" }) else {
            throw PortBuildError.unsupportedBase("required engine files are missing")
        }

        progress("Verified \(source.entries.count) game entries. Root folder: \(root).")
        progress("Appending engine files; existing STORE/DEFLATE game payloads are retained without decompression…")
        let originalSize = source.fileSize
        try writeJournal(fileName: sourceURL.lastPathComponent, originalSize: originalSize)
        let sourceHandle = try FileHandle(forUpdating: sourceURL)
        let engineHandle = try FileHandle(forReadingFrom: engineURL)
        defer { try? sourceHandle.close(); try? engineHandle.close() }
        var newCentral = Data()
        var currentOffset = originalSize
        var completed = 0
        do {
            try sourceHandle.seekToEnd()
            for (name, entry, replacementData) in appendEntries {
                let nameData = Data(name.utf8)
                guard nameData.count <= Int(UInt16.max) else { throw PortBuildError.io("engine path is too long") }
                let size: UInt64
                let crc: UInt32
                if let replacementData {
                    size = UInt64(replacementData.count)
                    crc = crc32(replacementData)
                } else if let entry {
                    guard entry.method == 0, entry.flags & 1 == 0,
                          entry.compressedSize == entry.uncompressedSize,
                          entry.compressedSize <= UInt64(UInt32.max) else {
                        throw PortBuildError.unsupportedBase("\(name) is not a supported STORE entry")
                    }
                    size = entry.uncompressedSize
                    crc = entry.crc32
                } else {
                    throw PortBuildError.io("missing engine entry data")
                }
                guard size <= UInt64(UInt32.max) else { throw PortBuildError.unsupportedBase("\(name) exceeds the 4 GiB per-file STORE limit") }
                let localOffset = currentOffset
                var local = Data()
                local.le(UInt32(0x04034b50)); local.le(UInt16(20)); local.le(UInt16(0))
                local.le(UInt16(0)); local.le(UInt16(0)); local.le(UInt16(0))
                local.le(crc); local.le(UInt32(size)); local.le(UInt32(size))
                local.le(UInt16(nameData.count)); local.le(UInt16(0))
                try sourceHandle.write(contentsOf: local)
                try sourceHandle.write(contentsOf: nameData)
                currentOffset += UInt64(local.count + nameData.count)
                if let replacementData {
                    try sourceHandle.write(contentsOf: replacementData)
                    currentOffset += UInt64(replacementData.count)
                } else if let entry {
                    let header = try ZipArchive.readRange(engineURL, offset: entry.localOffset, count: 30)
                    guard ZipArchive.u32(header, 0) == 0x04034b50 else {
                        throw PortBuildError.invalidZip("bad engine local header for \(name)")
                    }
                    let dataOffset = entry.localOffset + 30 + UInt64(ZipArchive.u16(header, 26)) + UInt64(ZipArchive.u16(header, 28))
                    try engineHandle.seek(toOffset: dataOffset)
                    var remaining = entry.compressedSize
                    var copiedCRC: UInt32 = 0xffffffff
                    while remaining > 0 {
                        let n = Int(min(UInt64(Self.chunkSize), remaining))
                        guard let block = try engineHandle.read(upToCount: n), !block.isEmpty else {
                            throw PortBuildError.io("engine file ended early: \(name)")
                        }
                        try sourceHandle.write(contentsOf: block)
                        copiedCRC = updateCRC(copiedCRC, block)
                        remaining -= UInt64(block.count)
                        currentOffset += UInt64(block.count)
                    }
                    guard (copiedCRC ^ 0xffffffff) == crc else {
                        throw PortBuildError.invalidZip("CRC mismatch while copying engine file \(name)")
                    }
                }
                newCentral.append(makeCentralEntry(name: nameData, crc: crc, size: size, localOffset: localOffset))
                completed += 1
                if completed % 2 == 0 { progress("Appended \(completed)/\(appendEntries.count) engine files…") }
            }
            let cdOffset = currentOffset
            let cd = source.centralDirectory + newCentral
            try sourceHandle.write(contentsOf: cd)
            currentOffset += UInt64(cd.count)
            let zip64EOCDOffset = currentOffset
            var end64 = Data()
            end64.le(UInt32(0x06064b50)); end64.le(UInt64(44))
            end64.le(UInt16(45)); end64.le(UInt16(45))
            end64.le(UInt32(0)); end64.le(UInt32(0))
            let totalCount = UInt64(source.entries.count + appendEntries.count)
            end64.le(totalCount); end64.le(totalCount)
            end64.le(UInt64(cd.count)); end64.le(cdOffset)
            try sourceHandle.write(contentsOf: end64)
            var locator = Data()
            locator.le(UInt32(0x07064b50)); locator.le(UInt32(0))
            locator.le(zip64EOCDOffset); locator.le(UInt32(1))
            try sourceHandle.write(contentsOf: locator)
            var end = Data()
            end.le(UInt32(0x06054b50)); end.le(UInt16(0)); end.le(UInt16(0))
            end.le(UInt16(0xffff)); end.le(UInt16(0xffff))
            end.le(UInt32(0xffffffff)); end.le(UInt32(0xffffffff)); end.le(UInt16(0))
            try sourceHandle.write(contentsOf: end)
            try sourceHandle.synchronize()
            progress("Engine appended. Reopening and validating the ZIP64 package without copying the game payload…")
            let completed = try ZipArchive.open(sourceURL)
            let completedRoot = try verifyAppendedPackage(
                original: source,
                completed: completed,
                expectedRoot: root,
                updatedIndexHTML: updatedIndexHTML,
                appendedNames: appendEntries.map { $0.0 }
            )
            try markJournalCommitted(fileName: sourceURL.lastPathComponent, originalSize: originalSize)
            clearJournal()
            progress("PASS: ZIP64 package reopened; original game payloads remain at their original offsets.")
            return completedRoot
        } catch {
            try? sourceHandle.truncate(atOffset: originalSize)
            try? sourceHandle.synchronize()
            clearJournal()
            throw error
        }
    }

    private static func verifyAppendedPackage(
        original: ZipArchive,
        completed: ZipArchive,
        expectedRoot: String,
        updatedIndexHTML: Data,
        appendedNames: [String]
    ) throws -> String {
        guard completed.entries.count == original.entries.count + appendedNames.count else {
            throw PortBuildError.invalidZip("completed ZIP entry count does not match original plus appended engine entries")
        }
        guard Set(completed.entries.map { $0.name }).count == completed.entries.count else {
            throw PortBuildError.invalidZip("completed ZIP contains duplicate paths")
        }
        let completedByName = Dictionary(uniqueKeysWithValues: completed.entries.map { ($0.name, $0) })

        // The game archive is never recopied: every original member must retain
        // its exact local-header offset, compression method, sizes and CRC.
        for entry in original.entries {
            guard let retained = completedByName[entry.name],
                  retained.localOffset == entry.localOffset,
                  retained.method == entry.method,
                  retained.compressedSize == entry.compressedSize,
                  retained.uncompressedSize == entry.uncompressedSize,
                  retained.crc32 == entry.crc32 else {
                throw PortBuildError.invalidZip("original game entry changed during overlay: \(entry.name)")
            }
        }

        for name in appendedNames {
            guard completedByName[name] != nil else {
                throw PortBuildError.invalidZip("appended engine entry is missing: \(name)")
            }
        }

        let prefix = expectedRoot.isEmpty ? "" : expectedRoot + "/"
        for suffix in required {
            guard completedByName[prefix + suffix] != nil else {
                throw PortBuildError.incompleteGame("completed package is missing game file \(prefix + suffix)")
            }
        }

        guard let portEntry = completedByName["port.json"],
              portEntry.method == 0,
              portEntry.flags & 0x0009 == 0,
              portEntry.compressedSize == portEntry.uncompressedSize,
              let manifest = try JSONSerialization.jsonObject(with: completed.data(for: portEntry)) as? [String: Any],
              let data = manifest["data"] as? [[String: Any]],
              data.count == 1,
              data[0]["kind"] as? String == "pc-folder",
              data[0]["root"] as? String == (expectedRoot.isEmpty ? "." : expectedRoot),
              data[0]["required"] as? [String] == ["Base/TSData/Control/control0.dat"] else {
            throw PortBuildError.unsupportedBase("completed port.json does not match the detected game-folder root")
        }

        guard let indexEntry = completedByName["index.html"],
              try completed.data(for: indexEntry) == updatedIndexHTML else {
            throw PortBuildError.invalidZip("completed package does not contain the updated Nagori launcher")
        }
        guard completedByName["sims2_recomp.wasm"] != nil,
              completedByName["sims2_recomp.js"] != nil else {
            throw PortBuildError.unsupportedBase("completed package is missing the Sims 2 WebAssembly engine")
        }

        return expectedRoot.isEmpty ? "." : expectedRoot
    }

    private static func repairExistingPackage(
        sourceURL: URL,
        source: ZipArchive,
        updatedIndexHTML: Data,
        progress: @escaping (String) -> Void
    ) throws -> String {
        guard source.entries.count > 1000 else {
            throw PortBuildError.incompleteGame("existing port package has too few entries")
        }
        guard Set(source.entries.map({ $0.name })).count == source.entries.count else {
            throw PortBuildError.incompleteGame("existing port package contains duplicate paths")
        }
        let unsupportedCompression = source.entries.filter { !$0.isDirectory && $0.method != 0 && $0.method != 8 }
        guard unsupportedCompression.isEmpty, source.entries.allSatisfy({ $0.flags & 0x2041 == 0 }) else {
            throw PortBuildError.unsupportedBase("existing package contains encrypted entries or compression other than STORE/DEFLATE")
        }

        let found = try required.map { suffix -> ZipEntry in
            let matches = source.entries.filter {
                $0.name.caseInsensitiveCompare(suffix) == .orderedSame ||
                $0.name.lowercased().hasSuffix("/" + suffix.lowercased())
            }
            guard matches.count == 1, let entry = matches.first else {
                throw PortBuildError.incompleteGame("expected exactly one " + suffix + "; found " + String(matches.count))
            }
            return entry
        }
        let roots = Set(zip(found, required).map { pair -> String in
            let prefix = String(pair.0.name.dropLast(pair.1.count))
            return prefix.hasSuffix("/") ? String(prefix.dropLast()) : prefix
        })
        guard roots.count == 1, let detectedRoot = roots.first,
              !detectedRoot.contains(".."), !detectedRoot.hasPrefix("/"),
              !detectedRoot.contains("\\") else {
            throw PortBuildError.incompleteGame("the game-data files do not share one safe root")
        }

        let engineAnchors = Set(["index.html", "port.json", "sims2_recomp.wasm", "sims2_recomp.js"])
        guard let engineStart = source.entries
            .filter({ engineAnchors.contains($0.name) })
            .map({ $0.localOffset })
            .min() else {
            throw PortBuildError.unsupportedBase("could not identify where the appended Nagori runtime begins")
        }
        let gameEntries = source.entries.filter { $0.localOffset < engineStart }
        guard found.allSatisfy({ $0.localOffset < engineStart }) else {
            throw PortBuildError.incompleteGame("one or more required Sims 2 files are not inside the game-data portion of the ZIP")
        }

        var renamedPaths: [UInt64: String] = [:]
        if detectedRoot != "Sims2" {
            if detectedRoot.isEmpty {
                for entry in gameEntries {
                    guard !entry.name.hasPrefix("Sims2/") else {
                        throw PortBuildError.incompleteGame("the archive mixes root-level files with an existing Sims2/ folder")
                    }
                    renamedPaths[entry.localOffset] = "Sims2/" + entry.name
                }
            } else {
                let oldPrefix = detectedRoot + "/"
                for entry in gameEntries {
                    if entry.name.hasPrefix(oldPrefix) {
                        let relative = String(entry.name.dropFirst(oldPrefix.count))
                        renamedPaths[entry.localOffset] = "Sims2/" + relative
                    } else if entry.name.hasPrefix("Sims2/") {
                        throw PortBuildError.incompleteGame("the archive mixes the detected game root with an existing Sims2/ folder")
                    }
                    // Files outside the detected game folder (for example __MACOSX metadata)
                    // remain outside the PC-folder root and are not mounted by Nagori.
                }
            }
        }

        guard let portEntry = source.entries.first(where: { $0.name == "port.json" }),
              portEntry.method == 0, portEntry.flags & 0x0009 == 0,
              portEntry.uncompressedSize == portEntry.compressedSize else {
            throw PortBuildError.unsupportedBase("existing package has no editable STORE-format port.json")
        }
        let originalManifestData = try source.data(for: portEntry)
        guard var manifest = try JSONSerialization.jsonObject(with: originalManifestData) as? [String: Any],
              var data = manifest["data"] as? [[String: Any]], data.count == 1,
              data[0]["kind"] as? String == "pc-folder" else {
            throw PortBuildError.unsupportedBase("port.json does not match the expected PC-folder manifest")
        }
        data[0]["root"] = "Sims2"
        data[0]["required"] = required
        manifest["data"] = data
        let manifestData = try JSONSerialization.data(withJSONObject: manifest, options: [.sortedKeys])

        let readme = """
        THE SIMS 2: LEGACY COLLECTION — NAGORI PORT PACKAGE

        This package contains the complete game-data tree beneath Sims2/.
        port.json declares data.root as Sims2 and lists the three required
        Legacy Collection bootstrap files relative to that folder.

        The launcher expects Nagori to expose the PC-folder data through
        /disc-files/. Successful ZIP construction does not by itself prove
        import or gameplay on a device.
        """
        var replacements = [
            "port.json": manifestData,
            "index.html": updatedIndexHTML
        ]
        if source.entries.contains(where: { $0.name == "README.txt" }) {
            replacements["README.txt"] = Data(readme.utf8)
        }
        progress("Verified the game tree. Rebuilding entries beneath Sims2/ with a bounded-memory stream…")
        try ZipPackageRepacker.rebuild(
            sourceURL: sourceURL,
            source: source,
            renamedPaths: renamedPaths,
            replacements: replacements,
            requiredPaths: required.map { "Sims2/" + $0 },
            progress: progress
        )
        return "Sims2"
    }

    private static func journalURL() throws -> URL {
        let directory = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                                    appropriateFor: nil, create: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        return directory.appendingPathComponent("zip-overlay-recovery.json")
    }

    private static func writeJournal(fileName: String, originalSize: UInt64) throws {
        let object: [String: Any] = ["fileName": fileName, "originalSize": originalSize, "state": "writing"]
        let data = try JSONSerialization.data(withJSONObject: object)
        try data.write(to: journalURL(), options: .atomic)
    }

    private static func markJournalCommitted(fileName: String, originalSize: UInt64) throws {
        let object: [String: Any] = ["fileName": fileName, "originalSize": originalSize, "state": "committed"]
        let data = try JSONSerialization.data(withJSONObject: object)
        try data.write(to: journalURL(), options: .atomic)
    }

    private static func clearJournal() {
        if let url = try? journalURL() { try? FileManager.default.removeItem(at: url) }
    }

    private static func recoverInterruptedWrite(for sourceURL: URL) throws {
        let journal = try journalURL()
        guard let data = try? Data(contentsOf: journal),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              object["fileName"] as? String == sourceURL.lastPathComponent,
              let number = object["originalSize"] as? NSNumber else { return }
        if object["state"] as? String == "committed" { clearJournal(); return }
        let originalSize = number.uint64Value
        let attrs = try FileManager.default.attributesOfItem(atPath: sourceURL.path)
        let currentSize = (attrs[.size] as? NSNumber)?.uint64Value ?? 0
        if currentSize > originalSize {
            let handle = try FileHandle(forUpdating: sourceURL)
            try handle.truncate(atOffset: originalSize)
            try handle.synchronize()
            try handle.close()
        }
        clearJournal()
    }

    private static let crcTable: [UInt32] = (0..<256).map { value in
        var c = UInt32(value)
        for _ in 0..<8 { c = (c & 1) != 0 ? (c >> 1) ^ 0xedb88320 : c >> 1 }
        return c
    }

    private static func updateCRC(_ current: UInt32, _ data: Data) -> UInt32 {
        var crc = current
        for byte in data {
            let index = Int((crc ^ UInt32(byte)) & 0xff)
            crc = (crc >> 8) ^ crcTable[index]
        }
        return crc
    }

    private static func isSafePath(_ path: String) -> Bool {
        let normalized = path.replacingOccurrences(of: "\\", with: "/")
        return !normalized.hasPrefix("/") &&
            !normalized.split(separator: "/", omittingEmptySubsequences: false).contains("..")
    }

    private static func makeCentralEntry(name: Data, crc: UInt32, size: UInt64, localOffset: UInt64) -> Data {
        var d = Data()
        d.le(UInt32(0x02014b50)); d.le(UInt16(0x0314)); d.le(UInt16(45))
        d.le(UInt16(0)); d.le(UInt16(0)); d.le(UInt16(0)); d.le(UInt16(0))
        d.le(crc); d.le(UInt32(size)); d.le(UInt32(size))
        d.le(UInt16(name.count)); d.le(UInt16(12)); d.le(UInt16(0))
        d.le(UInt16(0)); d.le(UInt16(0)); d.le(UInt32(0))
        d.le(UInt32(0xffffffff))
        d.append(name)
        d.le(UInt16(0x0001)); d.le(UInt16(8)); d.le(localOffset)
        return d
    }

    private static func crc32(_ data: Data) -> UInt32 {
        var crc: UInt32 = 0xffffffff
        for byte in data {
            crc ^= UInt32(byte)
            for _ in 0..<8 { crc = (crc & 1) != 0 ? (crc >> 1) ^ 0xedb88320 : crc >> 1 }
        }
        return crc ^ 0xffffffff
    }
}
