'use strict';
const assert=require('node:assert/strict');
const Merger=require('./browser_merger.js');
function makeZip(files){
  const local=[],central=[];let offset=0;
  for(const f of files){
    const name=Buffer.from(f.name),data=Buffer.from(f.data),crc=0;
    const h=Buffer.alloc(30);h.writeUInt32LE(0x04034b50,0);h.writeUInt16LE(20,4);h.writeUInt16LE(0,6);h.writeUInt16LE(0,8);h.writeUInt32LE(crc,14);h.writeUInt32LE(data.length,18);h.writeUInt32LE(data.length,22);h.writeUInt16LE(name.length,26);
    local.push(h,name,data);
    const c=Buffer.alloc(46);c.writeUInt32LE(0x02014b50,0);c.writeUInt16LE(20,4);c.writeUInt16LE(20,6);c.writeUInt16LE(0,8);c.writeUInt16LE(0,10);c.writeUInt32LE(crc,16);c.writeUInt32LE(data.length,20);c.writeUInt32LE(data.length,24);c.writeUInt16LE(name.length,28);c.writeUInt32LE(offset,42);
    central.push(c,name);offset+=h.length+name.length+data.length;
  }
  const cd=Buffer.concat(central),end=Buffer.alloc(22);end.writeUInt32LE(0x06054b50,0);end.writeUInt16LE(files.length,8);end.writeUInt16LE(files.length,10);end.writeUInt32LE(cd.length,12);end.writeUInt32LE(offset,16);
  return Buffer.concat([...local,cd,end]);
}
(async()=>{
  const game=[
    {name:'The Sims 2/',data:''},
    {name:'The Sims 2/Base/TSData/Control/control0.dat',data:'control'},
    {name:'The Sims 2/EP9/TSBin/Sims2EP9.exe',data:'exe'},
    {name:'The Sims 2/EP9/TSBin/ijl15.dll',data:'dll'}
  ];
  for(let i=0;i<1001;i++)game.push({name:'The Sims 2/EP1/TSData/test'+i+'.dat',data:'g'+i});
  const manifest=JSON.stringify({data:[{kind:'pc-folder',root:'.'}]});
  const engine=[
    {name:'port.json',data:manifest},
    {name:'sims2_recomp.wasm',data:'wasm'},
    {name:'sims2_recomp.js',data:'js'},
    {name:'Sims2/Base/TSData/Control/control0.dat',data:'control'},
    {name:'index.html',data:'<html>nagori</html>'},
    {name:'README.txt',data:'old readme'}
  ];
  const plan=await Merger.prepare(new Blob([makeZip(game)]),new Blob([makeZip(engine)]));
  assert.equal(plan.root,'The Sims 2');
  assert.ok(plan.output.some(x=>x.name==='Sims2/Base/TSData/Control/control0.dat'));
  assert.ok(plan.output.some(x=>x.name==='Sims2/EP9/TSBin/Sims2EP9.exe'));
  assert.ok(plan.output.some(x=>x.name==='sims2_recomp.wasm'));
  assert.ok(plan.output.some(x=>x.name==='port.json'&&x.replacement));
  assert.ok(plan.output.some(x=>x.name==='README.txt'&&x.replacement));
  assert.equal(new Set(plan.output.map(x=>x.name)).size,plan.output.length);
  console.log('PASS browser merger plan: source root normalization, engine filtering, manifest/readme replacement, no duplicate paths');
})().catch(e=>{console.error(e);process.exit(1);});
