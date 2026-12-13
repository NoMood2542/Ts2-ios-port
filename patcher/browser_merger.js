/* Browser-side ZIP64 Nagori package builder.
 * Output is Nagori ZIP-0: all members are STORE (method 0).
 * DEFLATE inputs are streamed through DecompressionStream in bounded chunks.
 * Output is staged in OPFS, then exposed as a file-backed download.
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
    return new Uint8Array(await file.slice(offset, offset + length).arrayBuffer());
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
    return { file, entries, cd, comment: tail.slice(ep + 22) };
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
    const b = e.raw.slice(0, 46);
    const oldNameLen = u16(b, 28), oldExtraLen = u16(b, 30);
    const extraStart = 46 + oldNameLen;
    const originalExtra = e.raw.slice(extraStart, extraStart + oldExtraLen);
    const comment = e.raw.slice(extraStart + oldExtraLen);
    const nameBytes = enc.encode(name);
    if (nameBytes.length > 65535) throw Error('Path too long: ' + name);
    const size = replacement ? replacement.bytes.length : e.size;
    const crc = replacement ? replacement.crc : e.crc;
    const zip64Size = size > 0xffffffff, zip64Offset = offset > 0xffffffff;
    const extras = extraFields(originalExtra).filter(x => x.tag !== 1);
    const zip64Parts = [];
    if (zip64Size) { zip64Parts.push(put64(size), put64(size)); }
    if (zip64Offset) zip64Parts.push(put64(offset));
    if (zip64Parts.length) extras.unshift({tag:1,data:join(zip64Parts)});
    const updatedExtra = join(extras.map(x=>join([put16(x.tag),put16(x.data.length),x.data])));
    let flags = u16(b,8) & ~8;
    b.set(put16(Math.max(u16(b,6), (zip64Size || zip64Offset) ? 45 : 20)),6);
    b.set(put16(flags),8);
    b.set(put16(0),10);
    b.set(put32(crc),16);
    b.set(put32(zip64Size ? 0xffffffff : size),20);
    b.set(put32(zip64Size ? 0xffffffff : size),24);
    b.set(put16(nameBytes.length),28);
    b.set(put16(updatedExtra.length),30);
    b.set(put32(zip64Offset ? 0xffffffff : offset),42);
    return join([b,nameBytes,updatedExtra,comment]);
  }
  function localStoreHeader(e,name) {
    const nameBytes=enc.encode(name), size=e.size, zip64=size>0xffffffff;
    if(nameBytes.length>65535) throw Error('Path too long: '+name);
    const extra=zip64?join([put16(1),put16(16),put64(size),put64(size)]):new Uint8Array();
    const h=new Uint8Array(30);
    h.set(put32(0x04034b50),0);
    h.set(put16(Math.max(u16(e.localHeader,4),zip64?45:20)),4);
    h.set(put16(u16(e.localHeader,6)&~8),6);
    h.set(put16(0),8);
    h.set(put16(u16(e.localHeader,10)),10);
    h.set(put16(u16(e.localHeader,12)),12);
    h.set(put32(e.crc),14);
    h.set(put32(zip64?0xffffffff:size),18);
    h.set(put32(zip64?0xffffffff:size),22);
    h.set(put16(nameBytes.length),26);
    h.set(put16(extra.length),28);
    return join([h,nameBytes,extra]);
  }
  const CRC_TABLE = (() => {
    const table=new Uint32Array(256);
    for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=(c&1)?(0xedb88320^(c>>>1)):(c>>>1);table[n]=c>>>0;}
    return table;
  })();
  function crcUpdate(crc,bytes) {
    for(let i=0;i<bytes.length;i++)crc=CRC_TABLE[(crc^bytes[i])&255]^(crc>>>8);
    return crc>>>0;
  }
  function bufferedWriter(writer) {
    let parts=[],pending=0;
    return {
      async write(bytes){
        if(!bytes||!bytes.length)return;
        if(pending===0&&bytes.length>=CHUNK){await writer.write(bytes);return;}
        if(pending+bytes.length>CHUNK)await this.flush();
        parts.push(bytes.slice());pending+=bytes.length;
        if(pending>=CHUNK)await this.flush();
      },
      async flush(){
        if(!pending)return;
        const block=join(parts);parts=[];pending=0;
        await writer.write(block);
      }
    };
  }
  async function writeStorePayload(writer,archive,e,onFileProgress) {
    let crc=0xffffffff,size=0,lastReport=0;
    const accept=async block=>{
      if(!block||!block.length)return;
      await writer.write(block);
      crc=crcUpdate(crc,block);
      size+=block.length;
      if(!Number.isSafeInteger(size))throw Error('Expanded member exceeds browser safe integer limit: '+e.name);
      if(size-lastReport>=64*1024*1024){lastReport=size;if(onFileProgress)onFileProgress(size,e.size,e.name);}
    };
    if(e.isDirectory) return {crc:0,size:0};
    if(e.method===0){
      if(e.compressedSize!==e.size)throw Error('Invalid STORE member sizes: '+e.name);
      let pos=e.dataOffset,remaining=e.compressedSize;
      while(remaining>0){const n=Math.min(CHUNK,remaining),block=await read(archive.file,pos,n);await accept(block);pos+=n;remaining-=n;}
    }else if(e.method===8){
      if(typeof DecompressionStream!=='function')throw Error('This Safari version does not expose streaming DEFLATE decompression required for Nagori ZIP-0 output.');
      let transform;
      try{transform=new DecompressionStream('deflate-raw');}
      catch(_){throw Error('This Safari version cannot stream raw DEFLATE. The merger cannot create Nagori ZIP-0 output on this browser.');}
      const stream=archive.file.slice(e.dataOffset,e.dataOffset+e.compressedSize).stream().pipeThrough(transform);
      const reader=stream.getReader();
      try{while(true){const part=await reader.read();if(part.done)break;await accept(part.value);}}
      finally{reader.releaseLock();}
    }else throw Error('Cannot convert unsupported compression method '+e.method+': '+e.name);
    const actual=(crc^0xffffffff)>>>0;
    if(size!==e.size||actual!==e.crc)throw Error('Expanded data integrity mismatch: '+e.name+' (size '+size+'/'+e.size+', CRC '+actual.toString(16)+'/'+e.crc.toString(16)+')');
    if(onFileProgress)onFileProgress(size,e.size,e.name);
    return {crc:actual,size};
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
    const game = source.entries.map(e => ({ ...e, outputName: renamedGamePath(e.name, root) }));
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
  async function build(sourceFile, engineFile, onProgress) {
    if (!navigator.storage || !navigator.storage.getDirectory) throw Error('This browser does not provide the required Origin Private File System (OPFS). Use current Safari and open this page directly in Safari.');
    const plan = await prepare(sourceFile, engineFile);
    const estimate = await navigator.storage.estimate();
    const payloadBytes = plan.output.reduce((n,x)=>n+(x.replacement?x.replacement.bytes.length:(x.entry?x.entry.size:0)),0);
    const structuralOverhead = plan.output.length * 4096 + 96 * 1024 * 1024;
    const needed = payloadBytes + structuralOverhead;
    if (estimate.quota && estimate.usage != null && estimate.quota - estimate.usage < needed)
      throw Error('Browser storage estimate is too low for ZIP-0 output. Need approximately ' + (needed / 1073741824).toFixed(2) + ' GiB free in browser storage; estimated available: ' + ((estimate.quota - estimate.usage) / 1073741824).toFixed(2) + ' GiB. STORE output is larger than a compressed source ZIP.');
    const dir = await navigator.storage.getDirectory();
    const fileName = 'Sims2-Legacy-Nagori.port.zip';
    const handle = await dir.getFileHandle(fileName, { create: true });
    const writer = await handle.createWritable({ keepExistingData: false });
    const newOffsets = new Map(), central = [];
    const sink = bufferedWriter(writer);
    let outOffset = 0, done = 0;
    try {
      for (const item of plan.output) {
        const e = item.entry, replacement = item.replacement;
        const nameBytes = enc.encode(item.name);
        let local;
        if (replacement) {
          const crc = replacement.crc, size = replacement.bytes.length;
          const zip64 = size > 0xffffffff;
          const extra = zip64 ? join([put16(1),put16(16),put64(size),put64(size)]) : new Uint8Array();
          local = join([put32(0x04034b50), put16(zip64?45:20), put16(0), put16(0), put16(0), put16(0),
            put32(crc), put32(zip64?0xffffffff:size), put32(zip64?0xffffffff:size), put16(nameBytes.length), put16(extra.length), nameBytes, extra]);
          newOffsets.set(item, outOffset);
          await sink.write(local); await sink.write(replacement.bytes); outOffset += local.length + size;
          central.push(centralRecord({ raw: join([put32(0x02014b50), put16(0x0314), put16(20), put16(0), put16(0), put16(0), put16(0),
            put32(crc), put32(size), put32(size), put16(nameBytes.length), put16(0), put16(0), put16(0), put16(0), put32(0), put32(0)]),
            extra: new Uint8Array(), c32: size, s32: size, o32: 0, name: item.name }, item.name, newOffsets.get(item), replacement));
        } else {
          const archive = item.archive;
          const header = localStoreHeader(e,item.name);
          newOffsets.set(item,outOffset);
          await sink.write(header);
          outOffset += header.length;
          const meta = await writeStorePayload(sink,archive,e,(fileBytes,fileTotal,fileName)=>{
            const fileText=(fileBytes/1073741824).toFixed(2)+'/'+(fileTotal/1073741824).toFixed(2)+' GiB';
            onProgress('Copying '+(done+1)+'/'+plan.output.length+': '+fileName+' — '+fileText+' in this file; '+(outOffset/1073741824).toFixed(2)+' GiB written overall.');
          });
          outOffset += meta.size;
          central.push(centralRecord(e,item.name,newOffsets.get(item),null));
        }
        done++;
        if (done % 25 === 0 || done === plan.output.length) onProgress('Copied ' + done + '/' + plan.output.length + ' ZIP entries; ' + (outOffset / 1073741824).toFixed(2) + ' GiB written. Current: '+item.name);
      }
      const cdOffset = outOffset, cdBytes = join(central);
      await sink.write(cdBytes); outOffset += cdBytes.length;
      const end = writeZip64End(plan.output.length, cdBytes.length, cdOffset, outOffset, plan.source.comment);
      await sink.write(end); outOffset += end.length;
      await sink.flush();
      await writer.close();
    } catch (error) {
      try { await writer.abort(); } catch (_) {}
      try { await dir.removeEntry(fileName); } catch (_) {}
      throw error;
    }
    const outputFile = await handle.getFile();
    if (outputFile.size !== outOffset) throw Error('Output size verification failed.');
    const check = await parse(outputFile);
    const paths = new Set(check.entries.map(e => e.name));
    for (const e of check.entries) if (e.method !== 0) throw Error('Final ZIP is not Nagori ZIP-0/STORE-only: '+e.name+' uses method '+e.method);
    for (const p of REQUIRED.map(x => 'Sims2/' + x)) if (!paths.has(p)) throw Error('Final ZIP is missing required path: ' + p);
    for (const p of ['index.html', 'port.json', 'sims2_recomp.wasm', 'sims2_recomp.js'])
      if (!paths.has(p)) throw Error('Final ZIP is missing Nagori runtime file: ' + p);
    const port = check.entries.find(e => e.name === 'port.json');
    const portBytes = await bytesOfEntry(check, port);
    const finalManifest = JSON.parse(dec.decode(portBytes));
    if (finalManifest.data[0].root !== 'Sims2' || JSON.stringify(finalManifest.data[0].required) !== JSON.stringify(REQUIRED))
      throw Error('Final manifest does not match Sims2/ package contract.');
    return { handle, file: outputFile, size: outputFile.size, entries: check.entries.length, root: 'Sims2', gameEntries: plan.gameCount };
  }
  root.NagoriBrowserMerger = { parse, prepare, build, REQUIRED, CHUNK };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.NagoriBrowserMerger;
})(typeof self !== 'undefined' ? self : globalThis);
