/* Fast browser ZIP64 overlay.
 * Copies the original local-record region as one sequential byte range, then
 * appends STORE engine files and a replacement ZIP64 central directory.
 * Original game payloads are never inflated or rewritten.
 */
(function(root){
  'use strict';
  const CHUNK=1024*1024; // iOS Files-backed Safari is more reliable with 1 MiB reads.
  const REQUIRED=['Base/TSData/Control/control0.dat','EP9/TSBin/Sims2EP9.exe','EP9/TSBin/ijl15.dll'];
  const MARKER='Sims2/Base/TSData/Control/control0.dat';
  const enc=new TextEncoder(),dec=new TextDecoder('utf-8',{fatal:true});
  const u16=(b,p)=>new DataView(b.buffer,b.byteOffset,b.byteLength).getUint16(p,true);
  const put16=v=>{const b=new Uint8Array(2);new DataView(b.buffer).setUint16(0,v,true);return b;};
  const put32=v=>{const b=new Uint8Array(4);new DataView(b.buffer).setUint32(0,v,true);return b;};
  const put64=v=>{const b=new Uint8Array(8);new DataView(b.buffer).setBigUint64(0,BigInt(v),true);return b;};
  function join(parts){const n=parts.reduce((a,b)=>a+b.length,0),out=new Uint8Array(n);let p=0;for(const b of parts){out.set(b,p);p+=b.length;}return out;}
  async function read(file,offset,length){
    if(!Number.isSafeInteger(offset)||!Number.isSafeInteger(length)||offset<0||length<0||offset+length>file.size)throw Error('Read outside selected ZIP bounds.');
    const blob=file.slice(offset,offset+length);
    try{return new Uint8Array(await blob.arrayBuffer());}
    catch(first){
      if(typeof FileReader==='undefined')throw first;
      return new Uint8Array(await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(r.error||Error('FileReader failed'));r.onabort=()=>reject(Error('FileReader aborted'));r.readAsArrayBuffer(blob);}));
    }
  }
  async function readRetry(file,offset,length){
    let last;
    for(let i=0;i<5;i++){try{const b=await read(file,offset,length);if(b.length!==length)throw Error('Short read '+b.length+'/'+length);return b;}catch(e){last=e;if(i<4)await new Promise(r=>setTimeout(r,300*(i+1)));}}
    throw Error('Read failed at '+offset+' for '+length+' bytes: '+(last&&last.message||last));
  }
  const crcTable=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=(c&1)?(c>>>1)^0xedb88320:c>>>1;t[n]=c>>>0;}return t;})();
  function crcUpdate(crc,bytes){let c=crc>>>0;for(const b of bytes)c=(c>>>8)^crcTable[(c^b)&255];return c>>>0;}
  function crc32(bytes){return (crcUpdate(0xffffffff,bytes)^0xffffffff)>>>0;}
  function safePath(name){const p=String(name).replace(/\\/g,'/').replace(/\/$/,'');return !!p&&!p.startsWith('/')&&!/^[A-Za-z]:/.test(p)&&!p.split('/').some(x=>!x||x==='.'||x==='..');}
  function centralEntry(name,crc,size,localOffset){
    const nb=enc.encode(name);
    if(nb.length>65535||size>0xffffffff)throw Error('Engine entry exceeds ZIP STORE limits: '+name);
    const h=new Uint8Array(46),d=new DataView(h.buffer);
    d.setUint32(0,0x02014b50,true);d.setUint16(4,0x0314,true);d.setUint16(6,45,true);
    d.setUint16(8,0,true);d.setUint16(10,0,true);d.setUint16(12,0,true);d.setUint16(14,0,true);
    d.setUint32(16,crc>>>0,true);d.setUint32(20,size,true);d.setUint32(24,size,true);
    d.setUint16(28,nb.length,true);d.setUint16(30,12,true);d.setUint16(32,0,true);
    d.setUint16(34,0,true);d.setUint16(36,0,true);d.setUint32(38,0,true);d.setUint32(42,0xffffffff,true);
    return join([h,nb,put16(1),put16(8),put64(localOffset)]);
  }
  function zip64End(count,cdSize,cdOffset,comment){
    const end64=join([put32(0x06064b50),put64(44),put16(45),put16(45),put32(0),put32(0),put64(count),put64(count),put64(cdSize),put64(cdOffset)]);
    const locator=join([put32(0x07064b50),put32(0),put64(cdOffset+cdSize),put32(1)]);
    return join([end64,locator,put32(0x06054b50),put16(0),put16(0),put16(0xffff),put16(0xffff),put32(0xffffffff),put32(0xffffffff),put16(comment.length),comment]);
  }
  async function prepare(gameFile,engineFile,indexHTML){
    if(!root.NagoriBrowserMerger)throw Error('ZIP parser did not load.');
    const [game,engine]=await Promise.all([root.NagoriBrowserMerger.parse(gameFile),root.NagoriBrowserMerger.parse(engineFile)]);
    if(game.entries.length<=1000)throw Error('Only '+game.entries.length+' game entries found; expected the full Legacy game ZIP.');
    // Do not classify a source ZIP as a merged port merely because it contains a generically named file such as port.json. Actual path collisions are rejected below before any output is written.
    const engineByName=new Map(engine.entries.map(e=>[e.name,e]));
    for(const n of ['port.json','sims2_recomp.wasm','sims2_recomp.js',MARKER])if(!engineByName.has(n))throw Error('Wrong engine archive. Missing '+n+'. Select the inner Sims2-Legacy-Nagori.port.zip.');
    if(engine.entries.some(e=>!e.isDirectory&&(e.method!==0||(e.flags&1)||e.compressedSize!==e.size)))throw Error('Engine ZIP must contain unencrypted STORE files.');
    const found=REQUIRED.map(suffix=>{
      const matches=game.entries.filter(e=>e.name.toLowerCase()===suffix.toLowerCase()||e.name.toLowerCase().endsWith('/'+suffix.toLowerCase()));
      if(matches.length!==1)throw Error('Expected exactly one '+suffix+'; found '+matches.length+'.');
      return matches[0];
    });
    const roots=found.map((e,i)=>{const p=e.name.slice(0,e.name.length-REQUIRED[i].length);return p.endsWith('/')?p.slice(0,-1):p;});
    if(!roots.every(x=>x===roots[0])||roots[0].includes('..')||roots[0].startsWith('/')||roots[0].includes('\\'))throw Error('Required Sims 2 files do not share one safe game root.');
    const rootName=roots[0];
    if(new Set(game.entries.map(e=>e.name)).size!==game.entries.length)throw Error('Game ZIP contains duplicate paths.');
    if(game.entries.some(e=>!safePath(e.name)))throw Error('Game ZIP contains an unsafe path.');
    if(game.entries.some(e=>!e.isDirectory&&(e.method!==0&&e.method!==8)))throw Error('Game ZIP uses compression other than STORE or DEFLATE.');
    if(game.entries.some(e=>e.flags&0x2041))throw Error('Encrypted game ZIP entries are not supported.');
    const portEntry=engineByName.get('port.json');
    if(portEntry.method!==0||portEntry.flags&9||portEntry.size>8*1024*1024)throw Error('Engine port.json must be a small unencrypted STORE file.');
    const manifestBytes=await readRetry(engineFile,portEntry.dataOffset,portEntry.compressedSize);
    if(crc32(manifestBytes)!==portEntry.crc)throw Error('Engine port.json CRC check failed.');
    let manifest;try{manifest=JSON.parse(dec.decode(manifestBytes));}catch(_){throw Error('Engine port.json is not valid JSON.');}
    if(!manifest||!Array.isArray(manifest.data)||manifest.data.length!==1||manifest.data[0].kind!=='pc-folder')throw Error('Engine port.json does not declare a PC-folder package.');
    manifest.data[0].root=rootName||'.';
    manifest.data[0].required=['Base/TSData/Control/control0.dat'];
    const portBytes=enc.encode(JSON.stringify(manifest,null,2));
    const readme=enc.encode('THE SIMS 2: LEGACY COLLECTION — NAGORI SELF-CONTAINED PORT\n\nThis package was assembled from the selected original game ZIP. The original archive is not modified.\nGame local records and payloads are copied byte-for-byte without decompression or recompression. The engine and Nagori loader are appended, followed by a new ZIP64 central directory.\n\nThe detected game root in port.json is '+(rootName||'.')+'. Nagori must expose the imported PC folder through /disc-files/.\nZIP construction does not prove successful import or gameplay.\n');
    const append=[];
    for(const e of engine.entries){
      if(e.isDirectory||[MARKER,'README.txt','index.html','port.json'].includes(e.name)||e.name.startsWith('Sims2/'))continue;
      append.push({name:e.name,entry:e});
    }
    append.push({name:'index.html',bytes:indexHTML});
    append.push({name:'port.json',bytes:portBytes});
    append.push({name:'README.txt',bytes:readme});
    const gameByName=new Map(game.entries.map(e=>[e.name,e])),names=new Set(),replaced=new Set();
    for(const x of append){
      if(!safePath(x.name))throw Error('Unsafe engine path: '+x.name);
      if(names.has(x.name))throw Error('Duplicate engine path: '+x.name);
      names.add(x.name);
      if(gameByName.has(x.name))replaced.add(x.name);
    }
    if(!append.some(x=>x.name==='sims2_recomp.wasm')||!append.some(x=>x.name==='sims2_recomp.js'))throw Error('Engine runtime files are missing.');
    const baseCentral=join(game.entries.filter(e=>!replaced.has(e.name)).map(e=>e.raw));
    const cdOffset=game.centralDirectoryOffset;
    if(!Number.isSafeInteger(cdOffset)||cdOffset<=0||cdOffset>gameFile.size)throw Error('Original ZIP central-directory offset is invalid.');
    let localBytes=0,centralBytes=0;
    for(const x of append){const nb=enc.encode(x.name),size=x.bytes?x.bytes.length:x.entry.size;if(size>0xffffffff)throw Error('Engine file exceeds 4 GiB: '+x.name);localBytes+=30+nb.length+size;centralBytes+=46+nb.length+12;}
    const count=game.entries.length-replaced.size+append.length,endLength=56+20+22+game.comment.length;
    const expected=cdOffset+localBytes+baseCentral.length+centralBytes+endLength;
    if(!Number.isSafeInteger(expected))throw Error('Expected output exceeds browser safe integer range.');
    return {game,engine,append,root:rootName,cdOffset,expected,count,indexHTML,baseCentral,replaced:[...replaced]};
  }
  async function buildToWriter(plan,writer,onProgress){
    let out=0,central=[];
    const report=s=>{if(onProgress)onProgress(s);};
    const write=async bytes=>{if(bytes&&bytes.length){await writer.write(bytes);out+=bytes.length;}};
    try{
      report('Copying original game ZIP data region in 4 MiB blocks. The game payloads are not decompressed or rebuilt.');
      while(out<plan.cdOffset){
        const n=Math.min(CHUNK,plan.cdOffset-out),block=await readRetry(plan.game.file,out,n);
        await write(block);
        if(out%(128*1024*1024)<CHUNK||out===plan.cdOffset)report('Original game data copied: '+(out/1073741824).toFixed(2)+' / '+(plan.cdOffset/1073741824).toFixed(2)+' GiB.');
      }
      let appended=0;
      for(const item of plan.append){
        const nb=enc.encode(item.name),size=item.bytes?item.bytes.length:item.entry.size;
        const crc=item.bytes?crc32(item.bytes):item.entry.crc,offset=out;
        const local=join([put32(0x04034b50),put16(20),put16(0),put16(0),put16(0),put16(0),put32(crc),put32(size),put32(size),put16(nb.length),put16(0),nb]);
        await write(local);
        if(item.bytes)await write(item.bytes);
        else{
          let pos=item.entry.dataOffset,remaining=item.entry.compressedSize,copiedCRC=0xffffffff;
          while(remaining>0){const n=Math.min(CHUNK,remaining),block=await readRetry(plan.engine.file,pos,n);await write(block);copiedCRC=crcUpdate(copiedCRC,block);pos+=n;remaining-=n;}
          if(((copiedCRC^0xffffffff)>>>0)!==item.entry.crc)throw Error('Engine CRC mismatch: '+item.name);
        }
        central.push(centralEntry(item.name,crc,size,offset));
        appended++;report('Engine files appended: '+appended+'/'+plan.append.length+'.');
      }
      const cdOffset=out,cd=join([plan.baseCentral,...central]);
      await write(cd);
      await write(zip64End(plan.count,cd.length,cdOffset,plan.game.comment));
      if(out!==plan.expected)throw Error('Output length mismatch: '+out+' / '+plan.expected);
      await writer.close();
      report('STREAM COMPLETE. '+out.toLocaleString()+' bytes sent; output length matches preflight calculation.');
      return {size:out,expectedSize:plan.expected,entries:plan.count,gameEntries:plan.game.entries.length,root:plan.root||'.',verified:'raw-prefix-copy-length+engine-crc+zip64-metadata-length'};
    }catch(e){try{await writer.abort();}catch(_){}throw e;}
  }
  async function buildStream(gameFile,engineFile,onProgress){
    if(!root.NagoriDownloadSink)throw Error('Download streaming helper is unavailable.');
    const response=await fetch('./nagori-index.html',{cache:'no-store'});
    if(!response.ok)throw Error('Could not load the bundled Nagori runtime index.');
    const indexHTML=new Uint8Array(await response.arrayBuffer());
    const plan=await prepare(gameFile,engineFile,indexHTML);
    const sink=root.NagoriDownloadSink.create('Sims2-Legacy-Nagori.port.zip',plan.expected);
    return buildToWriter(plan,sink,onProgress);
  }
  root.NagoriZeroCopyOverlay={prepare,buildToWriter,buildStream,centralEntry,zip64End,CHUNK};
  if(typeof module!=='undefined'&&module.exports)module.exports=root.NagoriZeroCopyOverlay;
})(typeof self!=='undefined'?self:globalThis);
