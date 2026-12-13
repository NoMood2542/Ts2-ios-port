/* Browser-side ZIP64 Nagori package builder.
 * Payloads are copied in bounded chunks; game members are never inflated.
 * Experimental output transport uses a service-worker-backed download stream.
 */
(function (root) {
  'use strict';
  const CHUNK = 4 * 1024 * 1024;
  const REQUIRED = [
    'Base/TSData/Control/control0.dat',
    'EP9/TSBin/Sims2EP9.exe',
    'EP9/TSBin/ijl15.dll'
  ];
  const MARKER = 'Sims2/Base/TSData/Control/control0.dat';
  const enc = new TextEncoder();
  const dec = new TextDecoder('utf-8', { fatal: true });
  const u16 = (b, p) => new DataView(b.buffer, b.byteOffset, b.byteLength).getUint16(p, true);
  const u32 = (b, p) => new DataView(b.buffer, b.byteOffset, b.byteLength).getUint32(p, true);
  const u64 = (b, p) => {
    const n = new DataView(b.buffer, b.byteOffset, b.byteLength).getBigUint64(p, true);
    if (n > BigInt(Number.MAX_SAFE_INTEGER)) throw Error('ZIP64 offset exceeds this browser safe integer limit');
    return Number(n);
  };
  function put16(v) { const b = new Uint8Array(2); new DataView(b.buffer).setUint16(0, v, true); return b; }
  function put32(v) { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, v, true); return b; }
  function put64(v) { const b = new Uint8Array(8); new DataView(b.buffer).setBigUint64(0, BigInt(v), true); return b; }
  function join(parts) {
    const n = parts.reduce((a, b) => a + b.length, 0), out = new Uint8Array(n);
    let p = 0; for (const b of parts) { out.set(b, p); p += b.length; } return out;
  }
  function safePath(path) {
    const p = String(path).replace(/\\/g, '/').replace(/\/$/, '');
    return !!p && !p.startsWith('/') && !/^[A-Za-z]:/.test(p) &&
      !p.split('/').some(x => x === '..' || x === '.' || x === '');
  }
  async function read(file, offset, length) {
    if (offset < 0 || length < 0 || offset + length > file.size) throw Error('ZIP read outside file bounds');
    const blob = file.slice(offset, offset + length);
    try {
      return new Uint8Array(await blob.arrayBuffer());
    } catch (arrayBufferError) {
      // iOS Safari can fail Blob.arrayBuffer() on file-picker-backed Files.
      // Use the older FileReader path as a compatibility fallback.
      if (typeof FileReader === 'undefined') throw arrayBufferError;
      try {
        const buffer = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () => reject(reader.error || Error('FileReader read failed'));
          reader.onabort = () => reject(Error('FileReader read aborted'));
          reader.readAsArrayBuffer(blob);
        });
        return new Uint8Array(buffer);
      } catch (fileReaderError) {
        const a = arrayBufferError && arrayBufferError.message ? arrayBufferError.message : String(arrayBufferError);
        const b = fileReaderError && fileReaderError.message ? fileReaderError.message : String(fileReaderError);
        throw Error('Blob.arrayBuffer failed (' + a + '); FileReader fallback failed (' + b + ')');
      }
    }
  }
  async function readRangeWithRetry(file, offset, length) {
    // iOS Files-backed Safari can reject tiny Blob slices even when the surrounding
    // file region is readable. Retry with a coalesced 4 MiB-aligned window and
    // return only the requested subrange instead of repeating the same tiny read.
    let lastError;
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const bytes = await read(file, offset, length);
        if (bytes.byteLength !== length) throw Error('Short range read: expected ' + length + ' bytes, received ' + bytes.byteLength);
        return bytes;
      } catch (error) {
        lastError = error;
        if (attempt < 2) {
          try {
            const windowStart = Math.floor(offset / CHUNK) * CHUNK;
            const windowEnd = Math.min(file.size, Math.max(offset + length, windowStart + CHUNK));
            const window = await read(file, windowStart, windowEnd - windowStart);
            const from = offset - windowStart, to = from + length;
            if (to > window.byteLength) throw Error('Coalesced range returned fewer bytes than requested.');
            return window.subarray(from, to);
          } catch (windowError) {
            lastError = windowError;
          }
          await new Promise(resolve => setTimeout(resolve, 250 * (attempt + 1)));
        }
      }
    }
    throw Error('Range read failed after 3 attempts at byte ' + offset +
      ' (' + length + ' bytes): ' + (lastError && lastError.message ? lastError.message : String(lastError)));
  }
  function extraFields(bytes) {
    const out = []; let p = 0;
    while (p + 4 <= bytes.length) {
      const tag = u16(bytes, p), n = u16(bytes, p + 2);
      if (p + 4 + n > bytes.length) throw Error('Malformed ZIP extra field');
      out.push({ tag, data: bytes.slice(p + 4, p + 4 + n) }); p += 4 + n;
    }
    if (p !== bytes.length) throw Error('Truncated ZIP extra field');
    return out;
  }
  function createSequentialReader(file) {
    if (!file || typeof file.slice !== 'function') throw Error('This browser does not support sliced file streams.');
    // WebKit has had failures when creating a single ReadableStream over multi-gigabyte Files.
    // Keep each stream window bounded, while preserving one forward-only logical reader.
    const WINDOW = 256 * 1024 * 1024;
    let windowStart = 0, windowEnd = 0, reader = null;
    let chunk = new Uint8Array(0), at = 0, position = 0, ended = false;
    async function openNextWindow() {
      if (reader) {
        try { await reader.cancel(); } catch (_) {}
        reader = null;
      }
      if (windowStart >= file.size) {
        ended = true;
        chunk = new Uint8Array(0);
        at = 0;
        return false;
      }
      windowEnd = Math.min(file.size, windowStart + WINDOW);
      const blob = file.slice(windowStart, windowEnd);
      if (typeof blob.stream !== 'function') throw Error('This browser does not support Blob.stream() for sliced files.');
      reader = blob.stream().getReader();
      chunk = new Uint8Array(0);
      at = 0;
      return true;
    }
    async function ensureBytes() {
      while (at >= chunk.length) {
        if (ended) return false;
        if (!reader && !await openNextWindow()) return false;
        const result = await reader.read();
        if (result.done) {
          windowStart = windowEnd;
          reader = null;
          if (windowStart >= file.size) {
            ended = true;
            chunk = new Uint8Array(0);
            at = 0;
            return false;
          }
          await openNextWindow();
          continue;
        }
        chunk = result.value instanceof Uint8Array ? result.value : new Uint8Array(result.value);
        at = 0;
      }
      return true;
    }
    async function skipTo(target) {
      if (!Number.isSafeInteger(target) || target < position) throw Error('Sequential ZIP reader cannot seek backwards from ' + position + ' to ' + target);
      let remaining = target - position;
      while (remaining > 0) {
        if (!await ensureBytes()) throw Error('Unexpected end of sliced source stream while skipping at byte ' + position);
        const n = Math.min(remaining, chunk.length - at);
        at += n;
        position += n;
        remaining -= n;
      }
    }
    async function readExact(length) {
      if (!Number.isSafeInteger(length) || length < 0) throw Error('Invalid sequential read length');
      const out = new Uint8Array(length);
      let written = 0;
      while (written < length) {
        if (!await ensureBytes()) throw Error('Unexpected end of sliced source stream at byte ' + position + '; needed ' + (length - written) + ' more bytes');
        const n = Math.min(length - written, chunk.length - at);
        out.set(chunk.subarray(at, at + n), written);
        at += n;
        position += n;
        written += n;
      }
      return out;
    }
    return { skipTo, readExact, get position() { return position; }, cancel: async () => { if (reader) await reader.cancel(); } };
  }
  async function parse(file) {
    if (!file || typeof file.slice !== 'function' || !Number.isFinite(file.size)) throw Error('Select a ZIP file');
    const tailStart = Math.max(0, file.size - 65557), tail = await read(file, tailStart, file.size - tailStart);
    let ep = -1;
    for (let p = tail.length - 22; p >= 0; p--) {
      if (u32(tail, p) === 0x06054b50 && p + 22 + u16(tail, p + 20) === tail.length) { ep = p; break; }
    }
    if (ep < 0) throw Error('ZIP end record not found');
    let disk = u16(tail, ep + 4), cdDisk = u16(tail, ep + 6);
    let count = u16(tail, ep + 10), cdSize = u32(tail, ep + 12), cdOffset = u32(tail, ep + 16);
    const absoluteEnd = tailStart + ep;
    if (count === 0xffff || cdSize === 0xffffffff || cdOffset === 0xffffffff) {
      if (absoluteEnd < 20) throw Error('ZIP64 locator missing');
      const loc = await read(file, absoluteEnd - 20, 20);
      if (u32(loc, 0) !== 0x07064b50 || u32(loc, 4) !== 0 || u32(loc, 16) !== 1) throw Error('Multi-disk ZIP64 is unsupported');
      const end64 = await read(file, u64(loc, 8), 56);
      if (u32(end64, 0) !== 0x06064b50 || u32(end64, 16) !== 0 || u32(end64, 20) !== 0) throw Error('Invalid ZIP64 end record');
      count = u64(end64, 32); cdSize = u64(end64, 40); cdOffset = u64(end64, 48); disk = 0; cdDisk = 0;
    }
    if (disk || cdDisk) throw Error('Multi-disk ZIP is unsupported');
    if (cdSize > 256 * 1024 * 1024 || cdOffset + cdSize > file.size) throw Error('Central directory is invalid or exceeds 256 MiB');
    const cd = await read(file, cdOffset, cdSize), entries = [];
    let p = 0;
    while (p + 46 <= cd.length && u32(cd, p) === 0x02014b50) {
      const flags = u16(cd, p + 8), method = u16(cd, p + 10), crc = u32(cd, p + 16);
      const c32 = u32(cd, p + 20), s32 = u32(cd, p + 24), nl = u16(cd, p + 28);
      const el = u16(cd, p + 30), cl = u16(cd, p + 32), ds = u16(cd, p + 34), o32 = u32(cd, p + 42);
      const end = p + 46 + nl + el + cl;
      if (end > cd.length || !nl) throw Error('Truncated central-directory entry');
      const name = dec.decode(cd.slice(p + 46, p + 46 + nl));
      const extra = cd.slice(p + 46 + nl, p + 46 + nl + el);
      let size = s32, compressedSize = c32, localOffset = o32;
      for (const f of extraFields(extra)) if (f.tag === 1) {
        let q = 0;
        if (s32 === 0xffffffff) { size = u64(f.data, q); q += 8; }
        if (c32 === 0xffffffff) { compressedSize = u64(f.data, q); q += 8; }
        if (o32 === 0xffffffff) { localOffset = u64(f.data, q); q += 8; }
        if (ds === 0xffff) q += 4;
        break;
      }
      if (ds !== 0) throw Error('Multi-disk ZIP member is unsupported: ' + name);
      if (!safePath(name)) throw Error('Unsafe archive path: ' + name);
      if (flags & 1 || flags & 0x2040) throw Error('Encrypted ZIP member is unsupported: ' + name);
      if (method !== 0 && method !== 8 && !name.endsWith('/')) throw Error('Unsupported compression method ' + method + ': ' + name);
      entries.push({ name, flags, method, crc, size, compressedSize, localOffset, isDirectory: name.endsWith('/'),
        raw: cd.slice(p, end), extra, c32, s32, o32 });
      p = end;
    }
    if (entries.length !== count || p !== cd.length) throw Error('Central-directory count mismatch');
    if (new Set(entries.map(e => e.name)).size !== entries.length) throw Error('Duplicate ZIP paths detected');
    for (const e of entries) {
      const h = await read(file, e.localOffset, 30);
      if (u32(h, 0) !== 0x04034b50) throw Error('Invalid local header: ' + e.name);
      e.localHeader = h; e.localNameLength = u16(h, 26); e.localExtraLength = u16(h, 28);
      const nameBytes = await read(file, e.localOffset + 30, e.localNameLength);
      if (dec.decode(nameBytes) !== e.name) throw Error('Local/central filename mismatch: ' + e.name);
      e.localExtra = await read(file, e.localOffset + 30 + e.localNameLength, e.localExtraLength);
      e.dataOffset = e.localOffset + 30 + e.localNameLength + e.localExtraLength;
      if (e.dataOffset + e.compressedSize > file.size) throw Error('ZIP payload exceeds archive: ' + e.name);
      e.descriptor = new Uint8Array();
      if (e.flags & 8) e.descriptor = await readDescriptor(file, e);
    }
    return { file, entries, cd, comment: tail.slice(ep + 22), centralDirectoryOffset: cdOffset };
  }
  async function readDescriptor(file, e) {
    const at = e.dataOffset + e.compressedSize, first = await read(file, at, 4);
    const sig = u32(first, 0) === 0x08074b50, start = sig ? 4 : 0;
    const zip64 = e.c32 === 0xffffffff || e.s32 === 0xffffffff || u32(e.localHeader, 18) === 0xffffffff || u32(e.localHeader, 22) === 0xffffffff || e.compressedSize > 0xffffffff || e.size > 0xffffffff;
    const n = start + 4 + (zip64 ? 16 : 8), b = await read(file, at, n);
    const crc = u32(b, start);
    const cs = zip64 ? u64(b, start + 4) : u32(b, start + 4);
    const sz = zip64 ? u64(b, start + 12) : u32(b, start + 8);
    if (crc !== e.crc || cs !== e.compressedSize || sz !== e.size) throw Error('ZIP data descriptor mismatch: ' + e.name);
    return b;
  }
  async function bytesOfEntry(archive, e) {
    if (e.method !== 0 || e.flags & 9 || e.size !== e.compressedSize) throw Error('Engine metadata must be unencrypted ZIP STORE: ' + e.name);
    return read(archive.file, e.dataOffset, e.compressedSize);
  }
  function crc32(bytes) {
    let c = 0xffffffff;
    for (const b of bytes) { c ^= b; for (let i = 0; i < 8; i++) c = (c >>> 1) ^ ((c & 1) ? 0xedb88320 : 0); }
    return (c ^ 0xffffffff) >>> 0;
  }
  function rewriteExtra(original, oldU, oldC, oldO, newOffset) {
    const fields = extraFields(original), zi = fields.findIndex(f => f.tag === 1);
    const needU = oldU === 0xffffffff, needC = oldC === 0xffffffff, needO = oldO === 0xffffffff;
    if (zi >= 0) {
      const f = fields[zi], parts = []; let p = 0;
      if (needU) { parts.push(put64(u64(f.data, p))); p += 8; }
      if (needC) { parts.push(put64(u64(f.data, p))); p += 8; }
      if (needO) { parts.push(put64(newOffset)); p += 8; }
      const rest = f.data.slice(p);
      if (!needO && newOffset > 0xffffffff) parts.push(put64(newOffset));
      fields[zi] = { tag: 1, data: join([...parts, rest]) };
    } else if (newOffset > 0xffffffff) fields.push({ tag: 1, data: put64(newOffset) });
    return join(fields.map(f => join([put16(f.tag), put16(f.data.length), f.data])));
  }
  function centralRecord(e, name, offset, replacement) {
    const b = e.raw.slice(0, 46), oldNameLen = u16(b, 28), oldExtraLen = u16(b, 30);
    const originalU32 = u32(b, 24), originalC32 = u32(b, 20), originalO32 = u32(b, 42);
    const oldNameStart = 46, extra = e.raw.slice(oldNameStart + oldNameLen, oldNameStart + oldNameLen + oldExtraLen);
    const comment = e.raw.slice(oldNameStart + oldNameLen + oldExtraLen);
    const nameBytes = enc.encode(name);
    if (nameBytes.length > 65535) throw Error('Path too long: ' + name);
    let flags = u16(b, 8);
    if (replacement) {
      b.set(put16(0), 10); flags &= ~0x000e; b.set(put16(flags), 8);
      b.set(put32(replacement.crc), 16); b.set(put32(replacement.bytes.length), 20); b.set(put32(replacement.bytes.length), 24);
      b.set(put16(0), 10);
    }
    const updatedExtra = rewriteExtra(extra, originalU32, originalC32, originalO32, offset);
    b.set(put16(nameBytes.length), 28); b.set(put16(updatedExtra.length), 30);
    b.set(put32(offset <= 0xffffffff && u32(b, 42) !== 0xffffffff ? offset : 0xffffffff), 42);
    return join([b, nameBytes, updatedExtra, comment]);
  }
  function renamedGamePath(name, root) {
    if (root === 'Sims2') return name;
    if (root === '') return 'Sims2/' + name;
    const prefix = root + '/';
    return name.startsWith(prefix) ? 'Sims2/' + name.slice(prefix.length) : name;
  }
  async function prepare(sourceFile, engineFile) {
    const source = await parse(sourceFile), engine = await parse(engineFile);
    if (source.entries.length <= 1000) throw Error('Only ' + source.entries.length + ' source entries found; this does not look like the full Legacy game archive.');
    const engineByName = new Map(engine.entries.map(e => [e.name, e]));
    for (const p of ['port.json', 'sims2_recomp.wasm', 'sims2_recomp.js', MARKER])
      if (!engineByName.has(p)) throw Error('Wrong engine ZIP. Missing: ' + p + '. Select the inner Sims2-Legacy-Nagori.port.zip.');
    if (engine.entries.some(e => !e.isDirectory && (e.method !== 0 || (e.flags & 9)))) throw Error('Engine ZIP must contain unencrypted STORE entries.');
    const found = REQUIRED.map(suffix => {
      const m = source.entries.filter(e => e.name.toLowerCase() === suffix.toLowerCase() || e.name.toLowerCase().endsWith('/' + suffix.toLowerCase()));
      if (m.length !== 1) throw Error('Expected exactly one ' + suffix + '; found ' + m.length);
      return m[0];
    });
    const roots = found.map((e, i) => e.name.slice(0, e.name.length - REQUIRED[i].length).replace(/\/$/, ''));
    if (!roots.every(x => x === roots[0]) || roots[0].includes('..') || roots[0].startsWith('/')) throw Error('The three required game files do not share one safe root folder.');
    const root = roots[0];
    const game = source.entries.map(e => ({ ...e, outputName: renamedGamePath(e.name, root) })).sort((a, b) => a.dataOffset - b.dataOffset);
    if (root && root !== 'Sims2') {
      for (const e of game) {
        if (e.name.startsWith('Sims2/')) throw Error('Archive mixes the detected game folder with an existing Sims2/ folder.');
      }
    }
    const manifestBytes = await bytesOfEntry(engine, engineByName.get('port.json'));
    let manifest;
    try { manifest = JSON.parse(dec.decode(manifestBytes)); } catch (_) { throw Error('Engine port.json is not valid JSON.'); }
    if (!manifest || !Array.isArray(manifest.data) || manifest.data.length !== 1 || manifest.data[0].kind !== 'pc-folder')
      throw Error('Engine port.json does not declare the expected pc-folder package.');
    manifest.data[0].root = 'Sims2';
    manifest.data[0].required = REQUIRED.slice();
    const portBytes = enc.encode(JSON.stringify(manifest, null, 2));
    const readmeBytes = enc.encode('THE SIMS 2: LEGACY COLLECTION — NAGORI PORT PACKAGE\n\nThis package contains the complete game-data tree beneath Sims2/.\nport.json declares data.root as Sims2 and lists the three required Legacy Collection files.\n\nGame payloads are copied in bounded chunks without decompression or recompression.\nImport this single ZIP through Nagori PC-port import. ZIP construction alone does not prove gameplay.\n');
    const replacements = new Map([
      ['port.json', { bytes: portBytes, crc: crc32(portBytes) }],
      ['README.txt', { bytes: readmeBytes, crc: crc32(readmeBytes) }]
    ]);
    const srcByName = new Map(game.map(e => [e.outputName, e]));
    const append = engine.entries.filter(e => !e.isDirectory && e.name !== MARKER && e.name !== 'README.txt' && e.name !== 'index.html' && e.name !== 'port.json');
    // Reuse a source member only when it is byte-identical by ZIP metadata.
    // A differing same-path member is a real collision and must not be silently overwritten.
    const appendUnique = [];
    for (const e of append) {
      const existing = srcByName.get(e.name);
      if (existing) {
        if (existing.crc !== e.crc || existing.size !== e.size)
          throw Error('Path collision with different file contents: "' + e.name + '" (game CRC ' + existing.crc.toString(16) + ', engine CRC ' + e.crc.toString(16) + '). The source ZIP was not modified.');
        continue;
      }
      appendUnique.push(e);
    }
    if (!append.some(e => e.name === 'sims2_recomp.wasm') || !append.some(e => e.name === 'sims2_recomp.js'))
      throw Error('Engine ZIP is missing its WebAssembly runtime files.');
    const output = [];
    for (const e of game) output.push({ archive: source, entry: e, name: e.outputName, replacement: null });
    for (const e of appendUnique) output.push({ archive: engine, entry: e, name: e.name, replacement: null });
    const engineIndex = engineByName.get('index.html');
    if (!engineIndex) throw Error('Engine ZIP is missing index.html.');
    output.push({ archive: engine, entry: engineIndex, name: 'index.html', replacement: null });
    output.push({ archive: engine, entry: engineByName.get('port.json'), name: 'port.json', replacement: replacements.get('port.json') });
    const oldReadme = engineByName.get('README.txt');
    if (oldReadme) output.push({ archive: engine, entry: oldReadme, name: 'README.txt', replacement: replacements.get('README.txt') });
    else output.push({ archive: null, entry: null, name: 'README.txt', replacement: replacements.get('README.txt') });
    const names = output.map(x => x.name);
    if (new Set(names).size !== names.length) throw Error('The combined package contains duplicate paths.');
    for (const x of output) if (!safePath(x.name)) throw Error('Unsafe output path: ' + x.name);
    return { source, engine, output, root, gameCount: game.length };
  }
  function writeZip64End(count, cdSize, cdOffset, endOffset, comment) {
    const end64 = join([put32(0x06064b50), put64(44), put16(45), put16(45), put32(0), put32(0),
      put64(count), put64(count), put64(cdSize), put64(cdOffset)]);
    const locator = join([put32(0x07064b50), put32(0), put64(endOffset), put32(1)]);
    return join([end64, locator, put32(0x06054b50), put16(0), put16(0), put16(0xffff), put16(0xffff),
      put32(0xffffffff), put32(0xffffffff), put16(comment.length), comment]);
  }
  function calculateOutputLength(plan) {
    // Mirror the exact local-record and central-record construction used by buildStream.
    // This is metadata-only: payload bytes are not read or copied here.
    let offset = 0, centralSize = 0;
    for (const item of plan.output) {
      const e = item.entry, replacement = item.replacement, nameBytes = enc.encode(item.name);
      if (replacement) {
        const size = replacement.bytes.length;
        const localLength = 30 + nameBytes.length + size;
        const synthetic = { raw: join([put32(0x02014b50), put16(0x0314), put16(20), put16(0), put16(0), put16(0), put16(0),
          put32(replacement.crc), put32(size), put32(size), put16(nameBytes.length), put16(0), put16(0), put16(0), put16(0), put32(0), put32(0)]),
          extra: new Uint8Array(), c32: size, s32: size, o32: 0, name: item.name };
        offset += localLength;
        centralSize += centralRecord(synthetic, item.name, offset - localLength, replacement).length;
      } else {
        const localLength = e.localHeader.length + nameBytes.length + e.localExtra.length + e.compressedSize + e.descriptor.length;
        centralSize += centralRecord(e, item.name, offset, null).length;
        offset += localLength;
      }
    }
    const endLength = 56 + 20 + 22 + plan.source.comment.length;
    const total = offset + centralSize + endLength;
    if (!Number.isSafeInteger(total) || total <= 0) throw Error('Calculated output length exceeds the browser safe integer limit.');
    return total;
  }
  async function testSustainedPayloadReads(sourceFile, engineFile, onProgress, targetBytes) {
    const target = targetBytes || 256 * 1024 * 1024;
    if (!Number.isSafeInteger(target) || target <= 0) throw Error('Invalid sustained-read test size.');
    const plan = await prepare(sourceFile, engineFile);
    const entries = plan.source.entries
      .filter(e => !e.isDirectory && e.compressedSize > 0)
      .sort((a, b) => a.dataOffset - b.dataOffset);
    let total = 0, chunks = 0, first = null, last = null;
    for (const e of entries) {
      let pos = e.dataOffset, remaining = e.compressedSize;
      while (remaining > 0 && total < target) {
        const n = Math.min(CHUNK, remaining, target - total);
        let bytes;
        try {
          bytes = await readRangeWithRetry(plan.source.file, pos, n);
        } catch (error) {
          throw Error('SUSTAINED SOURCE READ FAILED — member="' + e.name +
            '"; offset=' + pos + '; requested=' + n +
            ' bytes; completed=' + total + '/' + target +
            '; cause=' + (error && error.message ? error.message : String(error)));
        }
        if (bytes.byteLength !== n) throw Error('Short sustained read at byte ' + pos + ': expected ' + n + ', received ' + bytes.byteLength);
        if (!first) first = { name: e.name, offset: pos };
        last = { name: e.name, offset: pos };
        total += bytes.byteLength;
        chunks++;
        pos += n;
        remaining -= n;
        // Drop the current block before reading the next one; no archive payload is retained.
        bytes = null;
        if (onProgress && (total % (32 * 1024 * 1024) < CHUNK || total === target)) {
          onProgress('Sustained source reads: ' + total.toLocaleString() + '/' + target.toLocaleString() +
            ' bytes across ' + chunks + ' chunks; no output ZIP is being created.');
        }
      }
      if (total >= target) break;
    }
    if (total !== target) throw Error('Source payloads ended after ' + total + ' bytes; target was ' + target + ' bytes.');
    return { totalBytes: total, chunks, chunkSize: CHUNK, first, last, verified: 'sequential-sampled-payload-range-lengths-only' };
  }
  async function testPayloadReads(sourceFile, engineFile, onProgress) {
    const plan = await prepare(sourceFile, engineFile);
    const candidates = plan.source.entries
      .filter(e => !e.isDirectory && e.compressedSize >= CHUNK)
      .sort((a, b) => a.dataOffset - b.dataOffset);
    if (candidates.length < 1) throw Error('No game payload is at least 4 MiB; cannot run the bounded payload-read test.');
    const largest = candidates.reduce((a, b) => b.compressedSize > a.compressedSize ? b : a);
    const selected = [];
    const add = e => { if (e && !selected.includes(e)) selected.push(e); };
    add(candidates[0]);
    add(candidates[Math.floor((candidates.length - 1) / 2)]);
    add(largest);
    add(candidates[candidates.length - 1]);
    const samples = [];
    let totalBytes = 0;
    for (const e of selected) {
      const offsets = [e.dataOffset];
      if (e === largest && e.compressedSize >= CHUNK * 2) {
        offsets.push(e.dataOffset + Math.floor((e.compressedSize - CHUNK) / 2 / CHUNK) * CHUNK);
      }
      for (const offset of offsets) {
        const length = Math.min(CHUNK, e.dataOffset + e.compressedSize - offset);
        if (length !== CHUNK) continue;
        if (onProgress) onProgress('Reading 4 MiB sample: ' + e.name + ' at byte ' + offset + '…');
        const bytes = await readRangeWithRetry(plan.source.file, offset, length);
        if (bytes.byteLength !== length) throw Error('Payload sample length mismatch for ' + e.name);
        samples.push({ name: e.name, offset, bytes: bytes.byteLength });
        totalBytes += bytes.byteLength;
      }
    }
    return { entries: plan.source.entries.length, samples, totalBytes, chunkSize: CHUNK, verified: 'sampled-payload-range-lengths-only' };
  }
  async function buildStream(sourceFile, engineFile, onProgress) {
    let stage = 'initialization';
    const report = message => { if (onProgress) onProgress('STAGE=' + stage + ' — ' + message); };
    if (!root.NagoriDownloadSink) throw Error('Streaming download helper did not load.');
    // Complete all archive parsing and package validation before triggering a browser download.
    // A bad input must fail without creating an empty download in Safari's download list.
    let plan;
    try {
      stage = 'preflight-parse-and-validate';
      report('Parsing source and engine ZIP metadata.');
      plan = await prepare(sourceFile, engineFile);
      stage = 'preflight-size-calculation';
    } catch (error) {
      throw Error('BUILD FAILED at ' + stage + ': ' + (error && error.message ? error.message : String(error)));
    }
    const expectedSize = calculateOutputLength(plan);
    report('Preflight complete. Exact ZIP length: ' + expectedSize.toLocaleString() + ' bytes (' + (expectedSize / 1073741824).toFixed(2) + ' GiB). Starting download…');
    // Game payloads are read as independent bounded ranges. This avoids the
    // forward-only Blob.stream() seek failure reproduced on iOS Safari.
    stage = 'download-sink-initialization';
    let sink;
    try { sink = root.NagoriDownloadSink.create('Sims2-Legacy-Nagori.port.zip', expectedSize); }
    catch (error) { throw Error('BUILD FAILED at ' + stage + ': ' + (error && error.message ? error.message : String(error))); }
    const newOffsets = new Map(), central = [];
    let outOffset = 0, done = 0;
    try {
      for (const item of plan.output) {
        const e = item.entry, replacement = item.replacement;
        stage = 'writing-entry:' + item.name;
        const nameBytes = enc.encode(item.name);
        let local;
        if (replacement) {
          const crc = replacement.crc, size = replacement.bytes.length;
          local = join([put32(0x04034b50), put16(20), put16(0), put16(0), put16(0), put16(0),
            put32(crc), put32(size), put32(size), put16(nameBytes.length), put16(0), nameBytes]);
          newOffsets.set(item, outOffset);
          await sink.write(local); await sink.write(replacement.bytes); outOffset += local.length + size;
          central.push(centralRecord({ raw: join([put32(0x02014b50), put16(0x0314), put16(20), put16(0), put16(0), put16(0), put16(0),
            put32(crc), put32(size), put32(size), put16(nameBytes.length), put16(0), put16(0), put16(0), put16(0), put32(0), put32(0)]),
            extra: new Uint8Array(), c32: size, s32: size, o32: 0, name: item.name }, item.name, newOffsets.get(item), replacement));
        } else {
          const archive = item.archive;
          const oldName = e.name;
          const header = e.localHeader.slice();
          header.set(put16(nameBytes.length), 26);
          newOffsets.set(item, outOffset);
          await sink.write(header); await sink.write(nameBytes); await sink.write(e.localExtra);
          outOffset += header.length + nameBytes.length + e.localExtra.length;
          let pos = e.dataOffset, remaining = e.compressedSize, copiedCRC = 0xffffffff;
          while (remaining > 0) {
            const n = Math.min(CHUNK, remaining);
            let block;
            try {
              block = await readRangeWithRetry(archive.file, pos, n);
            } catch (error) {
              const sourceLabel = archive === plan.source ? 'GAME ZIP' : 'ENGINE ZIP';
              const cause = error && error.message ? error.message : String(error);
              throw Error('SOURCE READ FAILED — ' + sourceLabel + '; member="' + e.name +
                '"; offset=' + pos + '; requested=' + n + ' bytes; remaining=' + remaining +
                ' bytes; mode=' + (archive === plan.source ? 'Blob.slice range + retry' : 'Blob.slice range + retry') +
                '; cause=' + cause);
            }
            await sink.write(block);
            if (archive === plan.engine) for (const byte of block) { copiedCRC ^= byte; for (let bit = 0; bit < 8; bit++) copiedCRC = (copiedCRC >>> 1) ^ ((copiedCRC & 1) ? 0xedb88320 : 0); }
            pos += n; remaining -= n; outOffset += n;
          }
          if (archive === plan.engine && ((copiedCRC ^ 0xffffffff) >>> 0) !== e.crc) throw Error('Engine file CRC mismatch while copying: ' + e.name);
          if (e.descriptor.length) { await sink.write(e.descriptor); outOffset += e.descriptor.length; }
          central.push(centralRecord(e, item.name, newOffsets.get(item), null));
        }
        done++;
        if (done % 100 === 0 || done === plan.output.length) onProgress('Copied ' + done + '/' + plan.output.length + ' ZIP entries; ' + (outOffset / 1073741824).toFixed(2) + ' GiB written.');
      }
      stage = 'writing-central-directory';
      const cdOffset = outOffset, cdBytes = join(central);
      await sink.write(cdBytes); outOffset += cdBytes.length;
      const end = writeZip64End(plan.output.length, cdBytes.length, cdOffset, outOffset, plan.source.comment);
      await sink.write(end); outOffset += end.length;
      if (outOffset !== expectedSize) throw Error('Output length mismatch: expected ' + expectedSize + ' bytes, wrote ' + outOffset + ' bytes.');
      stage = 'closing-download';
      await sink.close();
    } catch (error) {
      try { await sink.abort(); } catch (_) {}
      throw error;
    }
    return { size: outOffset, expectedSize, entries: plan.output.length, root: 'Sims2', gameEntries: plan.gameCount, verified: 'preflight-and-write-length' };
  }
  root.NagoriBrowserMerger = { parse, prepare, testPayloadReads, testSustainedPayloadReads, build: buildStream, buildStream, REQUIRED, CHUNK };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.NagoriBrowserMerger;
})(typeof self !== 'undefined' ? self : globalThis);
