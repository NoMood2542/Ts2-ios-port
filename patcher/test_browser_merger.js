'use strict';
const assert=require('node:assert/strict');
const zlib=require('node:zlib');
const Merger=require('./browser_merger.js');
function crc32(b){let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0);}return(c^0xffffffff)>>>0;}
function makeZip(files,zip64=false){
  const local=[],central=[];let offset=0;
  for(const f of files){
    const name=Buffer.from(f.name),raw=Buffer.from(f.data),payload=f.method===8?zlib.deflateRawSync(raw):raw,crc=crc32(raw);
    const h=Buffer.alloc(30);h.writeUInt32LE(0x04034b50,0);h.writeUInt16LE(20,4);h.writeUInt16LE(f.method||0,8);h.writeUInt32LE(crc,14);h.writeUInt32LE(payload.length,18);h.writeUInt32LE(raw.length,22);h.writeUInt16LE(name.length,26);
    local.push(h,name,payload);
    const c=Buffer.alloc(46);c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt16LE(f.method||0,10);c.writeUInt32LE(crc,16);c.writeUInt32LE(payload.length,20);c.writeUInt32LE(raw.length,24);c.writeUInt16LE(name.length,28);c.writeUInt32LE(offset,42);
    central.push(c,name);offset+=h.length+name.length+payload.length;
  }
  const cd=Buffer.concat(central),cdOffset=offset;
  if(!zip64){const end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(files.length,8);end.writeUInt16LE(files.length,10);end.writeUInt32LE(cd.length,12);end.writeUInt32LE(cdOffset,16);return Buffer.concat([...local,cd,end]);}
  const end64Offset=cdOffset+cd.length,z=Buffer.alloc(56);z.writeUInt32LE(0x06064b50,0);z.writeBigUInt64LE(44n,4);z.writeUInt16LE(45,12);z.writeUInt16LE(45,14);z.writeBigUInt64LE(BigInt(files.length),24);z.writeBigUInt64LE(BigInt(files.length),32);z.writeBigUInt64LE(BigInt(cd.length),40);z.writeBigUInt64LE(BigInt(cdOffset),48);
  const locator=Buffer.alloc(20);locator.writeUInt32LE(0x07064b50,0);locator.writeBigUInt64LE(BigInt(end64Offset),8);locator.writeUInt32LE(1,16);
  const end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(0xffff,8);end.writeUInt16LE(0xffff,10);end.writeUInt32LE(0xffffffff,12);end.writeUInt32LE(0xffffffff,16);
  return Buffer.concat([...local,cd,z,locator,end]);
}
async function main(){
  const game=[
    {name:'The Sims 2/',data:''},
    {name:'The Sims 2/Base/TSData/Control/control0.dat',data:'control'},
    {name:'The Sims 2/EP9/TSBin/Sims2EP9.exe',data:'exe'},
    {name:'The Sims 2/EP9/TSBin/ijl15.dll',data:'dll'},
    {name:'The Sims 2/EP1/TSData/compressed-test.dat',data:'DEFLATE payload '.repeat(100),method:8}
  ];
  for(let i=0;i<1001;i++)game.push({name:'The Sims 2/EP1/TSData/test'+i+'.dat',data:'g'+i});
  const engine=[
    {name:'port.json',data:JSON.stringify({data:[{kind:'pc-folder',root:'.'}]})},
    {name:'sims2_recomp.wasm',data:'wasm-engine'},
    {name:'sims2_recomp.js',data:'js-engine'},
    {name:'Sims2/Base/TSData/Control/control0.dat',data:'control'},
    {name:'index.html',data:'<html>nagori</html>'},
    {name:'README.txt',data:'old readme'}
  ];
  const sourceBlob=new Blob([makeZip(game,true)]),engineBlob=new Blob([makeZip(engine,true)]);
  const plan=await Merger.prepare(sourceBlob,engineBlob);
  assert.equal(plan.root,'The Sims 2');
  assert.ok(plan.output.some(x=>x.name==='Sims2/Base/TSData/Control/control0.dat'));
  assert.ok(plan.output.some(x=>x.name==='Sims2/EP9/TSBin/Sims2EP9.exe'));
  assert.ok(plan.output.some(x=>x.name==='sims2_recomp.wasm'));
  assert.ok(plan.output.some(x=>x.name==='port.json'&&x.replacement));
  assert.equal(plan.output[0].name,'port.json','port.json must be the first ZIP entry');
  assert.ok(plan.output.findIndex(x=>x.name==='index.html') < plan.output.findIndex(x=>x.name.startsWith('Sims2/')),'engine files must precede game data');
  assert.ok(plan.output.every(x=>!x.entry || !x.entry.isDirectory),'canonical output must omit explicit directory entries');
  const gameNames=plan.output.filter(x=>x.name.startsWith('Sims2/')).map(x=>x.name);
  assert.deepEqual(gameNames,[...gameNames].sort((a,b)=>a.localeCompare(b)),'game entries must be sorted');
  assert.equal(new Set(plan.output.map(x=>x.name)).size,plan.output.length);
  let outputBlob=null;
  const fakeHandle={
    async createWritable(){const chunks=[];return{
      async write(bytes){chunks.push(Buffer.from(bytes));},
      async close(){outputBlob=new Blob(chunks);},
      async abort(){outputBlob=null;}
    };},
    async getFile(){return outputBlob;}
  };
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{storage:{
    async estimate(){return{quota:1e12,usage:0};},
    async getDirectory(){return{async getFileHandle(){return fakeHandle;},async removeEntry(){outputBlob=null;}};}
  }}});
  const result=await Merger.build(sourceBlob,engineBlob,()=>{});
  assert.equal(result.root,'Sims2');
  assert.equal(result.entries,plan.output.length);
  const rebuilt=await Merger.parse(result.file);
  const names=new Set(rebuilt.entries.map(e=>e.name));
  for(const p of ['Sims2/Base/TSData/Control/control0.dat','Sims2/EP9/TSBin/Sims2EP9.exe','Sims2/EP9/TSBin/ijl15.dll','index.html','port.json','sims2_recomp.wasm','sims2_recomp.js'])assert.ok(names.has(p),p);
  const port=rebuilt.entries.find(e=>e.name==='port.json');
  const manifest=JSON.parse(Buffer.from(await result.file.slice(port.dataOffset,port.dataOffset+port.compressedSize).arrayBuffer()).toString('utf8'));
  assert.equal(manifest.data[0].root,'Sims2');
  assert.deepEqual(manifest.data[0].required,Merger.REQUIRED);
  const deflated=rebuilt.entries.find(e=>e.name==='Sims2/EP1/TSData/compressed-test.dat');
  assert.equal(deflated.method,8);
  const original=await sourceBlob.arrayBuffer();
  const copied=await result.file.slice(deflated.dataOffset,deflated.dataOffset+deflated.compressedSize).arrayBuffer();
  assert.equal(zlib.inflateRawSync(Buffer.from(copied)).toString('utf8'),'DEFLATE payload '.repeat(100));
  assert.ok(rebuilt.entries.every(e=>e.method===0||e.method===8),'output must preserve supported STORE/DEFLATE methods');
  console.log('PASS: ZIP64 input parsing, DEFLATE compressed-byte preservation, full simulated OPFS build, ZIP64 output reparse, STORE/DEFLATE method preservation, canonical PC-builder ordering, Sims2/ manifest validation');
}
main().catch(e=>{console.error(e);process.exit(1);});
