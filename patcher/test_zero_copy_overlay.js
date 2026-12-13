'use strict';
const assert=require('node:assert/strict');
const zlib=require('node:zlib');
const Merger=require('./browser_merger.js');
const Overlay=require('./zero_copy_overlay.js');
function crc32(b){let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return(c^0xffffffff)>>>0;}
function makeZip(files){
  const local=[],central=[];let offset=0;
  for(const f of files){
    const name=Buffer.from(f.name),raw=Buffer.from(f.data),payload=f.method===8?zlib.deflateRawSync(raw):raw,crc=crc32(raw);
    const h=Buffer.alloc(30);h.writeUInt32LE(0x04034b50,0);h.writeUInt16LE(20,4);h.writeUInt16LE(f.method||0,8);h.writeUInt32LE(crc,14);h.writeUInt32LE(payload.length,18);h.writeUInt32LE(raw.length,22);h.writeUInt16LE(name.length,26);
    local.push(h,name,payload);
    const c=Buffer.alloc(46);c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt16LE(f.method||0,10);c.writeUInt32LE(crc,16);c.writeUInt32LE(payload.length,20);c.writeUInt32LE(raw.length,24);c.writeUInt16LE(name.length,28);c.writeUInt32LE(offset,42);
    central.push(c,name);offset+=h.length+name.length+payload.length;
  }
  const cd=Buffer.concat(central),cdOffset=offset,comment=Buffer.from('fixture-comment');
  const z=Buffer.alloc(56);z.writeUInt32LE(0x06064b50,0);z.writeBigUInt64LE(44n,4);z.writeUInt16LE(45,12);z.writeUInt16LE(45,14);z.writeBigUInt64LE(BigInt(files.length),24);z.writeBigUInt64LE(BigInt(files.length),32);z.writeBigUInt64LE(BigInt(cd.length),40);z.writeBigUInt64LE(BigInt(cdOffset),48);
  const loc=Buffer.alloc(20);loc.writeUInt32LE(0x07064b50,0);loc.writeBigUInt64LE(BigInt(cdOffset+cd.length),8);loc.writeUInt32LE(1,16);
  const end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(0xffff,8);end.writeUInt16LE(0xffff,10);end.writeUInt32LE(0xffffffff,12);end.writeUInt32LE(0xffffffff,16);end.writeUInt16LE(comment.length,20);
  return Buffer.concat([...local,cd,z,loc,end,comment]);
}
function gameFiles(root){
  const p=root?root+'/':'';
  const files=[
    {name:p+'Base/TSData/Control/control0.dat',data:'control'},
    {name:p+'EP9/TSBin/Sims2EP9.exe',data:'exe'},
    {name:p+'EP9/TSBin/ijl15.dll',data:'dll'},
    {name:p+'EP1/TSData/deflated.dat',data:'DEFLATE bytes '.repeat(200),method:8},
    {name:'nagori-audio-worklet.js',data:'old-game-copy'}
  ];
  for(let i=0;i<1001;i++)files.push({name:p+'EP1/TSData/file-'+i+'.dat',data:'game-'+i});
  return files;
}
function engineFiles(){
  return [
    {name:'port.json',data:JSON.stringify({format:1,data:[{kind:'pc-folder',root:'Sims2',required:[]}]} )},
    {name:'sims2_recomp.wasm',data:'wasm-engine-payload'},
    {name:'sims2_recomp.js',data:'js-engine-payload'},
    {name:'Sims2/Base/TSData/Control/control0.dat',data:'engine-marker'},
    {name:'index.html',data:'old-index'},
    {name:'README.txt',data:'old-readme'},
    {name:'assets/runtime.dat',data:'asset-data'},
    {name:'nagori-audio-worklet.js',data:'new-engine-copy'}
  ];
}
async function build(source,engine,rootName){
  let output;
  const chunks=[];
  const writer={
    async write(bytes){chunks.push(Buffer.from(bytes));},
    async close(){output=new Blob(chunks);},
    async abort(){output=null;chunks.length=0;}
  };
  const plan=await Overlay.prepare(source,engine,new TextEncoder().encode('<html>updated nagori loader</html>'));
  const result=await Overlay.buildToWriter(plan,writer,()=>{});
  assert.ok(output);
  return {output,result,plan};
}
async function main(){
  for(const root of ['The Sims 2','']){
    const source=new Blob([makeZip(gameFiles(root))]);
    const engine=new Blob([makeZip(engineFiles())]);
    const {output,result,plan}=await build(source,engine,root);
    assert.equal(result.root,root||'.');
    assert.equal(result.size,output.size);
    assert.equal(result.expectedSize,output.size);
    const before=await Merger.parse(source),after=await Merger.parse(output);
    assert.equal(after.entries.length,before.entries.length-plan.replaced.length+plan.append.length);
    assert.deepEqual(plan.replaced,['nagori-audio-worklet.js']);
    assert.equal(after.entries.filter(e=>e.name==='nagori-audio-worklet.js').length,1);
    const audio=after.entries.find(e=>e.name==='nagori-audio-worklet.js');
    assert.equal(Buffer.from(await output.slice(audio.dataOffset,audio.dataOffset+audio.compressedSize).arrayBuffer()).toString(),'new-engine-copy');
    for(const e of before.entries){
      if(plan.replaced.includes(e.name))continue;
      const retained=after.entries.find(x=>x.name===e.name);
      assert.ok(retained,e.name);
      assert.equal(retained.localOffset,e.localOffset,'original offset '+e.name);
      assert.equal(retained.method,e.method);
      assert.equal(retained.compressedSize,e.compressedSize);
      assert.equal(retained.crc,e.crc);
    }
    const oldPrefix=Buffer.from(await source.slice(0,before.centralDirectoryOffset).arrayBuffer());
    const newPrefix=Buffer.from(await output.slice(0,before.centralDirectoryOffset).arrayBuffer());
    assert.deepEqual(newPrefix,oldPrefix,'original local-record region is byte-identical');
    const deflatedBefore=before.entries.find(e=>e.name.endsWith('deflated.dat'));
    const deflatedAfter=after.entries.find(e=>e.name===deflatedBefore.name);
    assert.deepEqual(Buffer.from(await output.slice(deflatedAfter.dataOffset,deflatedAfter.dataOffset+deflatedAfter.compressedSize).arrayBuffer()),
      Buffer.from(await source.slice(deflatedBefore.dataOffset,deflatedBefore.dataOffset+deflatedBefore.compressedSize).arrayBuffer()));
    const port=after.entries.find(e=>e.name==='port.json');
    const manifest=JSON.parse(Buffer.from(await output.slice(port.dataOffset,port.dataOffset+port.compressedSize).arrayBuffer()).toString());
    assert.equal(manifest.data[0].root,root||'.');
    assert.deepEqual(manifest.data[0].required,['Base/TSData/Control/control0.dat']);
    const index=after.entries.find(e=>e.name==='index.html');
    assert.equal(Buffer.from(await output.slice(index.dataOffset,index.dataOffset+index.compressedSize).arrayBuffer()).toString(),'<html>updated nagori loader</html>');
    assert.ok(after.entries.some(e=>e.name==='sims2_recomp.wasm'));
  }
  const huge=Overlay.centralEntry('engine.wasm',0,123,5*1024**3+17);
  const nameLen=new DataView(huge.buffer,huge.byteOffset,huge.byteLength).getUint16(28,true);
  const extraAt=46+nameLen;
  assert.equal(new DataView(huge.buffer,huge.byteOffset,huge.byteLength).getUint16(extraAt,true),1);
  assert.equal(new DataView(huge.buffer,huge.byteOffset,huge.byteLength).getBigUint64(extraAt+4,true),5n*1024n**3n+17n);
  console.log('PASS: raw-prefix copy, STORE/DEFLATE preservation, unchanged retained offsets, engine-over-game collision replacement, rootless and rooted manifests, ZIP64 appended offsets above 5 GiB.');
}
main().catch(e=>{console.error(e);process.exit(1);});
