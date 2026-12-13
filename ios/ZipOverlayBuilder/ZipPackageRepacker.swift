import Foundation

/// Rebuilds the ZIP directory tree without decompressing game files.
/// File payloads are copied in bounded chunks; the source remains intact until
/// the new archive has been parsed and its manifest/path contract verified.
enum ZipPackageRepacker {
    private static let chunkSize = 4 * 1024 * 1024
    private static let zip32Limit = UInt64(UInt32.max)

    static func rebuild(
        sourceURL: URL,
        source: ZipArchive,
        renamedPaths: [UInt64: String],
        replacements: [String: Data],
        requiredPaths: [String],
        progress: @escaping (String) -> Void
    ) throws {
        guard source.entries.count > 0 else {
            throw PortBuildError.invalidZip("archive has no entries")
        }
        let unsupportedEntries = source.entries.filter {
            (!$0.isDirectory && $0.method != 0 && $0.method != 8) || ($0.flags & 0x2041 != 0)
        }
        guard unsupportedEntries.isEmpty else {
            throw PortBuildError.unsupportedBase("\(unsupportedEntries.count) entries use encryption or unsupported compression; STORE and DEFLATE are supported")
        }
        guard Set(source.entries.map({ $0.localOffset })).count == source.entries.count else {
            throw PortBuildError.invalidZip("multiple directory entries point to the same local ZIP record")
        }

        // Ask iOS for a replacement staging directory on the same volume as
        // the selected document. Creating an arbitrary sibling beside a Files
        // provider document is not permitted by every provider.
        let replacementDirectory: URL
        do {
            replacementDirectory = try FileManager.default.url(
                for: .itemReplacementDirectory,
                in: .userDomainMask,
                appropriateFor: sourceURL,
                create: true
            )
        } catch {
            throw PortBuildError.io(
                "iOS could not create same-volume temporary replacement storage for this location. In Files, copy the game ZIP to an available local folder (for example, On My iPhone) and select that copy. Details: \(error.localizedDescription)"
            )
        }
        let tempURL = replacementDirectory
            .appendingPathComponent("Sims2-\(UUID().uuidString).rebuild.zip")
        defer {
            if FileManager.default.fileExists(atPath: tempURL.path) {
                try? FileManager.default.removeItem(at: tempURL)
            }
            try? FileManager.default.removeItem(at: replacementDirectory)
        }

        let estimated = source.fileSize + 64 * 1024 * 1024
        if let attrs = try? FileManager.default.attributesOfFileSystem(forPath: sourceURL.deletingLastPathComponent().path),
           let free = (attrs[.systemFreeSize] as? NSNumber)?.uint64Value,
           free < estimated {
            throw PortBuildError.io(
                "Safe streaming rebuild needs about \(formatBytes(estimated)) of temporary free storage; this location reports \(formatBytes(free)) available. The selected ZIP has not been changed."
            )
        }

        guard FileManager.default.createFile(atPath: tempURL.path, contents: nil) else {
            throw PortBuildError.io("could not create a temporary ZIP beside the selected package")
        }

        let input = try FileHandle(forReadingFrom: sourceURL)
        let output = try FileHandle(forWritingTo: tempURL)
        defer { try? input.close(); try? output.close() }

        let entriesByName = Dictionary(uniqueKeysWithValues: source.entries.map { ($0.name, $0) })
        let entriesByOffset = Dictionary(uniqueKeysWithValues: source.entries.map { ($0.localOffset, $0) })
        let sortedEntries = source.entries.sorted { $0.localOffset < $1.localOffset }
        var newLocalOffsets: [UInt64: UInt64] = [:]
        newLocalOffsets.reserveCapacity(source.entries.count)
        var outputOffset: UInt64 = 0

        for (index, entry) in sortedEntries.enumerated() {
            guard let entryByName = entriesByOffset[entry.localOffset], entryByName.name == entry.name else {
                throw PortBuildError.invalidZip("entry index changed while preparing the rebuild")
            }
            let localHeader = try ZipArchive.readRange(sourceURL, offset: entry.localOffset, count: 30)
            guard ZipArchive.u32(localHeader, 0) == 0x04034b50 else {
                throw PortBuildError.invalidZip("bad local header for \(entry.name)")
            }
            let oldNameLength = Int(ZipArchive.u16(localHeader, 26))
            let extraLength = Int(ZipArchive.u16(localHeader, 28))
            let oldNameData = try ZipArchive.readRange(sourceURL, offset: entry.localOffset + 30, count: oldNameLength)
            guard oldNameData == Data(entry.name.utf8) else {
                throw PortBuildError.invalidZip("local and central file names differ for \(entry.name)")
            }
            let localExtra = try ZipArchive.readRange(
                sourceURL,
                offset: entry.localOffset + 30 + UInt64(oldNameLength),
                count: extraLength
            )
            let newName = renamedPaths[entry.localOffset] ?? entry.name
            let newNameData = Data(newName.utf8)
            guard !newNameData.isEmpty, newNameData.count <= Int(UInt16.max) else {
                throw PortBuildError.invalidZip("rewritten path is empty or too long: \(newName)")
            }
            guard isSafePath(newName) else {
                throw PortBuildError.invalidZip("rewritten path is unsafe: \(newName)")
            }

            let replacement = replacements[entry.name]
            let payloadSize = UInt64(replacement?.count ?? Int(entry.compressedSize))
            guard replacement == nil || payloadSize < zip32Limit else {
                throw PortBuildError.unsupportedBase("replacement file is too large for the current local-header layout")
            }
            if replacement == nil && entry.method != 0 && entry.method != 8 {
                throw PortBuildError.unsupportedBase("\(entry.name) uses unsupported ZIP compression method \(entry.method)")
            }

            let newLocalOffset = outputOffset
            newLocalOffsets[entry.localOffset] = newLocalOffset
            var header = localHeader
            header.setLE(UInt16(newNameData.count), at: 26)

            if let replacement {
                let crc = crc32(replacement)
                let oldCompressed = ZipArchive.u32(localHeader, 18)
                let oldUncompressed = ZipArchive.u32(localHeader, 22)
                guard oldCompressed != UInt32.max, oldUncompressed != UInt32.max else {
                    throw PortBuildError.unsupportedBase("cannot resize ZIP64 replacement entry \(entry.name)")
                }
                var flags = ZipArchive.u16(localHeader, 6)
                flags &= ~UInt16(0x000E)
                header.setLE(flags, at: 6)
                // Replacement payloads are written uncompressed, regardless of
                // the original entry's method. Keep local and central headers aligned.
                header.setLE(UInt16(0), at: 8)
                header.setLE(crc, at: 14)
                header.setLE(UInt32(replacement.count), at: 18)
                header.setLE(UInt32(replacement.count), at: 22)
            }

            try output.write(contentsOf: header)
            try output.write(contentsOf: newNameData)
            try output.write(contentsOf: localExtra)
            outputOffset += UInt64(header.count + newNameData.count + localExtra.count)

            if let replacement {
                try output.write(contentsOf: replacement)
                outputOffset += UInt64(replacement.count)
            } else {
                let dataOffset = entry.localOffset + 30 + UInt64(oldNameLength + extraLength)
                try copyRange(
                    input: input,
                    output: output,
                    sourceOffset: dataOffset,
                    length: entry.compressedSize,
                    outputOffset: outputOffset
                )
                outputOffset += entry.compressedSize

                if entry.flags & 0x0008 != 0 {
                    let descriptorOffset = dataOffset + entry.compressedSize
                    let descriptor = try readDataDescriptor(
                        sourceURL: sourceURL,
                        offset: descriptorOffset,
                        entry: entry,
                        localHeader: localHeader
                    )
                    try output.write(contentsOf: descriptor)
                    outputOffset += UInt64(descriptor.count)
                }
            }

            if (index + 1) % 250 == 0 || index + 1 == sortedEntries.count {
                progress("Rebuilding ZIP records: \(index + 1)/\(sortedEntries.count) files; game data is streamed, not loaded into RAM.")
            }
        }

        guard newLocalOffsets.count == source.entries.count else {
            throw PortBuildError.invalidZip("not all local ZIP records were copied")
        }

        var newCentral = Data()
        newCentral.reserveCapacity(source.centralDirectory.count + renamedPaths.values.reduce(0) { $0 + max(0, $1.utf8.count - 1) })
        var position = 0
        var centralCount = 0
        while position + 46 <= source.centralDirectory.count {
            let oldCentral = source.centralDirectory
            guard ZipArchive.u32(oldCentral, position) == 0x02014b50 else { break }
            let oldNameLength = Int(ZipArchive.u16(oldCentral, position + 28))
            let oldExtraLength = Int(ZipArchive.u16(oldCentral, position + 30))
            let commentLength = Int(ZipArchive.u16(oldCentral, position + 32))
            let nameStart = position + 46
            let nameEnd = nameStart + oldNameLength
            let extraEnd = nameEnd + oldExtraLength
            let end = extraEnd + commentLength
            guard end <= oldCentral.count else {
                throw PortBuildError.invalidZip("truncated central-directory entry during rebuild")
            }

            guard let oldName = String(data: oldCentral.subdata(in: nameStart..<nameEnd), encoding: .utf8),
                  let entry = entriesByName[oldName],
                  let newLocalOffset = newLocalOffsets[entry.localOffset] else {
                throw PortBuildError.invalidZip("central-directory entry has no matching local record")
            }

            let newName = renamedPaths[entry.localOffset] ?? oldName
            let newNameData = Data(newName.utf8)
            var fixed = oldCentral.subdata(in: position..<(position + 46))
            var extra = oldCentral.subdata(in: nameEnd..<extraEnd)
            let comment = oldCentral.subdata(in: extraEnd..<end)
            let replacement = replacements[oldName]

            let oldFlags = ZipArchive.u16(fixed, 8)
            let oldUncompressed32 = ZipArchive.u32(fixed, 24)
            let oldCompressed32 = ZipArchive.u32(fixed, 20)
            let oldOffset32 = ZipArchive.u32(fixed, 42)

            if let replacement {
                let size = UInt64(replacement.count)
                guard size < zip32Limit else {
                    throw PortBuildError.unsupportedBase("replacement file is too large: \(oldName)")
                }
                fixed.setLE(crc32(replacement), at: 16)
                fixed.setLE(UInt16(0), at: 10)
                fixed.setLE(UInt32(size), at: 20)
                fixed.setLE(UInt32(size), at: 24)
                fixed.setLE(oldFlags & ~UInt16(0x000E), at: 8)
            }

            let (updatedExtra, rawOffset) = try updateZip64Extra(
                extra,
                uncompressed32: oldUncompressed32,
                compressed32: oldCompressed32,
                offset32: oldOffset32,
                newOffset: newLocalOffset
            )
            extra = updatedExtra
            guard newNameData.count <= Int(UInt16.max), extra.count <= Int(UInt16.max) else {
                throw PortBuildError.invalidZip("central-directory name or extra field exceeds ZIP limits")
            }
            fixed.setLE(UInt16(newNameData.count), at: 28)
            fixed.setLE(UInt16(extra.count), at: 30)
            fixed.setLE(rawOffset, at: 42)

            newCentral.append(fixed)
            newCentral.append(newNameData)
            newCentral.append(extra)
            newCentral.append(comment)
            position = end
            centralCount += 1
        }
        guard centralCount == source.entries.count, position == source.centralDirectory.count else {
            throw PortBuildError.invalidZip("central-directory entry count changed during rebuild")
        }

        let cdOffset = outputOffset
        try output.write(contentsOf: newCentral)
        outputOffset += UInt64(newCentral.count)
        let zip64EndOffset = outputOffset

        var end64 = Data()
        end64.appendLE(UInt32(0x06064b50))
        end64.appendLE(UInt64(44))
        end64.appendLE(UInt16(45))
        end64.appendLE(UInt16(45))
        end64.appendLE(UInt32(0))
        end64.appendLE(UInt32(0))
        end64.appendLE(UInt64(source.entries.count))
        end64.appendLE(UInt64(source.entries.count))
        end64.appendLE(UInt64(newCentral.count))
        end64.appendLE(cdOffset)
        try output.write(contentsOf: end64)
        outputOffset += UInt64(end64.count)

        var locator = Data()
        locator.appendLE(UInt32(0x07064b50))
        locator.appendLE(UInt32(0))
        locator.appendLE(zip64EndOffset)
        locator.appendLE(UInt32(1))
        try output.write(contentsOf: locator)
        outputOffset += UInt64(locator.count)

        let archiveComment = try readArchiveComment(sourceURL: sourceURL, fileSize: source.fileSize)
        guard archiveComment.count <= Int(UInt16.max) else {
            throw PortBuildError.invalidZip("ZIP archive comment is too long")
        }
        var end = Data()
        end.appendLE(UInt32(0x06054b50))
        end.appendLE(UInt16(0))
        end.appendLE(UInt16(0))
        end.appendLE(UInt16(0xffff))
        end.appendLE(UInt16(0xffff))
        end.appendLE(UInt32(0xffffffff))
        end.appendLE(UInt32(0xffffffff))
        end.appendLE(UInt16(archiveComment.count))
        end.append(archiveComment)
        try output.write(contentsOf: end)
        outputOffset += UInt64(end.count)

        try output.synchronize()
        try output.close()
        try input.close()

        let rebuilt = try ZipArchive.open(tempURL)
        guard rebuilt.entries.count == source.entries.count else {
            throw PortBuildError.invalidZip("rebuilt archive entry count does not match the source")
        }
        let rebuiltNames = Set(rebuilt.entries.map { $0.name })
        for path in requiredPaths {
            guard rebuiltNames.contains(path) else {
                throw PortBuildError.incompleteGame("rebuilt archive is missing required path \(path)")
            }
        }
        guard let port = rebuilt.entries.first(where: { $0.name == "port.json" }) else {
            throw PortBuildError.unsupportedBase("rebuilt archive is missing port.json")
        }
        let portBytes = try rebuilt.data(for: port)
        let manifestRequiredPaths = requiredPaths.compactMap { path -> String? in
            path.hasPrefix("Sims2/") ? String(path.dropFirst("Sims2/".count)) : nil
        }
        guard manifestRequiredPaths.count == requiredPaths.count,
              let manifest = try JSONSerialization.jsonObject(with: portBytes) as? [String: Any],
              let data = manifest["data"] as? [[String: Any]],
              data.first?["root"] as? String == "Sims2",
              data.first?["required"] as? [String] == manifestRequiredPaths else {
            throw PortBuildError.unsupportedBase("rebuilt manifest does not match the Sims2 folder contract")
        }
        if let indexEntry = rebuilt.entries.first(where: { $0.name == "index.html" }),
           let expectedIndex = replacements["index.html"] {
            guard try rebuilt.data(for: indexEntry) == expectedIndex else {
                throw PortBuildError.invalidZip("rebuilt index.html did not match the replacement loader")
            }
        }

        try replaceOriginal(sourceURL: sourceURL, with: tempURL)
        progress("PASS: rebuilt ZIP verified. Game data is under Sims2/ and the original path has been replaced.")
    }

    private static func copyRange(
        input: FileHandle,
        output: FileHandle,
        sourceOffset: UInt64,
        length: UInt64,
        outputOffset: UInt64
    ) throws {
        try input.seek(toOffset: sourceOffset)
        try output.seek(toOffset: outputOffset)
        var remaining = length
        while remaining > 0 {
            let amount = Int(min(UInt64(chunkSize), remaining))
            guard let block = try input.read(upToCount: amount), !block.isEmpty else {
                throw PortBuildError.io("source ZIP ended while streaming an entry")
            }
            try output.write(contentsOf: block)
            remaining -= UInt64(block.count)
        }
    }

    private static func readDataDescriptor(
        sourceURL: URL,
        offset: UInt64,
        entry: ZipEntry,
        localHeader: Data
    ) throws -> Data {
        let preferredZip64 = ZipArchive.u32(localHeader, 18) == UInt32.max ||
                             ZipArchive.u32(localHeader, 22) == UInt32.max ||
                             entry.compressedSize > zip32Limit ||
                             entry.uncompressedSize > zip32Limit
        let first = try ZipArchive.readRange(sourceURL, offset: offset, count: 4)
        let signaturePresent = ZipArchive.u32(first, 0) == 0x08074b50
        let signatureVariants = signaturePresent ? [true, false] : [false]
        let sizeVariants = preferredZip64 ? [true, false] : [false, true]

        for hasSignature in signatureVariants {
            for zip64 in sizeVariants {
                let start = hasSignature ? 4 : 0
                let bodyLength = 4 + (zip64 ? 16 : 8)
                let length = start + bodyLength
                guard let data = try? ZipArchive.readRange(sourceURL, offset: offset, count: length),
                      ZipArchive.u32(data, start) == entry.crc32 else {
                    continue
                }
                let compressed = zip64
                    ? ZipArchive.u64(data, start + 4)
                    : UInt64(ZipArchive.u32(data, start + 4))
                let uncompressed = zip64
                    ? ZipArchive.u64(data, start + 12)
                    : UInt64(ZipArchive.u32(data, start + 8))
                if compressed == entry.compressedSize && uncompressed == entry.uncompressedSize {
                    return data
                }
            }
        }
        throw PortBuildError.invalidZip("data descriptor does not match \(entry.name)")
    }

    private static func updateZip64Extra(
        _ original: Data,
        uncompressed32: UInt32,
        compressed32: UInt32,
        offset32: UInt32,
        newOffset: UInt64
    ) throws -> (Data, UInt32) {
        var extra = original
        var zip64Start: Int?
        var zip64Length = 0
        var p = 0
        while p + 4 <= extra.count {
            let tag = read16(extra, p)
            let length = Int(read16(extra, p + 2))
            guard p + 4 + length <= extra.count else {
                throw PortBuildError.invalidZip("malformed central ZIP extra field")
            }
            if tag == 0x0001 {
                zip64Start = p
                zip64Length = length
                break
            }
            p += 4 + length
        }

        let needsUncompressed = uncompressed32 == UInt32.max
        let needsCompressed = compressed32 == UInt32.max
        if offset32 == UInt32.max {
            guard let start = zip64Start else {
                throw PortBuildError.invalidZip("ZIP64 local offset is missing its extra field")
            }
            var valueOffset = start + 4
            if needsUncompressed { valueOffset += 8 }
            if needsCompressed { valueOffset += 8 }
            guard valueOffset + 8 <= start + 4 + zip64Length else {
                throw PortBuildError.invalidZip("ZIP64 local offset value is truncated")
            }
            extra.setLE(newOffset, at: valueOffset)
            return (extra, UInt32.max)
        }

        if newOffset <= zip32Limit {
            return (extra, UInt32(newOffset))
        }

        if let start = zip64Start {
            let insertAt = start + 4 + zip64Length
            var addition = Data()
            addition.appendLE(newOffset)
            extra.insert(contentsOf: addition, at: insertAt)
            extra.setLE(UInt16(zip64Length + 8), at: start + 2)
        } else {
            var field = Data()
            field.appendLE(UInt16(0x0001))
            field.appendLE(UInt16(8))
            field.appendLE(newOffset)
            extra.append(field)
        }
        return (extra, UInt32.max)
    }

    private static func readArchiveComment(sourceURL: URL, fileSize: UInt64) throws -> Data {
        let tailCount = Int(min(fileSize, 65_557))
        let tail = try ZipArchive.readRange(sourceURL, offset: fileSize - UInt64(tailCount), count: tailCount)
        guard let eocd = ZipArchive.findSignature(Data([0x50, 0x4b, 0x05, 0x06]), in: tail),
              eocd + 22 <= tail.count else {
            throw PortBuildError.invalidZip("cannot find ZIP end record while rebuilding")
        }
        let length = Int(ZipArchive.u16(tail, eocd + 20))
        guard eocd + 22 + length == tail.count else {
            throw PortBuildError.invalidZip("ZIP comment bounds are invalid")
        }
        return tail.subdata(in: (eocd + 22)..<(eocd + 22 + length))
    }

    private static func replaceOriginal(sourceURL: URL, with tempURL: URL) throws {
        do {
            // tempURL lives in FileManager's same-volume item-replacement
            // directory, so replacement remains a single coordinated operation.
            _ = try FileManager.default.replaceItemAt(sourceURL, withItemAt: tempURL)
        } catch {
            // Do not fall back to moving/renaming sibling files beside the
            // provider document. Some Files providers forbid that operation.
            // replaceItemAt is the no-data-loss primitive; on failure the
            // original remains the authoritative copy.
            throw PortBuildError.io(
                "iOS could not replace the selected ZIP through its Files provider. The original archive was not deliberately moved or deleted. Try a copy under On My iPhone. Details: \(error.localizedDescription)"
            )
        }
    }

    private static func isSafePath(_ path: String) -> Bool {
        let normalized = path.replacingOccurrences(of: "\\", with: "/")
        return !normalized.hasPrefix("/") &&
            !normalized.split(separator: "/", omittingEmptySubsequences: false).contains("..")
    }

    private static func crc32(_ data: Data) -> UInt32 {
        var crc: UInt32 = 0xffffffff
        for byte in data {
            crc ^= UInt32(byte)
            for _ in 0..<8 {
                crc = (crc & 1) != 0 ? (crc >> 1) ^ 0xedb88320 : crc >> 1
            }
        }
        return crc ^ 0xffffffff
    }

    private static func read16(_ data: Data, _ offset: Int) -> UInt16 {
        UInt16(data[offset]) | (UInt16(data[offset + 1]) << 8)
    }

    private static func formatBytes(_ bytes: UInt64) -> String {
        let gb = Double(bytes) / 1_073_741_824
        return String(format: "%.2f GiB", gb)
    }
}

private extension Data {
    mutating func setLE<T: FixedWidthInteger>(_ value: T, at offset: Int) {
        var v = value.littleEndian
        Swift.withUnsafeBytes(of: &v) {
            replaceSubrange(offset..<(offset + MemoryLayout<T>.size), with: $0)
        }
    }

    mutating func appendLE<T: FixedWidthInteger>(_ value: T) {
        var v = value.littleEndian
        Swift.withUnsafeBytes(of: &v) { append(contentsOf: $0) }
    }
}
