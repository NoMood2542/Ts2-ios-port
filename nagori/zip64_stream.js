/* Read-only ZIP/ZIP64 virtual filesystem for Nagori's main-thread read gate.
 * The source stays a File/Blob. Only bounded 64 KiB decompressed blocks are cached.
 * Supports stored and raw-DEFLATE ZIP members; no extraction or repacking.
 */
(function(root){
'use strict';
const BLOCK=64*1024,DEFAULT_CACHE=32*1024*1024,decoder=new TextDecoder('utf-8');
const ascii=u8=>{let s='';for(let i=0;i<u8.length;i++)s+=String.fromCharCode(u8[i]);return s;};
const u64=(v,o)=>{const n=v.getBigUint64(o,true);if(n>BigInt(Number.MAX_SAFE_INTEGER))throw Error('ZIP64 offset exceeds JavaScript safe integer range');return Number(n);};
function safePath(p){p=String(p||'').replace(/\\/g,'/');if(!p||p.includes('\0')||p[0]==='/'||/^[A-Za-z]:/.test(p))return null;const a=p.split('/');if(a.some(x=>x==='..'||x==='.'||x===''))return null;return p;}
async function readBlob(b,s,n){if(s<0||n<0||s+n>b.size)throw Error('ZIP read outside archive');return new Uint8Array(await b.slice(s,s+n).arrayBuffer());}
async function parse(blob){
 if(!blob||typeof blob.slice!=='function'||!Number.isFinite(blob.size))throw Error('Choose a readable ZIP file');
 const ts=Math.max(0,blob.size-65557),tail=await readBlob(blob,ts,blob.size-ts),tv=new DataView(tail.buffer,tail.byteOffset,tail.byteLength);
 let ep=-1;for(let i=tail.length-22;i>=0;i--)if(tv.getUint32(i,true)===0x06054b50&&i+22+tv.getUint16(i+20,true)===tail.length){ep=i;break;}
 if(ep<0)throw Error('ZIP end-of-central-directory not found');
 let disk=tv.getUint16(ep+4,true),cdDisk=tv.getUint16(ep+6,true),count=tv.getUint16(ep+10,true),cdSize=tv.getUint32(ep+12,true),cdOffset=tv.getUint32(ep+16,true);
 const abs=ts+ep;
 if(count===0xffff||cdSize===0xffffffff||cdOffset===0xffffffff){
  if(abs<20)throw Error('ZIP64 locator missing');
  const lb=await readBlob(blob,abs-20,20),lv=new DataView(lb.buffer,lb.byteOffset,lb.byteLength);
  if(lv.getUint32(0,true)!==0x07064b50||lv.getUint32(4,true)!==0||lv.getUint32(16,true)!==1)throw Error('Invalid multi-disk ZIP64 locator');
  const zo=u64(lv,8),rb=await readBlob(blob,zo,56),rv=new DataView(rb.buffer,rb.byteOffset,rb.byteLength);
  if(rv.getUint32(0,true)!==0x06064b50||rv.getUint32(16,true)!==0||rv.getUint32(20,true)!==0)throw Error('Invalid ZIP64 end record');
  count=u64(rv,32);cdSize=u64(rv,40);cdOffset=u64(rv,48);disk=0;cdDisk=0;
 }
 if(disk||cdDisk)throw Error('Multi-disk ZIP archives are not supported');
 if(cdOffset+cdSize>blob.size||cdSize>256*1024*1024)throw Error('Invalid or excessively large ZIP central directory');
 const cd=await readBlob(blob,cdOffset,cdSize),v=new DataView(cd.buffer,cd.byteOffset,cd.byteLength),files=[],byPath=new Map();
 let p=0,parsed=0;
 while(p+46<=cd.length&&v.getUint32(p,true)===0x02014b50){
  const flags=v.getUint16(p+8,true),method=v.getUint16(p+10,true);
  let csize=v.getUint32(p+20,true),size=v.getUint32(p+24,true);
  const nl=v.getUint16(p+28,true),el=v.getUint16(p+30,true),cl=v.getUint16(p+32,true),ds=v.getUint16(p+34,true);
  let lo=v.getUint32(p+42,true);const ns=p+46,es=ns+nl;
  if(es+el+cl>cd.length)throw Error('Truncated ZIP central directory entry');
  const nb=cd.subarray(ns,ns+nl),name=(flags&0x800)?decoder.decode(nb):ascii(nb),ex=new DataView(cd.buffer,cd.byteOffset+es,el);
  let q=0;while(q+4<=el){const tag=ex.getUint16(q,true),len=ex.getUint16(q+2,true);q+=4;if(q+len>el)throw Error('Malformed ZIP extra field');if(tag===1){let z=q;if(size===0xffffffff){size=u64(ex,z);z+=8;}if(csize===0xffffffff){csize=u64(ex,z);z+=8;}if(lo===0xffffffff){lo=u64(ex,z);z+=8;}break;}q+=len;}
  const path=safePath(name);
  if(path&&!path.endsWith('/')&&!(flags&1)&&(method===0||method===8)&&size<=0x7fffffff&&ds===0){
   files.push({path,size,compressedSize:csize,method,flags,localOffset:lo,dataOffset:null,blob,state:null});
  }
  p=es+el+cl;parsed++;
 }
 if(parsed!==count)throw Error('ZIP central directory count mismatch ('+parsed+'/'+count+')');
 // Accept one outer folder while exposing canonical paths to the runtime.
 const required=['Base/TSData/Control/control0.dat','EP9/TSBin/Sims2EP9.exe','EP9/TSBin/ijl15.dll'];
 const prefixes=required.map(suffix=>{
  const matches=files.filter(e=>e.path.toLowerCase()===suffix.toLowerCase()||e.path.toLowerCase().endsWith('/'+suffix.toLowerCase()));
  if(matches.length!==1)throw Error('Expected exactly one '+suffix+' in ZIP; found '+matches.length);
  return matches[0].path.slice(0,matches[0].path.length-suffix.length);
 });
 if(!prefixes.every(x=>x===prefixes[0]))throw Error('Required Sims 2 files do not share one game-folder root');
 const prefix=prefixes[0];
 const game=files.filter(e=>e.path.startsWith(prefix)&&/^(Base|EP[1-9]|SP[1-9]|SP1[0-9])\\//i.test(e.path.slice(prefix.length)));
 for(const e of game){
  e.archivePath=e.path;e.path=e.path.slice(prefix.length);
  if(byPath.has(e.path))throw Error('Duplicate path in ZIP: '+e.path);
  byPath.set(e.path,e);
  const h=await readBlob(blob,e.localOffset,30),hv=new DataView(h.buffer,h.byteOffset,h.byteLength);
  if(hv.getUint32(0,true)!==0x04034b50)throw Error('Invalid local header: '+e.path);
  e.dataOffset=e.localOffset+30+hv.getUint16(26,true)+hv.getUint16(28,true);
  if(e.dataOffset+e.compressedSize>blob.size)throw Error('ZIP member extends past archive: '+e.path);
 }
 if(!required.every(path=>byPath.has(path)))throw Error('ZIP is missing required Sims 2 bootstrap files');
 return {blob,files:game,list:game.map(e=>({path:e.path,size:e.size})),byPath,archiveBytes:blob.size,entries:parsed};
}
function createReader(index,maxCacheBytes){
 const cap=Math.max(BLOCK,maxCacheBytes||DEFAULT_CACHE),lru=new Map();let cacheBytes=0;
 function put(e,no,b){const k=e.path+'\0'+no,old=lru.get(k);if(old){cacheBytes-=old.byteLength;lru.delete(k);}lru.set(k,b);cacheBytes+=b.byteLength;while(cacheBytes>cap&&lru.size>1){const first=lru.keys().next().value,x=lru.get(first);lru.delete(first);cacheBytes-=x.byteLength;const i=first.lastIndexOf('\0'),owner=index.byPath.get(first.slice(0,i));if(owner&&owner.state)owner.state.blocks.delete(Number(first.slice(i+1)));}}
 function get(e,no){const k=e.path+'\0'+no,b=lru.get(k);if(!b)return null;lru.delete(k);lru.set(k,b);return b;}
 async function reset(e){if(e.state&&e.state.reader)try{await e.state.reader.cancel();}catch(_){}const ds=new DecompressionStream('deflate-raw'),stream=e.blob.slice(e.dataOffset,e.dataOffset+e.compressedSize).stream().pipeThrough(ds);e.state={reader:stream.getReader(),nextBlock:0,pending:new Uint8Array(BLOCK),remainder:null,done:false,blocks:new Map()};}
 async function makeBlock(e){const s=e.state;let used=0,out=s.pending;while(used<BLOCK&&!s.done){let src;if(s.remainder&&s.remainder.length){src=s.remainder;s.remainder=null;}else{const r=await s.reader.read();if(r.done){s.done=true;break;}src=r.value;}let off=0;const n=Math.min(BLOCK-used,src.length);out.set(src.subarray(0,n),used);used+=n;off=n;if(off<src.length)s.remainder=src.subarray(off);}
  if(!used)return null;const b=out.slice(0,used);s.pending=new Uint8Array(BLOCK);s.nextBlock++;s.blocks.set(s.nextBlock-1,b);put(e,s.nextBlock-1,b);return b;}
 async function block(e,no){if(e.method===0){const at=no*BLOCK;if(at>=e.size)return null;return readBlob(e.blob,e.dataOffset+at,Math.min(BLOCK,e.size-at));}
  if(typeof DecompressionStream!=='function')throw Error('This iOS WebView lacks raw-DEFLATE streaming support');
  let b=get(e,no);if(b)return b;if(!e.state||no<e.state.nextBlock)await reset(e);
  while(e.state.nextBlock<=no&&!e.state.done)await makeBlock(e);
  b=get(e,no);if(!b)throw Error('Could not inflate ZIP member block: '+e.path+' #'+no);return b;}
 return async function(url,options){
  const prefix='/__sims2zip__/';
  if(!String(url).startsWith(prefix))return new Response(null,{status:404});
  const path=decodeURIComponent(String(url).slice(prefix.length)),e=index.byPath.get(path);
  if(!e)return new Response(null,{status:404});
  const m=/bytes=(\d+)-(\d+)/.exec(options&&options.headers&&options.headers.Range||'');
  if(!m)return new Response(null,{status:416});
  const start=Number(m[1]),end=Math.min(Number(m[2]),e.size-1);
  if(start<0||end<start||start>=e.size)return new Response(null,{status:416});
  // A compressed member has one sequential inflater. Serialize requests for
  // the same entry so two pthreads cannot advance that stream concurrently.
  const previous=e.lock||Promise.resolve();
  let release;
  e.lock=new Promise(resolve=>{release=resolve;});
  await previous;
  try{
    const out=new Uint8Array(end-start+1);let pos=start,w=0;
    while(pos<=end){
      const no=Math.floor(pos/BLOCK),b=await block(e,no),inside=pos-no*BLOCK,n=Math.min(end-pos+1,b.length-inside);
      if(n<=0)throw Error('ZIP range did not yield requested bytes');
      out.set(b.subarray(inside,inside+n),w);w+=n;pos+=n;
    }
    return new Response(out,{status:206,headers:{'Content-Range':'bytes '+start+'-'+end+'/'+e.size,'Content-Length':String(out.length)}});
  }finally{release();}
 };
}
root.NagoriZip64={parse,createReader,BLOCK,DEFAULT_CACHE};
})(typeof self!=='undefined'?self:globalThis);
